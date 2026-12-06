"""FastAPI application and database readiness check."""

import asyncio
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from functools import partial
from pathlib import Path
from typing import Literal, cast

from fastapi import FastAPI, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from ai_movie_translator.background import WorkQueue, run_worker
from ai_movie_translator.caption.api import router as caption_router
from ai_movie_translator.caption.mocks import MockRewriteClient, mock_classify, mock_transcribe
from ai_movie_translator.caption.whisperx_adapter import WhisperXTranscriber
from ai_movie_translator.caption.worker import (
    CaptionPipeline,
    interrupt_caption_jobs,
    process_caption_job,
)
from ai_movie_translator.database import DEFAULT_DATABASE_PATH, Base, create_database_engine
from ai_movie_translator.media.media import router as media_router
from ai_movie_translator.youtube.download import download_youtube_video
from ai_movie_translator.youtube.worker import (
    Downloader,
    interrupt_youtube_downloads,
    process_youtube_download,
)
from text_simplifier.simplifier import SubtitleSimplifier


def _configured_caption_pipeline() -> CaptionPipeline:
    mode = os.getenv("CAPTION_TRANSCRIBER", "mock")
    simplifier = SubtitleSimplifier(MockRewriteClient(), mock_classify)
    if mode == "mock":
        return CaptionPipeline("mock", mock_transcribe, mock_classify, simplifier)
    if mode == "whisperx":
        model = os.getenv("WHISPERX_MODEL", "base.en").strip()
        if not model:
            raise ValueError("WHISPERX_MODEL must contain a model name or path.")
        return CaptionPipeline(
            key=f"whisperx-v1:{model}",
            transcribe=WhisperXTranscriber(model),
            classify=mock_classify,
            simplifier=simplifier,
        )
    raise ValueError("CAPTION_TRANSCRIBER must be 'mock' or 'whisperx'.")


def create_app(
    database_path: Path | None = None,
    *,
    media_dir: Path | None = None,
    caption_pipeline: CaptionPipeline | None = None,
    youtube_downloader: Downloader = download_youtube_video,
) -> FastAPI:
    """Create an app with its own SQLite database and media directory."""
    path = database_path if database_path is not None else DEFAULT_DATABASE_PATH
    media_path = (media_dir if media_dir is not None else path.parent / "videos").resolve()
    pipeline = caption_pipeline or _configured_caption_pipeline()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[dict[str, object], None]:
        engine = create_database_engine(path)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            media_path.mkdir(parents=True, exist_ok=True)
            await interrupt_caption_jobs(engine)
            await interrupt_youtube_downloads(engine)
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            queue = WorkQueue()
            worker = asyncio.create_task(
                run_worker(
                    queue,
                    {
                        "caption": partial(process_caption_job, sessions, media_path, pipeline),
                        "youtube": partial(
                            process_youtube_download, sessions, media_path, youtube_downloader
                        ),
                    },
                )
            )
            try:
                yield {
                    "database_engine": engine,
                    "media_directory": media_path,
                    "work_queue": queue,
                    "caption_job_lock": asyncio.Lock(),
                    "caption_pipeline_key": pipeline.key,
                }
            finally:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker
                await interrupt_caption_jobs(engine)
                await interrupt_youtube_downloads(engine)
        finally:
            await engine.dispose()

    app = FastAPI(title="AI Movie Translator", lifespan=lifespan)
    app.include_router(media_router)
    app.include_router(caption_router)

    @app.get("/api/health")
    async def health(request: Request) -> dict[str, Literal["ok"]]:
        """Report readiness only after executing a query against SQLite."""
        engine = cast(AsyncEngine, request.state.database_engine)
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable",
            ) from exc

        return {"status": "ok"}

    return app
