from __future__ import annotations

from pathlib import Path
from typing import Callable

from PIL import Image

from .base import BaseRunner
from ..utils import frames_to_video


class StableVideoDiffusionRunner(BaseRunner):
    model_key = "svd-img2vid"
    display_name = "Stable Video Diffusion (Image-to-Video)"
    modes_supported = ("image-to-video",)
    model_subdir = "svd"
    required_files = ("model_index.json",)

    def generate(
        self,
        *,
        job: dict,
        output_dir: Path,
        models_dir: Path,
        log: Callable[[str], None],
    ) -> None:
        image_path = Path(job.get("meta", {}).get("inputImagePath", ""))
        if not image_path.exists():
            raise ValueError("Image input is required for svd-img2vid")

        try:
            import torch
            from diffusers import StableVideoDiffusionPipeline
        except Exception as exc:  # pragma: no cover - import path depends on env
            raise RuntimeError(
                "svd-img2vid requires torch and diffusers. Install apps/api/requirements.txt"
            ) from exc

        model_dir = models_dir / self.model_subdir
        fps = int(job.get("fps", 8))
        duration = int(job.get("durationSec", 2))
        width = int(job.get("width", 576))
        height = int(job.get("height", 320))
        num_frames = max(8, min(64, fps * duration))

        device = "cpu"
        dtype = torch.float32
        if torch.cuda.is_available():
            device = "cuda"
            dtype = torch.float16
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            device = "mps"
            dtype = torch.float32

        log(f"Loading SVD pipeline from {model_dir}")
        pipe = StableVideoDiffusionPipeline.from_pretrained(
            str(model_dir),
            torch_dtype=dtype,
            local_files_only=True,
        )
        pipe = pipe.to(device)
        if device in {"cpu", "mps"}:
            pipe.enable_attention_slicing()
            pipe.enable_vae_slicing()

        image = Image.open(image_path).convert("RGB").resize((width, height))
        seed = job.get("seed")
        generator = None
        if seed is not None:
            generator_device = "cuda" if device == "cuda" else "cpu"
            generator = torch.Generator(device=generator_device).manual_seed(int(seed))

        log(f"Running SVD on {device} with {num_frames} frames")
        result = pipe(
            image=image,
            num_frames=num_frames,
            decode_chunk_size=8,
            generator=generator,
            motion_bucket_id=127,
            noise_aug_strength=0.02,
        )

        frames = result.frames[0] if isinstance(result.frames, list) else result.frames
        frames_to_video(frames, output_dir / "result.mp4", fps)
        log("SVD generation finished")
