"""SQLite records for caption jobs, their cue batches, and reusable transcripts."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ai_movie_translator.database import Base


class CaptionJob(Base):
    """Stores video, level, status, coverage, error, and pipeline key"""
    __tablename__ = "caption_jobs"
    __table_args__ = (
        Index(
            "ix_caption_jobs_pipeline_media_language_level",
            "pipeline_key",
            "media_id",
            "language",
            "target_cefr",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"))
    pipeline_key: Mapped[str] = mapped_column(default="mock")
    target_cefr: Mapped[str] = mapped_column(String(2))
    language: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    ready_through: Mapped[float] = mapped_column(default=0.0)
    above_target_count: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text, default=None)


class CaptionBatch(Base):
    """Stores finished subtitle JSON keyed by job ID and batch sequence"""
    __tablename__ = "caption_batches"

    job_id: Mapped[UUID] = mapped_column(ForeignKey("caption_jobs.id"), primary_key=True)
    sequence: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[str] = mapped_column(Text)


class TranscriptWindow(Base):
    """Tores raw transcription JSON keyed by video, pipeline, and window sequence"""
    __tablename__ = "transcript_windows"

    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"), primary_key=True)
    pipeline_key: Mapped[str] = mapped_column(primary_key=True, default="mock")
    sequence: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
