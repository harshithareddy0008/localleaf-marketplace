"""Bounded in-memory cache with expiry and shared in-flight loads."""

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable


class TTLCache[T]:
    def __init__(
        self,
        ttl_s: float,
        max_entries: int = 500,
        clock: Callable[[], float] = time.monotonic,
        should_store: Callable[[T], bool] = lambda _: True,
    ) -> None:
        self._ttl_s = ttl_s
        self._max_entries = max_entries
        self._clock = clock
        self._should_store = should_store
        self._entries: OrderedDict[Hashable, tuple[float, T]] = OrderedDict()
        self._in_flight: dict[Hashable, asyncio.Task[T]] = {}

    async def get_or_load(self, key: Hashable, load: Callable[[], Awaitable[T]]) -> T:
        """Return a cached value, loading it at most once for concurrent callers.

        Failures are never cached.
        """
        entry = self._entries.get(key)
        if entry and entry[0] > self._clock():
            self._entries.move_to_end(key)
            return entry[1]

        task = self._in_flight.get(key)
        if task is None:
            task = asyncio.create_task(self._load(key, load))
            self._in_flight[key] = task
            task.add_done_callback(lambda done: self._finish(key, done))
        # One caller going away must not cancel the load for the others.
        return await asyncio.shield(task)

    async def _load(self, key: Hashable, load: Callable[[], Awaitable[T]]) -> T:
        value = await load()
        if not self._should_store(value):
            return value
        self._entries[key] = (self._clock() + self._ttl_s, value)
        self._entries.move_to_end(key)
        while len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)
        return value

    def _finish(self, key: Hashable, task: asyncio.Task[T]) -> None:
        self._in_flight.pop(key, None)
        if not task.cancelled():
            task.exception()  # Mark as retrieved in case every caller has gone.
