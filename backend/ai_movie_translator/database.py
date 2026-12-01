"""SQLite engine setup for the application."""

from pathlib import Path

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase

DEFAULT_DATABASE_PATH = Path("data") / "app.sqlite3"


class Base(DeclarativeBase):
    """Base for the application tables."""


def create_database_engine(database_path: Path) -> AsyncEngine:
    """Prepare the database directory and create a lazily connected engine."""
    database_path = database_path.resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    url = URL.create("sqlite+aiosqlite", database=str(database_path))
    return create_async_engine(url)
