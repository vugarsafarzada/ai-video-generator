from __future__ import annotations

from pathlib import Path

from flask import Blueprint, current_app, request, send_file

from .utils import now_iso

api_bp = Blueprint("api", __name__)


@api_bp.get("/health")
def health() -> tuple[dict, int]:
    config = current_app.config["APP_CONFIG"]
    return (
        {
            "ok": True,
            "time": now_iso(),
            "modelsDirExists": config.models_dir.exists(),
            "outputsDirExists": config.outputs_dir.exists(),
        },
        200,
    )


@api_bp.get("/models")
def models() -> tuple[list[dict], int]:
    manager = current_app.config["JOB_MANAGER"]
    return manager.list_models(), 200


@api_bp.post("/generate")
def generate() -> tuple[dict, int]:
    manager = current_app.config["JOB_MANAGER"]

    payload = {
        "prompt": request.form.get("prompt"),
        "negativePrompt": request.form.get("negativePrompt"),
        "modelKey": request.form.get("modelKey"),
        "mode": request.form.get("mode"),
        "seed": request.form.get("seed"),
        "fps": request.form.get("fps"),
        "durationSec": request.form.get("durationSec"),
        "width": request.form.get("width"),
        "height": request.form.get("height"),
    }

    image = request.files.get("image")

    try:
        job_id = manager.enqueue_job(payload, image_storage=image)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    return {"id": job_id}, 202


@api_bp.get("/jobs")
def list_jobs() -> tuple[dict, int]:
    store = current_app.config["HISTORY_STORE"]

    try:
        limit = int(request.args.get("limit", 20))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        return {"error": "limit and offset must be integers"}, 400

    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    items, total = store.list_jobs(limit=limit, offset=offset)
    return {
        "items": items,
        "limit": limit,
        "offset": offset,
        "total": total,
    }, 200


@api_bp.get("/jobs/<job_id>")
def get_job(job_id: str) -> tuple[dict, int]:
    store = current_app.config["HISTORY_STORE"]
    job = store.get_job(job_id)
    if not job:
        return {"error": "Job not found"}, 404

    return job, 200


@api_bp.get("/jobs/<job_id>/download")
def download_job(job_id: str):
    store = current_app.config["HISTORY_STORE"]
    job = store.get_job(job_id)
    if not job:
        return {"error": "Job not found"}, 404

    video_path = Path(job.get("outputVideoPath", ""))
    if not video_path.exists():
        return {"error": "Video file not found"}, 404

    force_download = request.args.get("download") == "1"
    return send_file(video_path, as_attachment=force_download, download_name=f"{job_id}.mp4")


@api_bp.delete("/jobs/<job_id>")
def delete_job(job_id: str) -> tuple[dict, int]:
    manager = current_app.config["JOB_MANAGER"]
    removed = manager.delete_job(job_id)
    if not removed:
        return {"error": "Job not found"}, 404
    return {"ok": True, "id": job_id}, 200


@api_bp.post("/jobs/<job_id>/rerun")
def rerun_job(job_id: str) -> tuple[dict, int]:
    manager = current_app.config["JOB_MANAGER"]
    try:
        new_job_id = manager.rerun_job(job_id)
    except KeyError:
        return {"error": "Job not found"}, 404
    except ValueError as exc:
        return {"error": str(exc)}, 400

    return {"id": new_job_id}, 202
