from collections.abc import Callable
from pathlib import Path

ThumbnailRenderer = Callable[[Path, list[str], Path], None]  # (picture, title lines, out)
