"""A project seen through one version's lineup (docs/data-lake.md, "Shorts and the pick eval"): clip_path points at
the version's takes instead of clips/, and the render goes to build/versions/, so any version can be rendered with
narration, music and captions without touching clips/ or short-animated.mp4."""

from pathlib import Path

from nonsensical_studio.adapters.project.fs_project import FsProject


class LineupProject(FsProject):
    def __init__(self, root: Path, lineup: dict[int, str], out: Path) -> None:
        super().__init__(root)
        self.lineup, self.out = lineup, out

    def clip_path(self, index: int) -> Path:
        take = self.lineup.get(index)
        return self.root.parent / take if take else self.out.parent / "no-clip" / f"{index:02d}.mp4"

    def animated_video_path(self) -> Path:
        return self.out

    def work_dir(self) -> Path:
        path = self.out.parent / (self.out.stem + "-work")
        path.mkdir(parents=True, exist_ok=True)
        return path
