"""A benchmark channel's Shorts read with yt-dlp: titles, views, length and date. Metadata only, the video is never
downloaded, and requests are throttled (README "Ethics"). Free, no key (replaces the vidIQ credits)."""

from typing import Any

from nonsensical_studio.models.research.benchmark import BenchmarkVideo

LATEST = 20  # Shorts per channel: about one metadata request a second each


def to_video(info: dict[str, Any]) -> BenchmarkVideo:
    day = info.get("upload_date") or ""
    published = f"{day[:4]}-{day[4:6]}-{day[6:]}" if len(day) == 8 else ""
    return BenchmarkVideo(info.get("title") or "", int(info.get("view_count") or 0), int(info.get("duration") or 0),
                          published)  # fmt: skip


class YtdlpBenchmarks:
    """YouTube offers no "most popular" Shorts list yt-dlp can read, so both calls see the channel's latest Shorts;
    popular=True returns them by views. The channel is read once per run."""

    def __init__(self, latest: int = LATEST) -> None:
        self.latest = latest
        self._seen: dict[str, list[BenchmarkVideo]] = {}

    def shorts(self, handle: str, popular: bool) -> list[BenchmarkVideo]:
        if handle not in self._seen:
            self._seen[handle] = self._read(handle)
        videos = self._seen[handle]
        return sorted(videos, key=lambda v: v.views, reverse=True) if popular else videos

    def _read(self, handle: str) -> list[BenchmarkVideo]:
        import yt_dlp

        quiet = {"quiet": True, "no_warnings": True, "skip_download": True, "sleep_interval_requests": 1}
        with yt_dlp.YoutubeDL(quiet | {"extract_flat": True, "playlistend": self.latest}) as ydl:
            listing = ydl.extract_info(f"https://www.youtube.com/{handle}/shorts", download=False) or {}
        out = []
        with yt_dlp.YoutubeDL(quiet) as ydl:
            for entry in listing.get("entries") or []:
                info = ydl.extract_info(f"https://www.youtube.com/shorts/{entry['id']}", download=False, process=False)
                out.append(to_video(info or {}))
        return out
