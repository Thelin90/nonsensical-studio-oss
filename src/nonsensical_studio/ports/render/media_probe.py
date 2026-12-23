from collections.abc import Callable
from pathlib import Path

MediaProbe = Callable[[Path], float]  # seconds of a media file
