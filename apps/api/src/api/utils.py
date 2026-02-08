from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
import os
import shutil

import imageio.v2 as imageio
import numpy as np
from PIL import Image


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_int(value: str | None, default: int, *, minimum: int | None = None) -> int:
    if value is None or value == "":
        result = default
    else:
        result = int(value)
    if minimum is not None and result < minimum:
        raise ValueError(f"Value must be >= {minimum}")
    return result


def error_summary(exc: Exception) -> str:
    return f"{exc.__class__.__name__}: {exc}"


def frames_to_video(frames: Iterable[object], output_path: Path, fps: int) -> None:
    _ensure_ffmpeg_executable()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with imageio.get_writer(output_path, fps=fps, codec="libx264", format="FFMPEG") as writer:
        for frame in frames:
            writer.append_data(_to_rgb_array(frame))


def _to_rgb_array(frame: object) -> np.ndarray:
    if isinstance(frame, np.ndarray):
        if frame.ndim == 2:
            frame = np.stack([frame] * 3, axis=-1)
        if frame.shape[-1] == 4:
            frame = frame[:, :, :3]
        return frame.astype(np.uint8)

    if isinstance(frame, Image.Image):
        return np.asarray(frame.convert("RGB"), dtype=np.uint8)

    return np.asarray(frame, dtype=np.uint8)


def _ensure_ffmpeg_executable() -> None:
    existing = os.environ.get("IMAGEIO_FFMPEG_EXE")
    if existing:
        return

    resolved = shutil.which("ffmpeg")
    if resolved:
        os.environ["IMAGEIO_FFMPEG_EXE"] = resolved
        return

    try:
        import imageio_ffmpeg

        candidate = imageio_ffmpeg.get_ffmpeg_exe()
        if candidate:
            if Path(candidate).is_absolute() and Path(candidate).exists():
                os.environ["IMAGEIO_FFMPEG_EXE"] = candidate
                return

            resolved = shutil.which(candidate)
            if resolved:
                os.environ["IMAGEIO_FFMPEG_EXE"] = resolved
                return
    except Exception:
        pass

    for candidate in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if Path(candidate).exists():
            os.environ["IMAGEIO_FFMPEG_EXE"] = candidate
            return
