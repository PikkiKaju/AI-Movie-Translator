"""Download a single YouTube video as a browser-compatible MP4."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ai_movie_translator.media.media_probe import (
    InvalidMediaError,
    MediaProbeUnavailableError,
    probe_mp4,
)

_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_INVALID_LINK = "Enter an HTTPS YouTube watch, Shorts, or youtu.be link for one video."
_DOWNLOAD_TIMEOUT = 600
_CONVERSION_TIMEOUT = 600


class YouTubeDownloadError(RuntimeError):
    """The video could not be downloaded or prepared for playback."""


def normalize_youtube_url(url: str) -> str:
    """Keep the video ID and discard playlists, tracking, and playback options."""
    url = url.strip()
    if any(character.isspace() or ord(character) < 32 for character in url):
        raise ValueError(_INVALID_LINK)

    try:
        parsed = urlsplit(url)
    except ValueError:
        raise ValueError(_INVALID_LINK) from None

    # Match the entire authority so credentials, ports, and lookalike domains are invalid.
    host = parsed.netloc.lower()
    if parsed.scheme != "https" or host not in _YOUTUBE_HOSTS:
        raise ValueError(_INVALID_LINK)

    video_id = ""
    if host == "youtu.be":
        video_id = parsed.path.removeprefix("/").removesuffix("/")
    elif parsed.path.startswith("/shorts/"):
        video_id = parsed.path.removeprefix("/shorts/").removesuffix("/")
    elif parsed.path == "/watch":
        ids = parse_qs(parsed.query, keep_blank_values=True).get("v", [])
        if len(ids) == 1:
            video_id = ids[0]

    if not _VIDEO_ID.fullmatch(video_id):
        raise ValueError(_INVALID_LINK)
    return f"https://www.youtube.com/watch?v={video_id}"


def get_youtube_title(url: str) -> str:
    """Read the actual YouTube title without downloading the video."""
    canonical_url = normalize_youtube_url(url)
    command = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-cache-dir",
        "--no-playlist",
        "--no-warnings",
        "--skip-download",
        "--socket-timeout",
        "10",
        "--retries",
        "1",
        "--print",
        "%(title)j",
    ]
    if shutil.which("node") is not None:
        command.extend(("--js-runtimes", "node"))
    command.extend(("--", canonical_url))

    result = _run(command, Path.cwd(), 15, "YouTube title lookup")
    if result.returncode:
        raise YouTubeDownloadError(
            "Could not read the YouTube video title. Check that the video is available."
        )

    try:
        title = json.loads(result.stdout.decode("utf-8").strip())
    except (UnicodeDecodeError, ValueError):
        raise YouTubeDownloadError("YouTube returned an invalid video title.") from None
    if not isinstance(title, str) or not title.strip():
        raise YouTubeDownloadError("YouTube returned an empty video title.")
    return title.strip()


def download_youtube_video(url: str, destination: Path) -> float:
    """Download, validate, and publish an MP4 in the caller's job directory."""
    canonical_url = normalize_youtube_url(url)
    directory = destination.parent.resolve()
    destination = directory / destination.name
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise YouTubeDownloadError("Install FFmpeg and ffprobe and add both to PATH.")

    node_available = shutil.which("node") is not None
    if not node_available and shutil.which("deno") is None:
        raise YouTubeDownloadError("Install Deno or Node.js and add it to PATH.")

    command = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-cache-dir",
        "--no-playlist",
        "--match-filters",
        "!is_live",
        "--no-progress",
        "--socket-timeout",
        "20",
        "--retries",
        "2",
        "--fragment-retries",
        "2",
        "--abort-on-unavailable-fragments",
        "--format-sort",
        "vcodec:h264,acodec:aac",
        "--merge-output-format",
        "mp4/mkv",
        "--output",
        "download.%(ext)s",
        "--no-simulate",
        # Merging can change the filename, so read the actual final path as JSON.
        "--print",
        "after_move:%(filepath)j",
    ]
    if node_available:
        command.extend(("--js-runtimes", "node"))
    command.extend(("--", canonical_url))

    result = _run(command, directory, _DOWNLOAD_TIMEOUT, "YouTube download")
    if result.returncode:
        stderr = result.stderr.lower()
        if b"no module named yt_dlp" in stderr:
            raise YouTubeDownloadError("yt-dlp is missing. Run uv sync to install it.")
        if b"no supported javascript runtime" in stderr:
            raise YouTubeDownloadError("Install a supported version of Deno or Node.js.")
        raise YouTubeDownloadError(
            "YouTube download failed. Check the video's availability and your connection."
        )

    source = _read_download_path(result.stdout, directory)
    try:
        try:
            duration = probe_mp4(source)
        except InvalidMediaError:
            source = _convert_mp4(source, directory)
            duration = probe_mp4(source)
        if source != destination:
            source.replace(destination)
    except InvalidMediaError:
        raise YouTubeDownloadError("The downloaded video could not be validated as MP4.") from None
    except MediaProbeUnavailableError:
        raise YouTubeDownloadError("ffprobe could not validate the downloaded video.") from None
    except OSError:
        raise YouTubeDownloadError(
            "Could not save the downloaded video to local storage."
        ) from None
    return duration


def _read_download_path(output: bytes, directory: Path) -> Path:
    if not output.strip():
        raise YouTubeDownloadError("No video was downloaded. Try a recorded YouTube video.")

    try:
        raw_path: object = json.loads(output)
        if isinstance(raw_path, str) and raw_path:
            path = directory / raw_path
            # Only direct files in the job directory can be published.
            if path.parent == directory and not path.is_symlink() and path.is_file():
                return path
    except (ValueError, OSError):
        pass
    raise YouTubeDownloadError("yt-dlp did not report a valid local video file.")


def _convert_mp4(source: Path, directory: Path) -> Path:
    converted = directory / "normalized.mp4"
    # Only the main video and audio are needed. Padding handles odd-sized frames.
    result = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-protocol_whitelist",
            "file",
            "-i",
            str(source),
            "-map",
            "0:V:0",
            "-map",
            "0:a:0",
            "-vf",
            "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(converted),
        ],
        directory,
        _CONVERSION_TIMEOUT,
        "FFmpeg conversion",
    )
    if result.returncode:
        raise YouTubeDownloadError("FFmpeg could not convert the YouTube video to H.264 and AAC.")
    return converted


def _run(
    command: list[str], directory: Path, timeout: int, operation: str
) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            command,
            cwd=directory,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise YouTubeDownloadError(f"{operation} timed out.") from None
    except OSError:
        raise YouTubeDownloadError(f"{operation} could not start.") from None
