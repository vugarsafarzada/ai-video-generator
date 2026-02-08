from __future__ import annotations

from pathlib import Path
import json
from tempfile import NamedTemporaryFile

from filelock import FileLock


class HistoryStore:
    def __init__(self, history_path: Path):
        self.history_path = history_path
        self.lock = FileLock(f"{self.history_path}.lock")
        self._ensure_file()

    def _ensure_file(self) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.history_path.exists():
            self.history_path.write_text("[]\n", encoding="utf-8")

    def list_jobs(self, *, limit: int, offset: int) -> tuple[list[dict], int]:
        with self.lock:
            items = self._read_all_unlocked()
            items.sort(key=lambda item: item.get("createdAt", ""), reverse=True)
            total = len(items)
            return items[offset : offset + limit], total

    def get_job(self, job_id: str) -> dict | None:
        with self.lock:
            for item in self._read_all_unlocked():
                if item.get("id") == job_id:
                    return item
            return None

    def add_job(self, job: dict) -> None:
        with self.lock:
            items = self._read_all_unlocked()
            items.append(job)
            self._write_all_unlocked(items)

    def update_job(self, job_id: str, patch: dict) -> dict | None:
        with self.lock:
            items = self._read_all_unlocked()
            for index, item in enumerate(items):
                if item.get("id") == job_id:
                    updated = {**item, **patch}
                    items[index] = updated
                    self._write_all_unlocked(items)
                    return updated
            return None

    def delete_job(self, job_id: str) -> dict | None:
        with self.lock:
            items = self._read_all_unlocked()
            for index, item in enumerate(items):
                if item.get("id") == job_id:
                    removed = items.pop(index)
                    self._write_all_unlocked(items)
                    return removed
            return None

    def _read_all_unlocked(self) -> list[dict]:
        try:
            raw = self.history_path.read_text(encoding="utf-8").strip()
            if not raw:
                return []
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return parsed
            return []
        except json.JSONDecodeError:
            return []

    def _write_all_unlocked(self, items: list[dict]) -> None:
        with NamedTemporaryFile("w", delete=False, encoding="utf-8", dir=self.history_path.parent) as tmp:
            json.dump(items, tmp, indent=2)
            tmp.write("\n")
            tmp_path = Path(tmp.name)
        tmp_path.replace(self.history_path)
