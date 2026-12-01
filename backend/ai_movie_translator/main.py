"""FastAPI application and database readiness check."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, cast

from fastapi import FastAPI, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_movie_translator.database import DEFAULT_DATABASE_PATH, create_database_engine


def create_app(database_path: Path | None = None) -> FastAPI:
    """Create an app with its own database engine and lifecycle."""
    path = database_path if database_path is not None else DEFAULT_DATABASE_PATH

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[dict[str, AsyncEngine], None]:
        engine = create_database_engine(path)
        try:
            yield {"database_engine": engine}
        finally:
            await engine.dispose()

    app = FastAPI(title="AI Movie Translator", lifespan=lifespan)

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
