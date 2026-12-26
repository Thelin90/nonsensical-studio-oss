"""Runs inside ~/code/video-gen/.venv (torch + diffusers), never imported by the studio.

usage: python wan_worker.py IMAGE PROMPT OUT SEED FRAMES STEPS WIDTH HEIGHT
       [GUIDANCE] [CACHE] [MODEL] [FPS] [ANCHOR] [ANCHOR_MODE]

MODEL: "base" (Wan2.2-TI2V-5B, ~40 steps with CFG) or "fastwan" (FastVideo's DMD-distilled transformer, Apache 2.0:
3 steps, no CFG). CACHE: FirstBlockCache threshold, 0 = off (typical 0.05-0.1). FPS: written to the mp4.
ANCHOR (fastwan, 0 = off): start the DMD schedule at this timestep from the still's latent noised to it, so the
model only adds motion; ANCHOR_MODE "frame" repeats the still's latent, "video" VAE-encodes it as a frozen clip.
Memory: the ~11 GB text encoder is freed before denoising and the VAE decodes in tiles, so 704x1280 fits in 24 GB.
Prints one JSON line {"profile": ...} (worker_profile.py).
"""

import sys
from typing import Any

import torch
from diffusers import WanImageToVideoPipeline, WanTransformer3DModel
from diffusers.hooks import FirstBlockCacheConfig
from diffusers.utils import export_to_video, load_image
from worker_profile import Profiler, free_mps, report

NEGATIVE = (
    "head, beak, comb, eyes, face, blood, gore, wound, extra limbs, three legs, extra legs, turning around, "
    "deformed, morphing, flicker, text, watermark, signature, blurry, static, frozen"
)
BASE = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
FASTWAN = "FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers"
DMD_TIMESTEPS = (1000.0, 757.0, 522.0)  # FastWan model card: --dmd-denoising-steps "1000,757,522"


class DmdScheduler:
    """Few-step DMD sampling as FastVideo does it: at each timestep predict the clean latent from the flow
    prediction (x0 = x - sigma * v), then re-noise it to the next timestep with fresh noise; the last step
    returns x0. Implements just what WanImageToVideoPipeline calls (set_timesteps, timesteps, order, step)."""

    order = 1

    def __init__(self, seed: int, start: float = 1000.0) -> None:
        self.config = type("Config", (), {"num_train_timesteps": 1000})()
        self.generator = torch.Generator("cpu").manual_seed(seed + 1)
        self.schedule = tuple(t for t in DMD_TIMESTEPS if t <= start)
        self.timesteps = torch.tensor(self.schedule)

    def set_timesteps(self, num_inference_steps: int, device: "str | torch.device | None" = None) -> None:
        self.timesteps = torch.tensor(self.schedule[:num_inference_steps], device=device)

    def step(self, model_output: torch.Tensor, t: torch.Tensor, sample: torch.Tensor, return_dict: bool = False):
        steps = [float(x) for x in self.timesteps]
        i = steps.index(float(t))
        sigma = steps[i] / 1000.0
        x0 = sample.float() - sigma * model_output.float()
        if i + 1 < len(steps):
            nxt = steps[i + 1] / 1000.0
            noise = torch.randn(x0.shape, generator=self.generator, dtype=torch.float32).to(x0.device)
            x0 = (1 - nxt) * x0 + nxt * noise
        return (x0.to(sample.dtype),)


def anchor_to_still(pipe: WanImageToVideoPipeline, sigma: float, mode: str = "frame") -> None:
    """Make the pipeline start from the still's latent, repeated over every latent frame and noised to sigma
    (flow matching: x = (1 - sigma) * x0 + sigma * noise), instead of pure noise. TI2V-5B already pins frame 0
    to the still at every step; this also gives frames 1..n the still's colours, style and subject."""
    original = pipe.prepare_latents

    def prepare(*args: Any, **kwargs: Any) -> Any:
        out = original(*args, **kwargs)
        if len(out) != 3:  # only the TI2V path (expand_timesteps) returns (noise, condition, first_frame_mask)
            return out
        noise, condition, mask = out
        if mode == "video":  # the still as a frozen clip, through the video VAE (temporal compression 4x)
            image, frames = args[0], int(args[5])
            clip = image.unsqueeze(2).repeat(1, 1, frames, 1, 1).to(pipe.vae.device, pipe.vae.dtype)
            with torch.no_grad():
                z = pipe.vae.encode(clip).latent_dist.mode()
            mean = torch.tensor(pipe.vae.config.latents_mean).view(1, -1, 1, 1, 1).to(z.device, z.dtype)
            std = 1.0 / torch.tensor(pipe.vae.config.latents_std).view(1, -1, 1, 1, 1).to(z.device, z.dtype)
            still = ((z - mean) * std).to(noise.device, noise.dtype)
        else:
            still = condition.expand_as(noise).to(noise.dtype)
        return (1 - sigma) * still + sigma * noise, condition, mask

    pipe.prepare_latents = prepare


def run(prof: Profiler) -> None:
    image, prompt, out, seed, frames, steps, width, height = sys.argv[1:9]
    extra = sys.argv[9:] + ["5.0", "0.0", "base", "24", "0.0", "frame"][len(sys.argv[9:]) :]
    guidance_s, cache_s, model, fps_s, anchor_s, anchor_mode = extra[:6]
    guidance, cache, fps, anchor = float(guidance_s), float(cache_s), int(fps_s), float(anchor_s)
    with prof.phase("load"):
        if model == "fastwan":
            transformer = WanTransformer3DModel.from_pretrained(
                FASTWAN, subfolder="transformer", torch_dtype=torch.bfloat16
            )
            pipe = WanImageToVideoPipeline.from_pretrained(BASE, transformer=transformer, torch_dtype=torch.bfloat16)
            pipe.scheduler = DmdScheduler(int(seed), anchor or 1000.0)
            guidance, cache = 1.0, 0.0  # distilled without CFG; caching 3 steps would skip real work
            if anchor:
                anchor_to_still(pipe, anchor / 1000.0, anchor_mode)
        else:
            pipe = WanImageToVideoPipeline.from_pretrained(BASE, torch_dtype=torch.bfloat16)
    with prof.phase("text_encode"):
        pipe.text_encoder.to("mps")
        with torch.no_grad():
            embeds, negative = pipe.encode_prompt(prompt, NEGATIVE, do_classifier_free_guidance=True, device="mps")
        pipe.text_encoder = None
        free_mps()
    with prof.phase("to_device"):
        pipe.to("mps")
        pipe.vae.enable_tiling()
    if cache > 0:
        pipe.transformer.enable_cache(FirstBlockCacheConfig(threshold=cache))
    still = load_image(image).resize((int(width), int(height)))

    prof.start_steps()
    generator = torch.Generator("cpu").manual_seed(int(seed))
    video = pipe(image=still, prompt_embeds=embeds, negative_prompt_embeds=negative, height=int(height),
                 width=int(width), num_frames=int(frames), num_inference_steps=int(steps), guidance_scale=guidance,
                 generator=generator, callback_on_step_end=prof.on_step).frames[0]  # fmt: skip
    prof.end_steps("decode")
    with prof.phase("export"):
        export_to_video(video, out, fps=fps)


if __name__ == "__main__":
    report(run)
