"""Past versions of a committed file, from git (docs/data-lake.md: older takes did not record their prompt, so the
lake recovers it from the history of animate.json and the take key)."""

import json
import subprocess
from pathlib import Path


def file_versions(repo: Path, rel: str) -> list[tuple[str, str]]:
    """(commit time ISO, file text) for every commit that changed `rel`, oldest first."""
    log = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=%H %cI", "--", rel], capture_output=True, text=True, check=False
    ).stdout.split("\n")
    out = []
    for line in reversed([x for x in log if x.strip()]):
        sha, when = line.split(" ", 1)
        show = subprocess.run(["git", "-C", str(repo), "show", f"{sha}:{rel}"], capture_output=True, text=True)
        if show.returncode == 0:
            out.append((when[:19], show.stdout))
    return out


def motion_prompt_versions(repo: Path, project: str) -> dict[int, list[tuple[str, str]]]:
    """shot -> [(commit time, prompt text)] for every committed wording of that shot's motion prompt, oldest first."""
    shots: dict[int, list[tuple[str, str]]] = {}
    for when, text in file_versions(repo, f"projects/{project}/animate.json"):
        try:
            spec = json.loads(text)
        except json.JSONDecodeError:
            continue
        for shot, s in spec.items():
            prompt = (s if isinstance(s, dict) else {"prompt": s}).get("prompt")
            seen = [t for _, t in shots.get(int(shot), [])]
            if prompt and prompt not in seen:
                shots.setdefault(int(shot), []).append((when, prompt))
    return shots
