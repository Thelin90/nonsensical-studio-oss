from collections.abc import Callable
from pathlib import Path

from nonsensical_studio.models.render.timeline import Timeline

VideoRenderer = Callable[[Timeline, Path, Path], None]  # (timeline, workdir, out)
