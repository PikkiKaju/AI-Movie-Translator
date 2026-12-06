"""Process caption jobs and commit subtitle batches in playback order."""

import json
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from ai_movie_translator.caption.audio import (
    AudioExtractionError,
    AudioWindow,
    Transcript,
    TranscriptCue,
    audio_windows,
    extract_mp3,
)
from ai_movie_translator.caption.cefr_adapter import ClassificationError
from ai_movie_translator.caption.db import CaptionBatch, CaptionJob, TranscriptWindow
from ai_movie_translator.caption.stitch import stitch_window
from ai_movie_translator.caption.whisperx_adapter import TranscriptionError
from ai_movie_translator.media.media import Media, video_path_for
from text_simplifier.llm_client import LLMRequestError, LLMResponseError
from text_simplifier.simplifier import (
    CEFRLevel,
    Classifier,
    SimplifiedCue,
    SourceCue,
    SubtitleSimplifier,
)

_logger = logging.getLogger(__name__)
_INTERRUPTED = "Caption processing was interrupted. Start a new job to retry."


@dataclass(frozen=True)
class CaptionPipeline:
    """Adapters used to transcribe each slice, classify dialogue, and simplify captions."""

    key: str
    transcribe: Callable[[Path, str, AudioWindow], Awaitable[Transcript]]
    classify: Classifier
    simplifier: SubtitleSimplifier
    transcript_key: str | None = None


async def interrupt_caption_jobs(engine: AsyncEngine) -> None:
    """Mark jobs left by a previous or stopping worker as retryable failures."""
    async with engine.begin() as connection:
        await connection.execute(
            update(CaptionJob)
            .where(CaptionJob.status.in_(("queued", "processing")))
            .values(status="failed", error=_INTERRUPTED)
        )


async def process_caption_job(
    sessions: async_sessionmaker[AsyncSession],
    media_dir: Path,
    pipeline: CaptionPipeline,
    job_id: UUID,
) -> None:
    """Run a caption job and record its failure for clients and retries."""
    try:
        await _process_job(sessions, media_dir, job_id, pipeline)
    except Exception as exc:
        _logger.exception("Caption job %s failed", job_id)
        if isinstance(
            exc,
            (
                AudioExtractionError,
                TranscriptionError,
                ClassificationError,
                LLMRequestError,
                LLMResponseError,
            ),
        ):
            reason = str(exc)
        else:
            reason = "Caption processing failed."
        try:
            async with sessions.begin() as session:
                job = await session.get(CaptionJob, job_id)
                if job is not None:
                    job.status = "failed"
                    job.error = reason
        except SQLAlchemyError:
            _logger.exception("Could not record failure for caption job %s", job_id)


async def _process_job(
    sessions: async_sessionmaker[AsyncSession],
    media_dir: Path,
    job_id: UUID,
    pipeline: CaptionPipeline,
) -> None:
    async with sessions.begin() as session:
        job = await session.get(CaptionJob, job_id)
        if job is None or job.status != "queued":
            return
        media = await session.get(Media, job.media_id)
        if media is None:
            raise AudioExtractionError("The source video is missing.")
        job.status = "processing"

    target = CEFRLevel(job.target_cefr)
    video_path = video_path_for(media_dir, media.id)
    tail: list[TranscriptCue] = []
    preceding_context: list[str] = []
    next_cue_id = 1

    with TemporaryDirectory(prefix="ai-movie-captions-") as temporary_dir:
        audio_path = Path(temporary_dir) / "slice.mp3"
        for window in audio_windows(media.duration):
            transcript = await _transcript_for_window(
                sessions, pipeline, media.id, video_path, job.language, window, audio_path
            )
            cues, tail, ready_through = stitch_window(tail, transcript, window, media.duration)
            simplified = await _simplify_cues(
                pipeline, cues, next_cue_id, target, preceding_context
            )
            next_cue_id += len(cues)
            preceding_context = (preceding_context + [cue.text for cue in cues])[-2:]
            await _save_batch(
                sessions,
                job_id,
                window.sequence,
                ready_through,
                simplified,
                original_cues=cues,
                complete=window.end == media.duration,
            )


async def _transcript_for_window(
    sessions: async_sessionmaker[AsyncSession],
    pipeline: CaptionPipeline,
    media_id: UUID,
    video: Path,
    language: str,
    window: AudioWindow,
    audio: Path,
) -> Transcript:
    # Classifier changes need new captions, but can reuse the same timed transcript.
    transcript_key = pipeline.transcript_key or pipeline.key
    async with sessions() as session:
        cached = await session.get(TranscriptWindow, (media_id, transcript_key, window.sequence))
    if cached is not None:
        return Transcript.model_validate_json(cached.payload)

    await run_in_threadpool(extract_mp3, video, window, audio)
    transcript = await pipeline.transcribe(audio, language, window)
    async with sessions.begin() as session:
        session.add(
            TranscriptWindow(
                media_id=media_id,
                pipeline_key=transcript_key,
                sequence=window.sequence,
                payload=transcript.model_dump_json(),
            )
        )
    return transcript


async def _simplify_cues(
    pipeline: CaptionPipeline,
    cues: Sequence[TranscriptCue],
    first_id: int,
    target: CEFRLevel,
    preceding_context: Sequence[str],
) -> list[SimplifiedCue]:
    if not cues:
        return []
    levels = await pipeline.classify([cue.text for cue in cues])
    if len(cues) != len(levels):
        raise ValueError("The classifier must return one CEFR level per source cue.")
    source = [
        SourceCue(id=cue_id, start=cue.start, end=cue.end, text=cue.text, source_level=level)
        for cue_id, (cue, level) in enumerate(zip(cues, levels, strict=True), start=first_id)
    ]
    return await pipeline.simplifier.simplify(source, target, preceding_context=preceding_context)


async def _save_batch(
    sessions: async_sessionmaker[AsyncSession],
    job_id: UUID,
    sequence: int,
    ready_through: float,
    cues: Sequence[SimplifiedCue],
    *,
    original_cues: Sequence[TranscriptCue],
    complete: bool,
) -> None:
    payload = json.dumps(
        {
            "type": "subtitle_chunk",
            "job_id": str(job_id),
            "sequence": sequence,
            "ready_through": ready_through,
            "cues": [
                {**cue.model_dump(mode="json"), "original_text": original.text}
                for cue, original in zip(cues, original_cues, strict=True)
            ],
        },
        ensure_ascii=False,
    )
    # Keep the visible progress and its replayable event in the same transaction.
    async with sessions.begin() as session:
        job = await session.get(CaptionJob, job_id)
        if job is None:
            raise RuntimeError("The caption job no longer exists.")
        job.ready_through = ready_through
        job.above_target_count += sum(cue.above_target for cue in cues)
        if complete:
            job.status = "completed"
        session.add(CaptionBatch(job_id=job_id, sequence=sequence, payload=payload))
