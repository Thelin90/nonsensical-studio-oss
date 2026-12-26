"""Paths and settings for this machine. The only place adapters look up locations."""

import os
import re
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent  # the installed engine: code, prompts, fonts, saved queries
# The workspace: projects, knowledge, research, logs and CLAUDE.md. `just` runs in its folder, so that is the default.
ROOT = Path(os.environ.get("STUDIO_HOME", Path.cwd())).resolve()
VENV_BIN = Path(sys.prefix) / "bin"  # mflux and mlx-audio are installed next to the engine
PROJECTS = Path(os.environ.get("STUDIO_PROJECTS", ROOT / "projects"))  # a worktree can point at the real media
RESEARCH = ROOT / "research"
# The judges run on an open-weight model (adapters/llm/llm.py): Ollama on the Mac. LLM_API, LLM_ENDPOINT, LLM_MODEL
# and LLM_CONTEXT in the environment override these (a vLLM server on a GPU host, another model).
LLM_API = "ollama"  # or "openai" for vLLM and other OpenAI-compatible servers
LLM_ENDPOINT = "http://localhost:11434"
LLM_CONTEXT = 16384  # tokens of prompt + answer; Ollama's default 4,096 cut the judges off
LLM_MODEL = "qwen3-vl:8b-instruct"
LOGS = ROOT / "logs"  # long jobs log here; the lake explorer's Jobs tab shows them
FONTS = PACKAGE / "fonts"
CAPTION_FONT = FONTS / "Anton-Regular.ttf"
TITLE_FONT = FONTS / "AlfaSlabOne-Regular.ttf"

STYLE = (
    "Detailed 19th-century watercolour and ink painting, warm sepia and muted earth tones, "
    "fine pen linework, textured paper grain, moody atmospheric light, deep shadows, vertical composition."
)

CHANNEL_PROFILE = """Channel: Nonsensical, faceless YouTube Shorts of absurd-but-true history.
Format: 25-40 s, 9 painted stills (sepia watercolour and ink, 19th-century illustration look) with slow zooms,
a calm British narrator, word captions, a twist ending ("The only casualty? The pig.").
Fits: real, well-documented events that sound ridiculous (bizarre wars, animal mishaps, accidental disasters,
odd laws, eccentric rulers, failed inventions), mostly 1500-1950, any country, told with dry humour.
Shows well as still paintings: clear scenes, animals, crowds, ships, buildings, objects.
Does not fit: gore or atrocities, modern politics or living people, conspiracy theories, sexual content,
anything that needs real footage or photos to make sense, topics too complex for 30 seconds."""

VOICE_MODEL = "mlx-community/Kokoro-82M-bf16"
VOICE_NAME = "bm_lewis"
VOICE_LANG = "b"
VOICE_SPEED = 1.05
# Narrator: Chatterbox cloned from a clean recording of YOUR OWN voice (or one you have consent to clone),
# saved as research/voices/owner_ref.wav (git-ignored).
# Picked by ear on 2026-12-13 over the bm_lewis clone: "makes it very unique". Real human voice also helps authenticity.
CHATTERBOX_DIR = Path.home() / "code" / "chatterbox"
DEEPFILTER_DIR = Path.home() / "code" / "deepfilter"  # optional: cleans echo and noise from the cloned voice
VIDEO_GEN_DIR = Path.home() / "code" / "video-gen"  # Wan 2.2 (torch/diffusers) lives in its own venv
VOICE_REFERENCE = RESEARCH / "voices" / "owner_ref.wav"
NARRATOR_WORDS_PER_SECOND = 2.92  # owner clone, measured on the Stubby hook A/B (bm_lewis clone: 2.44)
CHATTERBOX_EXAGGERATION = 1.0
CHATTERBOX_CFG = 0.25
_LIGHTNING = (
    Path.home()
    / ".cache/huggingface/hub/models--lightx2v--Qwen-Image-Lightning/snapshots"
    / "d468c534b360e0754c6bf9e38ed49e1e09cd2e2a/Qwen-Image-Edit-2509"
)
QWEN_LIGHTNING = {n: _LIGHTNING / f"Qwen-Image-Edit-2509-Lightning-{n}steps-V1.0-bf16.safetensors" for n in (4, 8)}
WHISPER_MODEL = "small"


