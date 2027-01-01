"""One slow refresh that runs behind the answers (1 Jan 2027, the owner: the pages take too long to load).

A page that asks with `?ready=1` gets what the server already has at once, with its time and `refreshing: true`, while the new figures are
read; it asks again until `refreshing` is false. Without `ready=1` an address answers as it always did, so nothing else ever gets an old price.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

logger = logging.getLogger("behind")


class Behind:
    """At most one run at a time. A failed run is logged and the old figures keep their old time."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.done_at: datetime | None = None
        self._task: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, job: Callable[[], Awaitable[Any]]) -> None:
        if not self.running:
            self._task = asyncio.create_task(self._run(job))

    async def _run(self, job: Callable[[], Awaitable[Any]]) -> None:
        try:
            await job()
            self.done_at = datetime.now(timezone.utc)
        except Exception as exc:  # noqa: BLE001 - nobody awaits it
            logger.warning("%s: refresh failed: %s", self.name, type(exc).__name__)
