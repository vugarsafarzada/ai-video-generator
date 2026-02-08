from __future__ import annotations

from pathlib import Path
import shutil
import types
from typing import Callable

from .base import BaseRunner
from ..utils import frames_to_video


class ModelScopeT2VRunner(BaseRunner):
    model_key = "modelscope-t2v"
    display_name = "ModelScope DAMO Text-to-Video"
    modes_supported = ("text-to-video",)
    model_subdir = "modelscope-t2v"
    required_files = ("model_index.json",)
    modelscope_required_files = (
        "configuration.json",
        "text2video_pytorch_model.pth",
        "VQGAN_autoencoder.pth",
        "open_clip_pytorch_model.bin",
    )

    def check_ready(self, models_dir: Path) -> tuple[bool, list[str]]:
        model_dir = models_dir / self.model_subdir
        if not model_dir.exists():
            return False, [str(model_dir)]

        diffusers_index = model_dir / "model_index.json"
        if diffusers_index.exists():
            return True, []

        missing: list[str] = []
        for rel in self.modelscope_required_files:
            candidate = model_dir / rel
            if not candidate.exists():
                missing.append(str(candidate))

        return len(missing) == 0, missing

    def generate(
        self,
        *,
        job: dict,
        output_dir: Path,
        models_dir: Path,
        log: Callable[[str], None],
    ) -> None:
        model_dir = models_dir / self.model_subdir
        prompt = (job.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("Prompt is required for modelscope-t2v")

        fps = int(job.get("fps", 8))
        duration = int(job.get("durationSec", 2))
        width = int(job.get("width", 256))
        height = int(job.get("height", 256))
        num_frames = max(8, min(64, fps * duration))

        if (model_dir / "model_index.json").exists():
            self._generate_with_diffusers(
                job=job,
                output_dir=output_dir,
                model_dir=model_dir,
                prompt=prompt,
                fps=fps,
                width=width,
                height=height,
                num_frames=num_frames,
                log=log,
            )
            return

        self._generate_with_modelscope(
            output_dir=output_dir,
            model_dir=model_dir,
            prompt=prompt,
            fps=fps,
            width=width,
            height=height,
            log=log,
        )

    def _generate_with_diffusers(
        self,
        *,
        job: dict,
        output_dir: Path,
        model_dir: Path,
        prompt: str,
        fps: int,
        width: int,
        height: int,
        num_frames: int,
        log: Callable[[str], None],
    ) -> None:
        import torch
        from diffusers import DiffusionPipeline

        device = "cpu"
        dtype = torch.float32
        if torch.cuda.is_available():
            device = "cuda"
            dtype = torch.float16
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            device = "mps"
            dtype = torch.float32

        log(f"Loading ModelScope pipeline from {model_dir}")
        pipe = DiffusionPipeline.from_pretrained(
            str(model_dir),
            torch_dtype=dtype,
            local_files_only=True,
        )
        pipe = pipe.to(device)
        if device in {"cpu", "mps"}:
            pipe.enable_attention_slicing()

        seed = job.get("seed")
        generator = None
        if seed is not None:
            generator_device = "cuda" if device == "cuda" else "cpu"
            generator = torch.Generator(device=generator_device).manual_seed(int(seed))

        call_args = {
            "prompt": prompt,
            "negative_prompt": (job.get("negativePrompt") or None),
            "num_inference_steps": 25,
            "num_frames": num_frames,
            "height": height,
            "width": width,
            "generator": generator,
        }

        log(f"Running ModelScope on {device} with {num_frames} frames")
        try:
            result = pipe(**call_args)
        except TypeError:
            # Compatibility for older pipelines that use video_length.
            call_args["video_length"] = call_args.pop("num_frames")
            result = pipe(**call_args)

        frames = None
        if hasattr(result, "frames"):
            frames = result.frames
        elif hasattr(result, "images"):
            frames = result.images

        if frames is None:
            raise RuntimeError("ModelScope pipeline did not return frames")

        frames = frames[0] if isinstance(frames, list) and frames and isinstance(frames[0], list) else frames
        frames_to_video(frames, output_dir / "result.mp4", fps)
        log("ModelScope generation finished")

    def _generate_with_modelscope(
        self,
        *,
        output_dir: Path,
        model_dir: Path,
        prompt: str,
        fps: int,
        width: int,
        height: int,
        log: Callable[[str], None],
    ) -> None:
        try:
            import torch
            from modelscope.outputs import OutputKeys
            from modelscope.pipelines import pipeline
            from modelscope.utils.constant import Tasks
        except Exception as exc:
            raise RuntimeError(
                "Your modelscope-t2v folder uses ModelScope (.pth) format, but native ModelScope "
                f"dependencies are not importable: {exc.__class__.__name__}: {exc}. "
                "Run: pip install -r apps/api/requirements.txt"
            ) from exc

        log(f"Running ModelScope native pipeline from {model_dir}")
        original_torch_load = torch.load
        # Compatibility patch for older ModelScope checkpoints on newer torch versions.
        def _compat_torch_load(*args, **kwargs):
            # torch>=2.6 changed default behavior; these checkpoints need full object loading.
            kwargs.setdefault("weights_only", False)
            if not torch.cuda.is_available():
                kwargs.setdefault("map_location", torch.device("cpu"))
            return original_torch_load(*args, **kwargs)

        torch.load = _compat_torch_load

        try:
            pipeline_device = "gpu" if torch.cuda.is_available() else "cpu"
            pipe = pipeline(
                task=Tasks.text_to_video_synthesis,
                model=str(model_dir),
                device=pipeline_device,
            )
            if not torch.cuda.is_available():
                # ModelScope's TextToVideoSynthesis uses an internal OpenCLIP encoder that
                # keeps a "cuda" device string by default. Force it to CPU to avoid
                # "Torch not compiled with CUDA enabled" on CPU-only builds.
                pipe.model.device = torch.device("cpu")
                if hasattr(pipe.model, "clip_encoder"):
                    pipe.model.clip_encoder.device = "cpu"
                    pipe.model.clip_encoder.to("cpu")
                    # ModelScope's FrozenOpenCLIPEmbedder implementation is brittle across
                    # open_clip versions (sequence layout and attention-mask handling changed).
                    # Patch it with a runtime-compatible implementation.
                    def _encode_with_transformer_compat(self, text_tokens):
                        x = self.model.token_embedding(text_tokens)
                        x = x + self.model.positional_embedding
                        attn_mask = getattr(self.model, "attn_mask", None)

                        # Try modern open_clip path first (N, L, D).
                        try:
                            x_modern = self.model.transformer(x, attn_mask=attn_mask)
                            return self.model.ln_final(x_modern)
                        except Exception:
                            # Fallback for older layouts (L, N, D) used by legacy checkpoints.
                            x_legacy = x.permute(1, 0, 2)
                            try:
                                x_legacy = self.model.transformer(x_legacy, attn_mask=attn_mask)
                            except Exception:
                                for block in self.model.transformer.resblocks:
                                    x_legacy = block(x_legacy, attn_mask=attn_mask)
                            x_legacy = x_legacy.permute(1, 0, 2)
                            return self.model.ln_final(x_legacy)

                    pipe.model.clip_encoder.encode_with_transformer = types.MethodType(
                        _encode_with_transformer_compat, pipe.model.clip_encoder
                    )
            # Bypass ModelScope's torchvision.io.write_video path to avoid PyAV hard dependency.
            # We run preprocess+forward and encode with our imageio-based writer.
            model_inputs = pipe.preprocess({"text": prompt, "height": height, "width": width})
            model_outputs = pipe.forward(model_inputs)
            video_tensor = model_outputs.get("video")
            if video_tensor is None:
                raise RuntimeError("ModelScope native pipeline did not return video tensor")

            frames = self._video_tensor_to_frames(video_tensor)
            target = output_dir / "result.mp4"
            frames_to_video(frames, target, fps)
            result = {OutputKeys.OUTPUT_VIDEO: str(target)}
        finally:
            torch.load = original_torch_load

        output_video = result.get(OutputKeys.OUTPUT_VIDEO) or result.get("output_video")
        if not output_video:
            raise RuntimeError("ModelScope native pipeline did not return output video path")

        source = Path(output_video)
        if not source.exists():
            raise RuntimeError(f"ModelScope output video not found: {source}")

        target = output_dir / "result.mp4"
        if source.resolve() != target.resolve():
            shutil.copy2(source, target)
        log("ModelScope native generation finished")

    def _video_tensor_to_frames(self, video_tensor):
        import torch

        if not isinstance(video_tensor, torch.Tensor):
            raise RuntimeError("ModelScope output video is not a torch.Tensor")

        if video_tensor.ndim != 5:
            raise RuntimeError(f"Unexpected video tensor shape: {tuple(video_tensor.shape)}")

        # ModelScope returns BCHFW normalized around mean/std=0.5.
        mean = torch.tensor([0.5, 0.5, 0.5], device=video_tensor.device).reshape(1, -1, 1, 1, 1)
        std = torch.tensor([0.5, 0.5, 0.5], device=video_tensor.device).reshape(1, -1, 1, 1, 1)
        video_tensor = video_tensor.mul(std).add(mean).clamp(0, 1)

        # BCHFW -> FH(B*W)C (batch videos concatenated horizontally)
        frames = video_tensor.permute(2, 3, 0, 4, 1).contiguous()
        frame_count, frame_h, batch_size, frame_w, channels = frames.shape
        frames = frames.reshape(frame_count, frame_h, batch_size * frame_w, channels)
        frames = (frames * 255.0).to(torch.uint8).cpu().numpy()

        return [frame for frame in frames]