def prompt_files() -> list[Path]:
    """The prompt templates: the engine's own, or the workspace's prompts/<same name> when there is one."""
    return _override(PACKAGE / "prompts", ROOT / "prompts", "*.md")


def prompt_file(name: str) -> Path:
    return next(p for p in prompt_files() if p.name == name)


def query_files() -> list[Path]:
    """Saved queries of the lake explorer: the engine's own plus the workspace's knowledge/queries/*.sql."""
    return _override(PACKAGE / "queries", ROOT / "knowledge" / "queries", "*.sql")


def _override(shipped: Path, workspace: Path, pattern: str) -> list[Path]:
    files = {p.name: p for folder in (shipped, workspace) for p in folder.glob(pattern)}
    return [files[name] for name in sorted(files)]


def load_hf_token() -> str | None:
    """HF_TOKEN from the environment, else from its export line in ~/.zshrc. Never printed."""
    if token := os.environ.get("HF_TOKEN"):
        return token
    zshrc = Path.home() / ".zshrc"
    if zshrc.exists():
        for line in zshrc.read_text().splitlines():
            m = re.match(r"\s*(?:export\s+)?HF_TOKEN=['\"]?([^'\"\s]+)", line)
            if m:
                return m.group(1)
    return None


def tool_env() -> dict[str, str]:
    env = dict(os.environ)
    if token := load_hf_token():
        env["HF_TOKEN"] = token
    return env


# ACE-Step 1.5 (MIT) lives in its own folder and environment: torch + MLX would clash with ours.
ACE_STEP_DIR = Path.home() / "code" / "ace-step"


# Wan animation profiles (`animate --profile`); chosen by the inference A/B (docs/inference-ab.md).
# base = today's quality reference; fastwan = FastVideo's DMD-distilled TI2V-5B (Apache 2.0), 3 steps, no CFG.
ANIMATE_PROFILES: dict[str, dict[str, object]] = {
    "base": {"model": "base", "steps": 40, "guidance": 5.0, "cache": 0.05, "width": 704, "height": 1280},
    # A14B Q4 GGUF + Lightning 4-step I2V LoRA at 480x832, 16 fps -> upscaled to 704x1280 and interpolated to 24
    "a14b": {"model": "a14b", "steps": 4, "guidance": 1.0, "cache": 0.0, "width": 480, "height": 832, "fps": 16},
    # the same at 576x1024: sharper (+35%) and steadier hands, ~15 min a take (docs/inference-ab.md, 2026-12-25)
    "a14b-576": {"model": "a14b", "steps": 4, "guidance": 1.0, "cache": 0.0, "width": 576, "height": 1024, "fps": 16},
    # the same with one expert in memory at a time (~10 GB of weights instead of ~19): to A/B against a14b-576
    "a14b-576-1x": {
        "model": "a14b",
        "steps": 4,
        "guidance": 1.0,
        "cache": 0.0,
        "width": 576,
        "height": 1024,
        "fps": 16,
        "one_expert": True,
    },
    "fastwan": {"model": "fastwan", "steps": 3, "guidance": 1.0, "cache": 0.0, "width": 704, "height": 1280},
    # FastWan started from the still noised to t=757 (2 DMD steps): keeps the painting and the subject (owner wants
    # FastWan's speed for longer videos, but plain FastWan repainted Stubby into another dog)
    "fastwan-anchor": {
        "model": "fastwan",
        "steps": 2,
        "guidance": 1.0,
        "cache": 0.0,
        "width": 704,
        "height": 1280,
        "anchor": 757,
    },
    # same, but the start latent is the still VAE-encoded as a frozen clip ("frame" repeat still repainted: restyle 22)
    "fastwan-anchor-video": {
        "model": "fastwan",
        "steps": 2,
        "guidance": 1.0,
        "cache": 0.0,
        "width": 704,
        "height": 1280,
        "anchor": 757,
        "anchor_mode": "video",
    },
    # one DMD step from the frozen-clip latent noised only to t=522: the least the model can repaint
    "fastwan-anchor-low": {
        "model": "fastwan",
        "steps": 1,
        "guidance": 1.0,
        "cache": 0.0,
        "width": 704,
        "height": 1280,
        "anchor": 522,
        "anchor_mode": "video",
    },
}
