"""Runs inside ~/code/video-gen/.venv (torch + diffusers + gguf), never imported by the studio.

usage: python wan14b_worker.py IMAGE PROMPT OUT SEED FRAMES STEPS WIDTH HEIGHT [FPS] [--one-expert]

Wan 2.2 I2V-A14B (Apache 2.0) as two Q4_K_M GGUF experts (QuantStack, ~9.7 GB each: high-noise for the first
steps, low-noise for the rest) + the Wan2.2-Lightning 4-step I2V LoRA (lightx2v, Apache 2.0): 4 steps, no CFG.
Native 480p/720p at 16 fps; we generate 480x832 and upscale + interpolate after.

Memory (24 GB): the umt5 text encoder is used for the prompt and freed before the experts are loaded.
--one-expert keeps one expert in memory at a time (~10 GB instead of ~19 GB): the low-noise expert loads at its
first step, after the high-noise one is freed. Same weights, seeds and schedule.

Prints one JSON line {"profile": ...}: seconds per phase and per step, swap and GPU memory (worker_profile.py).
"""

import gc
import json
import sys
from pathlib import Path

import torch
from diffusers import GGUFQuantizationConfig, WanImageToVideoPipeline, WanTransformer3DModel
from diffusers.utils import export_to_video, load_image
from huggingface_hub import hf_hub_download
from worker_profile import Lazy, Memory, Profiler

BASE = "Wan-AI/Wan2.2-I2V-A14B-Diffusers"
GGUF = "QuantStack/Wan2.2-I2V-A14B-GGUF"
LORA = "lightx2v/Wan2.2-Lightning"
LORA_DIR = "Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1"
NEGATIVE = (
    "extra limbs, three legs, extra legs, turning around, deformed, morphing, flicker, "
    "text, watermark, signature, blurry, static, frozen"
)


def expert(name: str, subfolder: str) -> WanTransformer3DModel:
    path = hf_hub_download(GGUF, f"{name}/Wan2.2-I2V-A14B-{name}-Q4_K_M.gguf")
    return WanTransformer3DModel.from_single_file(
        path,
        quantization_config=GGUFQuantizationConfig(compute_dtype=torch.bfloat16),
        config=BASE,
        subfolder=subfolder,
        torch_dtype=torch.bfloat16,
    )


def low_noise_loader(pipe: WanImageToVideoPipeline, lora: Path, prof: Profiler) -> Lazy:
    """The low-noise expert, loaded at its first step once the high-noise expert is freed. The pipeline reads
    `pipe.transformer_2` fresh each step, so by then it no longer holds the high-noise expert."""

    def load() -> WanTransformer3DModel:
        with prof.phase("load_expert_2"):
            pipe.transformer = None
            gc.collect()
            torch.mps.empty_cache()
            low = expert("LowNoise", "transformer_2")
            state = pipe.lora_state_dict(str(lora.with_name("low_noise_model.safetensors")))
            pipe.load_lora_into_transformer(state, transformer=low, adapter_name="lightning_2")
            return low.to("mps")

    return Lazy(load)


def main() -> None:
    one_expert = "--one-expert" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    image, prompt, out, seed, frames, steps, width, height = args[:8]
    fps = int(args[8]) if len(args) > 8 else 16
    prof, memory = Profiler(), Memory().begin()
    error = ""
    try:
        run(prof, image, prompt, out, int(seed), int(frames), int(steps), int(width), int(height), fps, one_expert)
    except BaseException as e:
        error = repr(e)
        raise
    finally:
        print(json.dumps({"profile": prof.result(memory.finish(), error)}), flush=True)


def run(prof: Profiler, image: str, prompt: str, out: str, seed: int, frames: int, steps: int, width: int,
        height: int, fps: int, one_expert: bool) -> None:  # fmt: skip
    with prof.phase("load"):
        pipe = WanImageToVideoPipeline.from_pretrained(
            BASE, transformer=None, transformer_2=None, torch_dtype=torch.bfloat16
        )
    with prof.phase("text_encode"):
        pipe.text_encoder.to("mps")
        with torch.no_grad():
            embeds, _ = pipe.encode_prompt(prompt, NEGATIVE, do_classifier_free_guidance=False, device="mps")
        pipe.text_encoder = None
        gc.collect()
        torch.mps.empty_cache()
    lora = Path(hf_hub_download(LORA, f"{LORA_DIR}/high_noise_model.safetensors"))
    with prof.phase("load_experts"):
        pipe.transformer = expert("HighNoise", "transformer")
        pipe.load_lora_weights(str(lora), adapter_name="lightning")
        if not one_expert:
            pipe.transformer_2 = expert("LowNoise", "transformer_2")
            pipe.load_lora_weights(str(lora.with_name("low_noise_model.safetensors")), adapter_name="lightning_2",
                                   load_into_transformer_2=True)  # fmt: skip
    with prof.phase("to_device"):
        pipe.to("mps")
        pipe.vae.enable_tiling()
    if one_expert:
        pipe.transformer_2 = low_noise_loader(pipe, lora, prof)
    still = load_image(image).resize((width, height))

    def on_step(_pipe: object, i: int, t: object, kwargs: dict) -> dict:
        torch.mps.synchronize()
        prof.step()
        return kwargs

    prof.start_steps()
    video = pipe(
        image=still,
        prompt_embeds=embeds,
        height=height,
        width=width,
        num_frames=frames,
        num_inference_steps=steps,
        guidance_scale=1.0,
        guidance_scale_2=1.0,
        generator=torch.Generator("cpu").manual_seed(seed),
        callback_on_step_end=on_step,
    ).frames[0]
    prof.end_steps("decode")
    with prof.phase("export"):
        export_to_video(video, out, fps=fps)


if __name__ == "__main__":
    main()
