from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable


class BaseRunner(ABC):
    model_key: str
    display_name: str
    modes_supported: tuple[str, ...]
    model_subdir: str | None = None
    required_files: tuple[str, ...] = ()

    def check_ready(self, models_dir: Path) -> tuple[bool, list[str]]:
        if self.model_subdir is None:
            return True, []

        model_dir = models_dir / self.model_subdir
        missing: list[str] = []
        if not model_dir.exists():
            missing.append(str(model_dir))
            return False, missing

        for rel in self.required_files:
            expected = model_dir / rel
            if not expected.exists():
                missing.append(str(expected))

        return len(missing) == 0, missing

    def describe(self, models_dir: Path) -> dict:
        is_ready, missing = self.check_ready(models_dir)
        return {
            "modelKey": self.model_key,
            "displayName": self.display_name,
            "modeSupported": list(self.modes_supported),
            "isReady": is_ready,
            "missingFiles": missing,
        }

    @abstractmethod
    def generate(
        self,
        *,
        job: dict,
        output_dir: Path,
        models_dir: Path,
        log: Callable[[str], None],
    ) -> None:
        raise NotImplementedError
