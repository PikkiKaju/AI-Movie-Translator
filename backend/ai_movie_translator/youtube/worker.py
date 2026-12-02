"""Download a queued YouTube video and publish it as playable media."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypeVar
from uuid import UUID

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from ai_movie_translator.media.media import Media, video_path_for
from ai_movie_translator.youtube.db import YouTubeDownload
from ai_movie_translator.youtube.download import YouTubeDownloadError

Downloader = Callable[[str, Path], float]

_logger = logging.getLogger(__name__)
_INTERRUPTED = "The YouTube download was interrupted. Submit the link again to retry."
_Result = TypeVar("_Result")


async def interrupt_youtube_downloads(engine: AsyncEngine) -> None:
    """Mark jobs left by a previous or stopping worker as retryable failures."""
    async with engine.begin() as connection:
        await connection.execute(
            update(YouTubeDownload)
            .where(YouTubeDownload.status.in_(("queued", "downloading")))
            .values(status="failed", error=_INTERRUPTED)
        )


async def _finish_in_progress(operation: Awaitable[_Result]) -> _Result:
    """Wait for a thread or publication transaction before cleaning up its files."""
    task = asyncio.ensure_future(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        with suppress(Exception):
            await task
        raise


async def _publish(
    sessions: async_sessionmaker[AsyncSession],
    media_id: UUID,
    staged_video: Path,
    video_path: Path,
    duration: float,
) -> None:
    async with sessions() as session:
        download = await session.get(YouTubeDownload, media_id)
        if download is None or download.status != "downloading":
            return

        staged_video.replace(video_path)
        try:
            session.add(Media(id=media_id, duration=duration))
            download.status = "ready"
            await session.commit()
        except Exception:
            video_path.unlink(missing_ok=True)
            raise


async def process_youtube_download(
    sessions: async_sessionmaker[AsyncSession],
    media_dir: Path,
    downloader: Downloader,
    media_id: UUID,
) -> None:
    """Download and validate one video without blocking the application event loop."""
    try:
        async with sessions.begin() as session:
            download = await session.get(YouTubeDownload, media_id)
            if download is None or download.status != "queued":
                return
            url = download.url
            download.status = "downloading"

        with TemporaryDirectory(dir=media_dir, prefix="youtube-") as temporary_dir:
            staged_video = Path(temporary_dir) / "download.mp4"
            duration = await _finish_in_progress(run_in_threadpool(downloader, url, staged_video))
            video_path = video_path_for(media_dir, media_id)
            await _finish_in_progress(
                _publish(sessions, media_id, staged_video, video_path, duration)
            )
        return
    except YouTubeDownloadError as exc:
        reason = str(exc)
    except Exception:
        _logger.exception("YouTube download %s failed", media_id)
        reason = "The downloaded video could not be saved."

    try:
        async with sessions.begin() as session:
            download = await session.get(YouTubeDownload, media_id)
            if download is not None and download.status in ("queued", "downloading"):
                download.status = "failed"
                download.error = reason
    except SQLAlchemyError:
        _logger.exception("Could not record failure for YouTube download %s", media_id)
