from __future__ import annotations

from pathlib import Path
import json
import queue
import shutil
import threading
from typing import Any
import uuid

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from .config import AppConfig
from .history_store import HistoryStore
from .runner_registry import RunnerRegistry
from .utils import error_summary, now_iso, parse_int


class JobManager:
    def __init__(
        self,
        *,
        config: AppConfig,
        history_store: HistoryStore,
        runner_registry: RunnerRegistry | None = None,
    ):
        self.config = config
        self.history_store = history_store
        self.runner_registry = runner_registry or RunnerRegistry()
        self._queue: queue.Queue[str] = queue.Queue()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None

    def start_worker(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="job-worker")
        self._worker.start()

    def list_models(self) -> list[dict]:
        return self.runner_registry.list_models(self.config.models_dir)

    def enqueue_job(
        self,
        payload: dict[str, Any],
        *,
        image_storage: FileStorage | None = None,
        image_source_path: str | None = None,
    ) -> str:
        mode = payload.get("mode", "text-to-video")
        model_key = payload.get("modelKey")

        if mode not in {"text-to-video", "image-to-video"}:
            raise ValueError("mode must be text-to-video or image-to-video")

        if not model_key:
            raise ValueError("modelKey is required")

        runner = self.runner_registry.get(model_key)
        if not runner:
            raise ValueError(f"Unknown modelKey: {model_key}")

        if mode not in runner.modes_supported:
            raise ValueError(f"Model {model_key} does not support mode {mode}")

        is_ready, missing_files = runner.check_ready(self.config.models_dir)
        if not is_ready:
            missing_text = ", ".join(missing_files)
            raise ValueError(f"Model not ready. Missing files: {missing_text}")

        prompt = (payload.get("prompt") or "").strip()
        negative_prompt = (payload.get("negativePrompt") or "").strip() or None

        if mode == "text-to-video" and not prompt:
            raise ValueError("prompt is required for text-to-video")

        seed = payload.get("seed")
        seed_value = int(seed) if seed not in (None, "") else None

        fps = parse_int(payload.get("fps"), 8, minimum=1)
        duration_sec = parse_int(payload.get("durationSec"), 2, minimum=1)
        width = parse_int(payload.get("width"), 576, minimum=32)
        height = parse_int(payload.get("height"), 320, minimum=32)

        job_id = str(uuid.uuid4())
        output_dir = (self.config.outputs_dir / job_id).resolve()
        output_dir.mkdir(parents=True, exist_ok=False)

        input_image_path = self._persist_input_image(
            output_dir=output_dir,
            image_storage=image_storage,
            image_source_path=image_source_path,
        )
        if mode == "image-to-video" and input_image_path is None:
            self._safe_rmtree(output_dir)
            raise ValueError("image is required for image-to-video")

        now = now_iso()
        output_video_path = (output_dir / "result.mp4").resolve()
        logs_path = output_dir / "logs.txt"

        job = {
            "id": job_id,
            "createdAt": now,
            "updatedAt": now,
            "status": "queued",
            "mode": mode,
            "modelKey": model_key,
            "prompt": prompt,
            "negativePrompt": negative_prompt,
            "seed": seed_value,
            "durationSec": duration_sec,
            "fps": fps,
            "width": width,
            "height": height,
            "outputDir": str(output_dir),
            "outputVideoPath": str(output_video_path),
            "error": None,
            "meta": {
                "inputImagePath": str(input_image_path) if input_image_path else None,
            },
        }

        params_payload = {
            "id": job_id,
            "mode": mode,
            "modelKey": model_key,
            "prompt": prompt,
            "negativePrompt": negative_prompt,
            "seed": seed_value,
            "durationSec": duration_sec,
            "fps": fps,
            "width": width,
            "height": height,
            "inputImagePath": str(input_image_path) if input_image_path else None,
        }

        (output_dir / "params.json").write_text(json.dumps(params_payload, indent=2) + "\n", encoding="utf-8")
        logs_path.write_text(f"[{now}] Job queued\n", encoding="utf-8")

        self.history_store.add_job(job)
        self._queue.put(job_id)
        return job_id

    def rerun_job(self, job_id: str) -> str:
        previous = self.history_store.get_job(job_id)
        if previous is None:
            raise KeyError(job_id)

        payload = {
            "mode": previous.get("mode"),
            "modelKey": previous.get("modelKey"),
            "prompt": previous.get("prompt"),
            "negativePrompt": previous.get("negativePrompt"),
            "seed": previous.get("seed"),
            "durationSec": previous.get("durationSec"),
            "fps": previous.get("fps"),
            "width": previous.get("width"),
            "height": previous.get("height"),
        }
        input_image_path = previous.get("meta", {}).get("inputImagePath")
        return self.enqueue_job(payload, image_source_path=input_image_path)

    def delete_job(self, job_id: str) -> dict | None:
        removed = self.history_store.delete_job(job_id)
        if not removed:
            return None

        output_dir = Path(removed.get("outputDir", ""))
        self._safe_rmtree(output_dir)
        return removed

    def _persist_input_image(
        self,
        *,
        output_dir: Path,
        image_storage: FileStorage | None,
        image_source_path: str | None,
    ) -> Path | None:
        if image_storage and image_storage.filename:
            filename = secure_filename(image_storage.filename) or "input.png"
            target = output_dir / filename
            image_storage.save(target)
            return target.resolve()

        if image_source_path:
            source = Path(image_source_path)
            if source.exists():
                target = output_dir / source.name
                shutil.copy2(source, target)
                return target.resolve()

        return None

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                job_id = self._queue.get(timeout=0.25)
            except queue.Empty:
                continue

            job = self.history_store.get_job(job_id)
            if job is None:
                self._queue.task_done()
                continue

            output_dir = Path(job.get("outputDir", ""))
            logs_path = output_dir / "logs.txt"

            try:
                self._update_job(job_id, {"status": "running", "error": None})
                self._append_log(logs_path, "Job started")

                model_key = job.get("modelKey")
                runner = self.runner_registry.get(model_key)
                if not runner:
                    raise RuntimeError(f"No runner registered for modelKey={model_key}")

                is_ready, missing_files = runner.check_ready(self.config.models_dir)
                if not is_ready:
                    missing_text = ", ".join(missing_files)
                    raise RuntimeError(f"Model files missing for {model_key}: {missing_text}")

                runner.generate(
                    job=job,
                    output_dir=output_dir,
                    models_dir=self.config.models_dir,
                    log=lambda line: self._append_log(logs_path, line),
                )

                result_path = Path(job.get("outputVideoPath", ""))
                if not result_path.exists():
                    raise RuntimeError("Runner finished without writing result.mp4")

                self._update_job(job_id, {"status": "succeeded", "error": None})
                self._append_log(logs_path, "Job succeeded")
            except Exception as exc:
                message = error_summary(exc)
                self._update_job(job_id, {"status": "failed", "error": message})
                self._append_log(logs_path, f"Job failed: {message}")
            finally:
                self._queue.task_done()

    def _update_job(self, job_id: str, patch: dict[str, Any]) -> None:
        merged = {**patch, "updatedAt": now_iso()}
        self.history_store.update_job(job_id, merged)

    def _append_log(self, logs_path: Path, line: str) -> None:
        logs_path.parent.mkdir(parents=True, exist_ok=True)
        with logs_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{now_iso()}] {line}\n")

    def _safe_rmtree(self, path: Path) -> None:
        if not path:
            return

        try:
            resolved_path = path.resolve()
        except FileNotFoundError:
            return

        outputs_root = self.config.outputs_dir.resolve()
        if resolved_path == outputs_root or outputs_root not in resolved_path.parents:
            return

        shutil.rmtree(resolved_path, ignore_errors=True)
