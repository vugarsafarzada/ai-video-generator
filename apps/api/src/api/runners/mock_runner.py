from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw

from .base import BaseRunner
from ..utils import frames_to_video


class MockRunner(BaseRunner):
    model_key = "mock-basic"
    display_name = "Mock Generator (No model needed)"
    modes_supported = ("text-to-video", "image-to-video")
    model_subdir = None

    def generate(
        self,
        *,
        job: dict,
        output_dir: Path,
        models_dir: Path,
        log: Callable[[str], None],
    ) -> None:
        width = int(job.get("width", 512))
        height = int(job.get("height", 320))
        fps = int(job.get("fps", 8))
        duration = int(job.get("durationSec", 2))
        total_frames = max(1, fps * duration)

        prompt = job.get("prompt", "")
        mode = job.get("mode", "text-to-video")

        log("Mock generation started")
        frames = [self._render_frame(i, total_frames, width, height, mode, prompt) for i in range(total_frames)]
        frames_to_video(frames, output_dir / "result.mp4", fps)
        log("Mock generation finished")

    def _render_frame(
        self,
        frame_index: int,
        total_frames: int,
        width: int,
        height: int,
        mode: str,
        prompt: str,
    ) -> np.ndarray:
        progress = frame_index / max(total_frames - 1, 1)
        base = np.zeros((height, width, 3), dtype=np.uint8)
        base[:, :, 0] = np.uint8(20 + 150 * progress)
        base[:, :, 1] = np.uint8(90 + 70 * (1.0 - progress))
        base[:, :, 2] = np.uint8(180 - 100 * progress)

        image = Image.fromarray(base, mode="RGB")
        draw = ImageDraw.Draw(image)

        draw.rectangle([(16, 16), (width - 16, 80)], outline=(255, 255, 255), width=2)
        draw.text((24, 26), f"AI Video Generator - {mode}", fill=(255, 255, 255))
        draw.text((24, 48), f"Frame {frame_index + 1}/{total_frames}", fill=(255, 255, 255))

        snippet = prompt.strip()[:80] if prompt else "(empty prompt)"
        draw.rectangle([(16, height - 100), (width - 16, height - 16)], fill=(0, 0, 0))
        draw.text((24, height - 84), f"Prompt: {snippet}", fill=(245, 245, 245))

        return np.asarray(image, dtype=np.uint8)
