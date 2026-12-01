"""Run queued work sequentially in the local backend."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Literal
from uuid import UUID

WorkKind = Literal["caption", "youtube"]
WorkQueue = asyncio.Queue[tuple[WorkKind, UUID]]


async def run_worker(
    queue: WorkQueue, handlers: Mapping[WorkKind, Callable[[UUID], Awaitable[None]]]
) -> None:
    """Dispatch video downloads and caption jobs through one worker."""
    while True:
        kind, job_id = await queue.get()
        try:
            await handlers[kind](job_id)
        finally:
            queue.task_done()
