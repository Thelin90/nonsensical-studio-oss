"""Edit stills in place, keeping the originals."""

import shutil
from datetime import datetime
from pathlib import Path

from nonsensical_studio.ports.project.project_repository import ProjectRepository
from nonsensical_studio.ports.stills.image_editor import ImageEditor

SEED = 1


def keep(path: Path) -> None:
    """Move an existing file aside with a timestamp instead of overwriting it (nothing generated is ever lost)."""
    if path.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.move(path, path.with_name(f"{path.stem}-{stamp}{path.suffix}"))


def edit_shots(
    repo: ProjectRepository,
    editor: ImageEditor,
    shots: list[int],
    instruction: str,
    seed: int = SEED,
    from_current: bool = False,
    references: tuple[Path, ...] = (),
) -> list[str]:
    """Edit chosen shots in place (e.g. remove a head), keeping each original as edits/NN-original.png.

    By default editing starts from the original, so re-running with a better instruction never stacks edits.
    from_current=True edits the current still instead (a second edit on top of an approved one, such as moving a
    tool in a picture whose head was already removed). Every file that would be overwritten is kept with a
    timestamp: on 2026-12-09 a re-edit from the original overwrote Mike's approved headless still.
    """
    written = []
    for index in shots:
        shot = repo.shot_path(index)
        original = repo.edit_path(index, "original")
        if not original.exists():
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(shot, original)
        source = shot.with_name(f"{shot.stem}-source{shot.suffix}") if from_current else original
        if from_current:
            shutil.copy(shot, source)
        out = repo.edit_path(index, "edited")
        keep(out)
        editor.edit(source, instruction, seed, out, references)
        keep(shot)
        shutil.copy(out, shot)
        if from_current:
            source.unlink()  # a copy of the shot, which keep() already archived
        written.append(str(shot))
    return written
