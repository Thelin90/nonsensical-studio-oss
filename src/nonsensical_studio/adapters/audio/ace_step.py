"""Background music with ACE-Step, run in its own environment."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from nonsensical_studio.config import ACE_STEP_DIR

NEGATIVE = "vocals, singing, lyrics, speech"


def _toml(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


class AceStepMusic:
    """Instrumental music with ACE-Step 1.5 (MIT licence; generated music may be used commercially).

    Runs ACE-Step's own CLI in its own environment (~/code/ace-step/.venv) with a generated config.
    """

    def __init__(self, root: Path = ACE_STEP_DIR) -> None:
        self.root = root
        self.python = root / ".venv" / "bin" / "python"
        if not self.python.exists():
            raise SystemExit(f"ACE-Step is not installed: run `cd {root} && uv sync`")

    def generate(self, style: str, seconds: float, seed: int, out: Path) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            save_dir = Path(tmp) / "out"
            config = {
                "task_type": "text2music",
                "caption": f"{style}, instrumental, no vocals",
                "lyrics": "[Instrumental]",
                "instrumental": True,
                "duration": round(seconds, 1),
                "seed": seed,
                "use_random_seed": False,
                "batch_size": 1,
                "audio_format": "wav",
                "save_dir": str(save_dir),
                "thinking": False,
                "lm_negative_prompt": NEGATIVE,
            }
            cfg = Path(tmp) / "music.toml"
            cfg.write_text("".join(f"{k} = {_toml(v)}\n" for k, v in config.items()))
            subprocess.run([str(self.python), "cli.py", "--config", str(cfg)], cwd=self.root, check=True)
            wavs = sorted(save_dir.rglob("*.wav"), key=lambda p: p.stat().st_mtime)
            if not wavs:
                raise RuntimeError(f"ACE-Step wrote no audio into {save_dir}")
            shutil.move(str(wavs[-1]), out)
