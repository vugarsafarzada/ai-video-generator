from pathlib import Path

from api.app import create_app


def test_generate_creates_queued_job(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    outputs_dir = tmp_path / "outputs"
    history_path = tmp_path / "history.json"

    app = create_app(
        {
            "models_dir": models_dir,
            "outputs_dir": outputs_dir,
            "history_path": history_path,
            "api_port": 8010,
            "web_port": 5174,
        },
        start_worker=False,
    )

    client = app.test_client()

    response = client.post(
        "/api/generate",
        data={
            "prompt": "a running fox",
            "modelKey": "mock-basic",
            "mode": "text-to-video",
        },
    )

    assert response.status_code == 202
    payload = response.get_json()
    assert payload is not None
    job_id = payload["id"]

    detail = client.get(f"/api/jobs/{job_id}")
    assert detail.status_code == 200
    detail_payload = detail.get_json()
    assert detail_payload is not None
    assert detail_payload["status"] == "queued"
    assert detail_payload["modelKey"] == "mock-basic"
