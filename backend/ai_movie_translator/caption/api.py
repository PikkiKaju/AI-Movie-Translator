"""Caption job creation, status, and resumable server-sent events."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Literal, NotRequired, TypedDict, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ai_movie_translator.background import WorkQueue
from ai_movie_translator.caption.audio import Transcript, TranscriptCue, audio_windows
from ai_movie_translator.caption.db import CaptionBatch, CaptionJob, TranscriptWindow
from ai_movie_translator.caption.stitch import stitch_window
from ai_movie_translator.media.media import Media, load_video
from text_simplifier.simplifier import CEFRLevel

router = APIRouter(prefix="/api", tags=["captions"])

_TERMINAL_EVENTS = {"completed": "processing_complete", "failed": "processing_failed"}


class _StoredCue(TypedDict):
    id: int
    start: float
    end: float
    original_text: NotRequired[str]


class _StoredBatch(TypedDict):
    cues: list[_StoredCue]


class JobRequest(BaseModel):
    target_cefr: CEFRLevel
    language: Literal["en"] = "en"


class JobSnapshot(BaseModel):
    job_id: UUID
    media_id: UUID
    pipeline_key: str
    target_cefr: CEFRLevel
    language: str
    status: str
    ready_through: float
    above_target_count: int
    error: str | None


def _snapshot(job: CaptionJob) -> JobSnapshot:
    return JobSnapshot(
        job_id=job.id,
        media_id=job.media_id,
        pipeline_key=job.pipeline_key,
        target_cefr=CEFRLevel(job.target_cefr),
        language=job.language,
        status=job.status,
        ready_through=job.ready_through,
        above_target_count=job.above_target_count,
        error=job.error,
    )


@router.post("/media/{media_id}/jobs", status_code=status.HTTP_202_ACCEPTED)
async def start_job(request: Request, media_id: UUID, body: JobRequest) -> JobSnapshot:
    """Queue caption generation or reuse a job for the same media and level."""
    await load_video(request, media_id)
    engine = cast(AsyncEngine, request.state.database_engine)
    queue = cast(WorkQueue, request.state.work_queue)
    lock = cast(asyncio.Lock, request.state.caption_job_lock)
    pipeline_key = cast(str, request.state.caption_pipeline_key)

    async with lock, AsyncSession(engine, expire_on_commit=False) as session:
        existing = await session.scalar(
            select(CaptionJob)
            .where(
                CaptionJob.media_id == media_id,
                CaptionJob.pipeline_key == pipeline_key,
                CaptionJob.target_cefr == body.target_cefr.value,
                CaptionJob.language == body.language,
                CaptionJob.status.in_(("queued", "processing", "completed")),
            )
            .limit(1)
        )
        if existing is not None:
            return _snapshot(existing)

        job = CaptionJob(
            id=uuid4(),
            media_id=media_id,
            pipeline_key=pipeline_key,
            target_cefr=body.target_cefr.value,
            language=body.language,
        )
        session.add(job)
        await session.commit()
        queue.put_nowait(("caption", job.id))
        return _snapshot(job)


@router.get("/jobs/{job_id}")
async def get_job(request: Request, job_id: UUID) -> JobSnapshot:
    """Read the job's latest committed status and coverage."""
    engine = cast(AsyncEngine, request.state.database_engine)
    async with AsyncSession(engine) as session:
        job = await session.get(CaptionJob, job_id)
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return _snapshot(job)


async def _cached_originals(session: AsyncSession, job: CaptionJob) -> dict[int, TranscriptCue]:
    """Rebuild the finalized cue IDs for batches saved before original_text was stored."""
    media = await session.get(Media, job.media_id)
    if media is None:
        return {}

    # Older jobs stored the classifier and rewriter after the transcription key.
    transcript_key = job.pipeline_key.partition("|cefr-bert-v1:")[0].partition("|llm-v1:")[0]
    cached = await session.scalars(
        select(TranscriptWindow).where(
            TranscriptWindow.media_id == job.media_id,
            TranscriptWindow.pipeline_key == transcript_key,
        )
    )
    payloads = {row.sequence: row.payload for row in cached}
    originals: dict[int, TranscriptCue] = {}
    tail: list[TranscriptCue] = []
    for window in audio_windows(media.duration):
        payload = payloads.get(window.sequence)
        if payload is None:
            break
        try:
            transcript = Transcript.model_validate_json(payload)
        except ValidationError:
            break
        # A missing window ends reconstruction because later cue IDs depend on this prefix.
        cues, tail, _ = stitch_window(tail, transcript, window, media.duration)
        originals.update(enumerate(cues, start=len(originals) + 1))
    return originals


@router.get(
    "/jobs/{job_id}/events",
    response_class=EventSourceResponse,
    dependencies=[Depends(get_job)],
)
async def job_events(
    request: Request,
    job_id: UUID,
    last_event_id: Annotated[int | None, Header(ge=0, le=2**63 - 1)] = None,
) -> AsyncIterator[ServerSentEvent]:
    """Replay committed cue batches and send new batches until the job finishes."""
    engine = cast(AsyncEngine, request.state.database_engine)
    cursor = last_event_id if last_event_id is not None else -1
    originals: dict[int, TranscriptCue] | None = None

    while True:
        async with AsyncSession(engine) as session:
            # Read status first so a terminal event cannot overtake the final batch.
            job = await session.get(CaptionJob, job_id)
            if job is None:
                return
            terminal_event = _TERMINAL_EVENTS.get(job.status)
            batches = (
                await session.scalars(
                    select(CaptionBatch)
                    .where(CaptionBatch.job_id == job_id, CaptionBatch.sequence > cursor)
                    .order_by(CaptionBatch.sequence)
                )
            ).all()

        for batch in batches:
            cursor = batch.sequence
            raw_data = batch.payload
            payload = cast(_StoredBatch, json.loads(raw_data))
            missing = [cue for cue in payload["cues"] if "original_text" not in cue]
            if missing:
                if originals is None:
                    async with AsyncSession(engine) as session:
                        originals = await _cached_originals(session, job)
                for cue in missing:
                    original = originals.get(cue["id"])
                    if original and (original.start, original.end) == (cue["start"], cue["end"]):
                        cue["original_text"] = original.text
                raw_data = json.dumps(payload, ensure_ascii=False)
            yield ServerSentEvent(raw_data=raw_data, id=str(cursor))

        if terminal_event is not None:
            yield ServerSentEvent(
                data={"type": terminal_event, **_snapshot(job).model_dump(mode="json")}
            )
            return

        await asyncio.sleep(0.25)
