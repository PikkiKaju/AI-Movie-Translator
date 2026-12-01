"""SQLite metadata for YouTube downloads and their progress."""

from typing import Literal
from uuid import UUID

from sqlalchemy import String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ai_movie_translator.database import Base

YouTubeStatus = Literal["queued", "downloading", "ready", "failed"]


class YouTubeDownload(Base):
    __tablename__ = "youtube_downloads"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    status: Mapped[YouTubeStatus] = mapped_column(String(11), default="queued")
    error: Mapped[str | None] = mapped_column(Text, default=None)
