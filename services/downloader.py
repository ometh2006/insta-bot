"""
services/downloader.py — Instagram download logic using yt-dlp.

Supports:
  • Reels / Videos  → MP4
  • Photos / Carousels → image files
  • Audio extraction → MP3
  • Stories → MP4/image
"""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yt_dlp

from config import Config
from utils.file_utils import human_size
from utils.logger import setup_logger

logger = setup_logger(__name__)


@dataclass
class MediaMetadata:
    title: str = "Instagram Post"
    author: str = "Unknown"
    duration: int = 0
    description: str = ""
    thumbnail_url: str = ""
    media_type: str = "video"   # video | photo | carousel | story
    webpage_url: str = ""


@dataclass
class DownloadResult:
    success: bool
    file_path: Optional[Path] = None
    metadata: Optional[MediaMetadata] = None
    is_audio: bool = False
    is_carousel: bool = False
    photo_paths: list[Path] = field(default_factory=list)
    error: str = ""
    file_size_bytes: int = 0


def _base_opts(output_dir: Path, fmt: str = "best[ext=mp4]/best") -> dict:
    return {
        "format": fmt,
        "outtmpl": str(output_dir / "%(title).60s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": False,      # allow carousel/multi-post
        "geo_bypass": True,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
                "Mobile/15E148 Safari/604.1"
            ),
        },
        "socket_timeout": Config.DOWNLOAD_TIMEOUT,
        "retries": 3,
        "fragment_retries": 3,
        "extractor_args": {
            "instagram": {}
        },
    }


def _audio_opts(output_dir: Path) -> dict:
    opts = _base_opts(output_dir, "bestaudio/best")
    opts["postprocessors"] = [{
        "key": "FFmpegExtractAudio",
        "preferredcodec": "mp3",
        "preferredquality": "192",
    }]
    return opts


async def fetch_metadata(url: str) -> MediaMetadata:
    """Quick info probe — no download."""
    def _probe():
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": False,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=False)

    try:
        info = await asyncio.wait_for(asyncio.to_thread(_probe), timeout=25)
    except Exception:
        return MediaMetadata(webpage_url=url)

    # Detect carousel (multiple entries)
    is_carousel = info.get("_type") == "playlist" or bool(info.get("entries"))
    media_type = "carousel" if is_carousel else (
        "photo" if info.get("ext") in ("jpg", "jpeg", "png", "webp") else "video"
    )

    return MediaMetadata(
        title=info.get("title") or "Instagram Post",
        author=info.get("uploader") or info.get("channel") or "Unknown",
        duration=int(info.get("duration") or 0),
        description=(info.get("description") or "")[:300],
        thumbnail_url=info.get("thumbnail") or "",
        media_type=media_type,
        webpage_url=info.get("webpage_url") or url,
    )


async def download_video(url: str, output_dir: Path) -> DownloadResult:
    """Download Instagram video/reel as MP4."""
    opts = _base_opts(output_dir)

    def _dl():
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=True)

    try:
        info = await asyncio.wait_for(asyncio.to_thread(_dl), timeout=Config.DOWNLOAD_TIMEOUT)
    except asyncio.TimeoutError:
        return DownloadResult(success=False, error="timeout")
    except yt_dlp.utils.DownloadError as exc:
        return DownloadResult(success=False, error=_classify(str(exc)))

    file_path = _find_file(output_dir)
    if not file_path:
        return DownloadResult(success=False, error="file_not_found")

    size = file_path.stat().st_size
    if size > Config.MAX_FILE_SIZE_MB * 1024 * 1024:
        file_path.unlink(missing_ok=True)
        return DownloadResult(success=False, error=f"too_large:{human_size(size)}")

    meta = MediaMetadata(
        title=info.get("title") or "Instagram Post",
        author=info.get("uploader") or "Unknown",
        duration=int(info.get("duration") or 0),
        description=(info.get("description") or "")[:300],
        webpage_url=info.get("webpage_url") or url,
    )
    return DownloadResult(success=True, file_path=file_path, metadata=meta, file_size_bytes=size)


async def download_audio(url: str, output_dir: Path) -> DownloadResult:
    """Extract audio as MP3."""
    opts = _audio_opts(output_dir)

    def _dl():
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=True)

    try:
        info = await asyncio.wait_for(asyncio.to_thread(_dl), timeout=Config.DOWNLOAD_TIMEOUT)
    except asyncio.TimeoutError:
        return DownloadResult(success=False, error="timeout", is_audio=True)
    except yt_dlp.utils.DownloadError as exc:
        return DownloadResult(success=False, error=_classify(str(exc)), is_audio=True)

    file_path = _find_file(output_dir, ext=".mp3")
    if not file_path:
        return DownloadResult(success=False, error="file_not_found", is_audio=True)

    meta = MediaMetadata(
        title=info.get("title") or "Instagram Audio",
        author=info.get("uploader") or "Unknown",
    )
    return DownloadResult(
        success=True, file_path=file_path, metadata=meta,
        is_audio=True, file_size_bytes=file_path.stat().st_size
    )


async def download_carousel(url: str, output_dir: Path) -> DownloadResult:
    """Download all images/videos in a carousel post."""
    opts = _base_opts(output_dir, "best")
    opts["outtmpl"] = str(output_dir / "%(autonumber)s_%(title).40s.%(ext)s")

    def _dl():
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=True)

    try:
        info = await asyncio.wait_for(asyncio.to_thread(_dl), timeout=Config.DOWNLOAD_TIMEOUT)
    except Exception as exc:
        logger.warning(f"Carousel download failed: {exc}")
        return DownloadResult(success=False, error="download_failed", is_carousel=True)

    files = sorted(output_dir.iterdir(), key=lambda f: f.stat().st_size, reverse=False)
    files = [f for f in files if f.is_file()]

    if not files:
        return DownloadResult(success=False, error="file_not_found", is_carousel=True)

    # Separate videos and images
    videos = [f for f in files if f.suffix.lower() in (".mp4", ".mov", ".webm")]
    images = [f for f in files if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]

    meta = MediaMetadata(
        title=info.get("title") or "Instagram Carousel",
        author=info.get("uploader") or "Unknown",
        media_type="carousel",
    )

    if videos:
        # Send first video
        file_path = videos[0]
        return DownloadResult(
            success=True, file_path=file_path, metadata=meta,
            is_carousel=False, file_size_bytes=file_path.stat().st_size
        )

    return DownloadResult(
        success=True, metadata=meta, is_carousel=True,
        photo_paths=images[:10],
    )


def _find_file(directory: Path, ext: str | None = None) -> Path | None:
    candidates = [
        f for f in directory.iterdir()
        if f.is_file() and (ext is None or f.suffix.lower() == ext)
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda f: f.stat().st_size)


def _classify(message: str) -> str:
    msg = message.lower()
    if "private" in msg or "login" in msg or "authentication" in msg:
        return "private"
    if "not available" in msg or "removed" in msg or "deleted" in msg or "does not exist" in msg:
        return "removed"
    if "geo" in msg or "region" in msg:
        return "geo_blocked"
    if "rate" in msg or "429" in msg or "too many" in msg:
        return "rate_limited"
    if "network" in msg or "connection" in msg or "timeout" in msg:
        return "network_error"
    return "download_failed"
