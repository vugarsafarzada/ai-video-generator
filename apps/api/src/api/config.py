from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import os

from dotenv import load_dotenv


@dataclass
class AppConfig:
    repo_root: Path
    models_dir: Path
    outputs_dir: Path
    history_path: Path
    api_port: int
    web_port: int

    @classmethod
    def from_env(cls) -> "AppConfig":
        load_dotenv()
        repo_root = Path(__file__).resolve().parents[4]
        models_dir = _resolve_path(os.getenv("MODELS_DIR"), repo_root / "models", repo_root)
        outputs_dir = _resolve_path(os.getenv("OUTPUTS_DIR"), repo_root / "outputs", repo_root)
        history_path = _resolve_path(
            os.getenv("HISTORY_FILE"), repo_root / "apps" / "api" / "data" / "history.json", repo_root
        )
        api_port = int(os.getenv("API_PORT", "8000"))
        web_port = int(os.getenv("WEB_PORT", "5173"))

        return cls(
            repo_root=repo_root,
            models_dir=models_dir,
            outputs_dir=outputs_dir,
            history_path=history_path,
            api_port=api_port,
            web_port=web_port,
        )

    def ensure_directories(self) -> None:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.history_path.exists():
            self.history_path.write_text("[]\n", encoding="utf-8")

    def with_overrides(self, overrides: dict[str, object]) -> "AppConfig":
        updated: dict[str, object] = {}
        for key, value in overrides.items():
            if key in {"repo_root", "models_dir", "outputs_dir", "history_path"}:
                updated[key] = Path(str(value)).resolve()
            elif key in {"api_port", "web_port"}:
                updated[key] = int(value)
        return replace(self, **updated)


def _resolve_path(value: str | None, default: Path, root: Path) -> Path:
    if not value:
        return default.resolve()
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate.resolve()
    return (root / candidate).resolve()
