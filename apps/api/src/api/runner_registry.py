from __future__ import annotations

from pathlib import Path

from .runners import MockRunner, ModelScopeT2VRunner, StableVideoDiffusionRunner
from .runners.base import BaseRunner


class RunnerRegistry:
    def __init__(self, runners: list[BaseRunner] | None = None):
        self._runners = runners or [
            MockRunner(),
            StableVideoDiffusionRunner(),
            ModelScopeT2VRunner(),
        ]
        self._map = {runner.model_key: runner for runner in self._runners}

    def get(self, model_key: str) -> BaseRunner | None:
        return self._map.get(model_key)

    def list_models(self, models_dir: Path) -> list[dict]:
        return [runner.describe(models_dir) for runner in self._runners]
