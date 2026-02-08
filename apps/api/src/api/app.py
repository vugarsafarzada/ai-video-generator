from __future__ import annotations

from flask import Flask
from flask_cors import CORS

from .config import AppConfig
from .history_store import HistoryStore
from .job_manager import JobManager
from .routes import api_bp


def create_app(
    config_overrides: dict[str, object] | None = None,
    *,
    start_worker: bool = True,
) -> Flask:
    config = AppConfig.from_env()
    if config_overrides:
        config = config.with_overrides(config_overrides)

    config.ensure_directories()

    history_store = HistoryStore(config.history_path)
    job_manager = JobManager(config=config, history_store=history_store)

    if start_worker:
        job_manager.start_worker()

    app = Flask(__name__)
    CORS(
        app,
        resources={r"/api/*": {"origins": "*"}},
    )

    app.config["APP_CONFIG"] = config
    app.config["HISTORY_STORE"] = history_store
    app.config["JOB_MANAGER"] = job_manager

    app.register_blueprint(api_bp, url_prefix="/api")

    @app.get("/")
    def index() -> tuple[dict, int]:
        return {"ok": True, "service": "ai-video-generator-api"}, 200

    return app


def main() -> None:
    app = create_app()
    config = app.config["APP_CONFIG"]
    app.run(host="0.0.0.0", port=config.api_port, debug=True, threaded=True)


if __name__ == "__main__":
    main()
