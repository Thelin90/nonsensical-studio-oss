"""Paths and settings for this machine. The only place adapters look up locations."""

import os
import re
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent  # the installed engine: code, prompts, fonts, saved queries
TOOLS = next((p for p in (PACKAGE / "tools", PACKAGE.parents[1] / "tools") if p.exists()), PACKAGE / "tools")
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
# Real pictures of a real subject come from Commons (adapters/research/archives.py): read only, no keys.
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# Picture licences we keep (domain/research/references.py): public domain, CC0 and CC BY, never NC, ND or SA.
REFERENCE_LICENCES = r"public domain|pd( .*)?|cc0( 1\.0)?|cc by( \d\.\d)?"
LOGS = ROOT / "logs"  # long jobs log here; the lake explorer's Jobs tab shows them
MACHINE_DB = ROOT / "machine.db"  # `studio machine`: each topic's state and every step run
EXPORTS = ROOT / "exports"  # the folder publish target
PUBLISH_TARGET = os.environ.get("PUBLISH_TARGET", "folder")  # folder: no audience, so the flow ends at published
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

# Narrator: Chatterbox cloned from a clean recording of YOUR OWN voice (or one you have consent to clone),
# saved as research/voices/owner_ref.wav (git-ignored).
# Picked by ear on 2026-12-13 over the bm_lewis clone: "makes it very unique". Real human voice also helps authenticity.
CHATTERBOX_DIR = Path.home() / "code" / "chatterbox"
DEEPFILTER_DIR = Path.home() / "code" / "deepfilter"  # optional: cleans echo and noise from the cloned voice
VIDEO_GEN_DIR = Path(os.environ.get("VIDEO_GEN_DIR", Path.home() / "code" / "video-gen"))  # torch workers: own venv
VOICE_REFERENCE = RESEARCH / "voices" / "owner_ref.wav"
NARRATOR_WORDS_PER_SECOND = 2.92  # owner clone, measured on a hook A/B (bm_lewis clone: 2.44)
CHATTERBOX_EXAGGERATION = 1.0
CHATTERBOX_CFG = 0.25
_LIGHTNING = (
    Path.home()
    / ".cache/huggingface/hub/models--lightx2v--Qwen-Image-Lightning/snapshots"
    / "d468c534b360e0754c6bf9e38ed49e1e09cd2e2a/Qwen-Image-Edit-2509"
)
QWEN_EDIT_MODEL = os.environ.get("QWEN_EDIT_MODEL", "qwen-image-edit-2511")  # 2511 keeps a subject across images
QWEN_LIGHTNING = {n: _LIGHTNING / f"Qwen-Image-Edit-2509-Lightning-{n}steps-V1.0-bf16.safetensors" for n in (4, 8)}
WHISPER_MODEL = "small"


def prompt_files() -> list[Path]:
    """The prompt templates: the engine's own, or the workspace's prompts/<same name> when there is one."""
    return _override(PACKAGE / "prompts", ROOT / "prompts", "*.md")


def prompt_file(name: str) -> Path:
    return next(p for p in prompt_files() if p.name == name)


def query_seeds() -> dict[str, Path]:
    """Saved queries loaded at lake build, by who wrote them: the engine's defaults, the workspace's own."""
    seeds = {"engine": TOOLS / "queries" / "default" / "queries.sql", "workspace": ROOT / "knowledge" / "queries.sql"}
    return {by: p for by, p in seeds.items() if p.exists()}


def _override(shipped: Path, workspace: Path, pattern: str) -> list[Path]:
    files = {p.name: p for folder in (shipped, workspace) for p in folder.glob(pattern)}
    return [files[name] for name in sorted(files)]


def load_hf_token() -> str | None:
    """HF_TOKEN from the environment, else from its export line in ~/.zshrc. Never printed."""
    if token := os.environ.get("HF_TOKEN"):
        return token
    zshrc = Path.home() / ".zshrc"
    found = re.search(
        r"^\s*(?:export\s+)?HF_TOKEN=['\"]?([^'\"\s]+)", zshrc.read_text() if zshrc.exists() else "", re.M
    )
    return found.group(1) if found else None


def tool_env() -> dict[str, str]:
    env = dict(os.environ)
    if token := load_hf_token():
        env["HF_TOKEN"] = token
    return env


# ACE-Step 1.5 (MIT) lives in its own folder and environment: torch + MLX would clash with ours.
ACE_STEP_DIR = Path.home() / "code" / "ace-step"


# Peak memory per heavy model in GB (adapters/project/memory.admit waits until it fits). Wan from `just wan-profile`
# (gpu_peak, a14b-576); the others are first estimates until `just perf` measures them.
PEOPLE_QUERIES = ("person",)  # what the take's people check looks for (OWLv2 text queries)
PEOPLE_FRAMES = 12  # sampled frames per take
MODEL_MEMORY = {"wan": 27.8, "qwen-edit": 20.0, "flux": 14.0}


# Wan animation profiles (`animate --profile`); chosen by the inference A/B (docs/inference-ab.md).
# base = today's quality reference; fastwan = FastVideo's DMD-distilled TI2V-5B (Apache 2.0), 3 steps, no CFG.
_FAST: dict[str, object] = {"guidance": 1.0, "cache": 0.0, "width": 704, "height": 1280}
# A14B Q4 GGUF + Lightning 4-step I2V LoRA at 480x832, 16 fps -> upscaled to 704x1280 and interpolated to 24
_A14B: dict[str, object] = {"model": "a14b", "steps": 4, **_FAST, "width": 480, "height": 832, "fps": 16}
# 576x1024: sharper (+35%) and steadier hands, ~15 min a take (docs/inference-ab.md, 2026-12-25)
_A14B_576 = {**_A14B, "width": 576, "height": 1024}
# FastWan started from the still noised to t=757 (2 DMD steps): keeps the painting and the subject
_ANCHOR: dict[str, object] = {"model": "fastwan", "steps": 2, **_FAST, "anchor": 757}
ANIMATE_PROFILES: dict[str, dict[str, object]] = {
    "base": {"model": "base", "steps": 40, "guidance": 5.0, "cache": 0.05, "width": 704, "height": 1280},
    "a14b": _A14B,
    "a14b-576": _A14B_576,
    "a14b-576-1x": {**_A14B_576, "one_expert": True},  # one expert in memory (~10 GB of weights instead of ~19)
    "fastwan": {"model": "fastwan", "steps": 3, **_FAST},
    "fastwan-anchor": _ANCHOR,
    # start latent = the still VAE-encoded as a frozen clip ("frame" repeat still repainted: restyle 22)
    "fastwan-anchor-video": {**_ANCHOR, "anchor_mode": "video"},
    # one DMD step from the frozen-clip latent noised only to t=522: the least the model can repaint
    "fastwan-anchor-low": {**_ANCHOR, "steps": 1, "anchor": 522, "anchor_mode": "video"},
}
