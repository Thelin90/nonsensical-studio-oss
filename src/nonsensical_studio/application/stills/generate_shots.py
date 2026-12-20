"""Paint the stills, one per narration line, with optional extra tries."""

from nonsensical_studio.application.stills.edit_shots import keep
from nonsensical_studio.ports.project.project_repository import ProjectRepository
from nonsensical_studio.ports.stills.image_generator import ImageGenerator

BASE_SEED = 1000


def generate_shots(
    repo: ProjectRepository,
    images: ImageGenerator,
    hook_tries: int = 3,
    only: list[int] | None = None,
    tries: int = 0,
) -> list[str]:
    """One picture per prompt (skipping ones that exist), plus alternative tries to pick from.

    Shot 1 (the hook) always gets `hook_tries - 1` alternatives. With `only`, just those
    shots get `tries` alternatives in the tries folder, leaving the chosen shot untouched.
    Returns the paths written.
    """
    prompts = repo.load_script().prompts
    written: list[str] = []
    for index, prompt in enumerate(prompts, start=1):
        if only and index not in only:
            continue
        main = repo.shot_path(index)
        if not only and not main.exists():
            images.generate(prompt, BASE_SEED, main)
            written.append(str(main))
        extra = tries if only else (hook_tries - 1 if index == 1 else 0)
        for n in range(2, extra + 2):
            seed = BASE_SEED * n
            alt = repo.try_path(index, seed)
            sidecar = alt.with_suffix(".prompt.txt")  # which prompt made this try
            stale = alt.exists() and (not sidecar.exists() or sidecar.read_text() != prompt)
            if stale:  # a reworded prompt: keep the old try aside (never lost) and make a new one
                keep(alt)
                keep(sidecar)
            if not alt.exists():
                images.generate(prompt, seed, alt)
                sidecar.write_text(prompt)
                written.append(str(alt))
    return written
