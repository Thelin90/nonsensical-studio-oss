"""Runs inside ~/code/video-gen/.venv (torch + diffusers + gguf), never imported by the studio.

usage: python wan14b_worker.py IMAGE PROMPT OUT SEED FRAMES STEPS WIDTH HEIGHT [FPS]

Wan 2.2 I2V-A14B (Apache 2.0) as two Q4_K_M GGUF experts (QuantStack, ~9.7 GB each: high-noise for the first
steps, low-noise for the rest) + the Wan2.2-Lightning 4-step I2V LoRA (lightx2v, Apache 2.0): 4 steps, no CFG.
Native 480p/720p at 16 fps; we generate 480x832 and upscale + interpolate after.

Memory (24 GB): the umt5 text encoder is used for the prompt and freed before the experts are loaded.
"""

import gc
import sys
from pathlib import Path

import torch
from diffusers import GGUFQuantizationConfig, WanImageToVideoPipeline, WanTransformer3DModel
from diffusers.utils import export_to_video, load_image
from huggingface_hub import hf_hub_download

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


def main() -> None:
    image, prompt, out, seed, frames, steps, width, height = sys.argv[1:9]
    fps = int(sys.argv[9]) if len(sys.argv) > 9 else 16
    pipe = WanImageToVideoPipeline.from_pretrained(
        BASE, transformer=None, transformer_2=None, torch_dtype=torch.bfloat16
    )
    pipe.text_encoder.to("mps")
    with torch.no_grad():
        embeds, negative = pipe.encode_prompt(prompt, NEGATIVE, do_classifier_free_guidance=False, device="mps")
    pipe.text_encoder = None
    gc.collect()
    torch.mps.empty_cache()
    pipe.transformer = expert("HighNoise", "transformer")
    pipe.transformer_2 = expert("LowNoise", "transformer_2")
    lora = Path(hf_hub_download(LORA, f"{LORA_DIR}/high_noise_model.safetensors"))
    pipe.load_lora_weights(str(lora), adapter_name="lightning")
    pipe.load_lora_weights(str(lora.with_name("low_noise_model.safetensors")), adapter_name="lightning_2",
                           load_into_transformer_2=True)  # fmt: skip
    pipe.to("mps")
    pipe.vae.enable_tiling()
    still = load_image(image).resize((int(width), int(height)))
    video = pipe(
        image=still,
        prompt_embeds=embeds,
        height=int(height),
        width=int(width),
        num_frames=int(frames),
        num_inference_steps=int(steps),
        guidance_scale=1.0,
        guidance_scale_2=1.0,
        generator=torch.Generator("cpu").manual_seed(int(seed)),
    ).frames[0]
    export_to_video(video, out, fps=fps)


if __name__ == "__main__":
    main()
