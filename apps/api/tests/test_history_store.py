from pathlib import Path

from api.history_store import HistoryStore


def test_history_store_roundtrip(tmp_path: Path) -> None:
    history_path = tmp_path / "history.json"
    store = HistoryStore(history_path)

    job = {
        "id": "job-1",
        "createdAt": "2026-01-01T00:00:00+00:00",
        "updatedAt": "2026-01-01T00:00:00+00:00",
        "status": "queued",
    }

    store.add_job(job)
    items, total = store.list_jobs(limit=10, offset=0)

    assert total == 1
    assert items[0]["id"] == "job-1"

    updated = store.update_job("job-1", {"status": "running"})
    assert updated is not None
    assert updated["status"] == "running"

    found = store.get_job("job-1")
    assert found is not None
    assert found["status"] == "running"

    removed = store.delete_job("job-1")
    assert removed is not None
    assert store.get_job("job-1") is None
