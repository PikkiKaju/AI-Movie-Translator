"""Routes and SQLite records for locally stored video."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, BinaryIO, Literal, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import Uuid
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from ai_movie_translator.background import WorkQueue
from ai_movie_translator.database import Base
from ai_movie_translator.media.media_probe import (
    InvalidMediaError,
    MediaProbeUnavailableError,
    probe_mp4,
)
from ai_movie_translator.youtube.db import YouTubeDownload
from ai_movie_translator.youtube.download import (
    YouTubeDownloadError,
    get_youtube_title,
    normalize_youtube_url,
)

router = APIRouter(prefix="/api/media", tags=["media"])


class Media(Base):
    """Metadata for a video stored under its generated ID."""

    __tablename__ = "media"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    duration: Mapped[float]


class MediaInfo(BaseModel):
    media_id: UUID
    status: Literal["ready"] = "ready"
    duration: float
    playback_url: str


class YouTubeRequest(BaseModel):
    url: str


class DownloadInfo(BaseModel):
    media_id: UUID
    status: Literal["queued", "downloading", "failed"]
    title: str | None = None
    error: str | None = None


def _copy_upload(source: BinaryIO, destination: Path) -> None:
    with destination.open("wb") as output:
        shutil.copyfileobj(source, output)


def _describe(request: Request, media: Media) -> MediaInfo:
    return MediaInfo(
        media_id=media.id,
        duration=media.duration,
        playback_url=request.url_for("media_video", media_id=media.id).path,
    )


def video_path_for(directory: Path, media_id: UUID) -> Path:
    return directory / f"{media_id}.mp4"


async def load_video(request: Request, media_id: UUID) -> tuple[Media, Path]:
    """Resolve metadata and storage for a playable video."""
    engine = cast(AsyncEngine, request.state.database_engine)
    directory = cast(Path, request.state.media_directory)

    async with AsyncSession(engine) as session:
        media = await session.get(Media, media_id)

    video_path = video_path_for(directory, media_id)
    if media is None or not await run_in_threadpool(video_path.is_file):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")

    return media, video_path


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_media(request: Request, file: Annotated[UploadFile, File()]) -> MediaInfo:
    """Store a validated MP4 and return the metadata needed to play it."""
    engine = cast(AsyncEngine, request.state.database_engine)
    directory = cast(Path, request.state.media_directory)
    media_id = uuid4()
    video_path = video_path_for(directory, media_id)

    try:
        # Stage the upload on the same filesystem so publishing the validated file is atomic.
        with TemporaryDirectory(dir=directory) as temporary_dir:
            staged_video = Path(temporary_dir) / "upload.mp4"
            await run_in_threadpool(_copy_upload, file.file, staged_video)
            duration = await run_in_threadpool(probe_mp4, staged_video)
            staged_video.replace(video_path)
    except InvalidMediaError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
        ) from exc
    except MediaProbeUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc

    media = Media(id=media_id, duration=duration)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(media)
            await session.commit()
    except SQLAlchemyError as exc:
        video_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Video metadata could not be saved.",
        ) from exc

    return _describe(request, media)


@router.post("/from-url", status_code=status.HTTP_202_ACCEPTED)
async def queue_download(request: Request, body: YouTubeRequest) -> DownloadInfo:
    """Queue an individual YouTube video and return its future media ID."""
    try:
        url = normalize_youtube_url(body.url)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    try:
        title = await run_in_threadpool(get_youtube_title, url)
    except YouTubeDownloadError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    engine = cast(AsyncEngine, request.state.database_engine)
    queue = cast(WorkQueue, request.state.work_queue)
    media_id = uuid4()
    async with AsyncSession(engine) as session:
        session.add(YouTubeDownload(id=media_id, url=url, status="queued"))
        await session.commit()
    queue.put_nowait(("youtube", media_id))
    return DownloadInfo(media_id=media_id, status="queued", title=title)


@router.get("/{media_id}")
async def get_media(request: Request, media_id: UUID) -> MediaInfo | DownloadInfo:
    """Report download progress or return metadata for a playable video."""
    engine = cast(AsyncEngine, request.state.database_engine)
    async with AsyncSession(engine) as session:
        download = await session.get(YouTubeDownload, media_id)
        if download is not None and download.status != "ready":
            return DownloadInfo(media_id=media_id, status=download.status, error=download.error)

    media, _ = await load_video(request, media_id)
    return _describe(request, media)


@router.get("/{media_id}/video", name="media_video", response_class=FileResponse)
@router.head("/{media_id}/video", include_in_schema=False, response_class=FileResponse)
async def get_video(request: Request, media_id: UUID) -> FileResponse:
    _, video_path = await load_video(request, media_id)
    return FileResponse(video_path, media_type="video/mp4")
