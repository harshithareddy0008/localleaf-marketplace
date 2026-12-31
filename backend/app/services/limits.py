"""In-memory request limits. They reset on restart and apply to one process only."""

import time
from collections import OrderedDict, deque
from hashlib import blake2b
from ipaddress import IPv6Address, ip_address
from math import ceil
from secrets import token_bytes

from app.errors import AppError

DAY_S = 86_400
VISITOR_WINDOW_S = 60
MAX_TRACKED_VISITORS = 10_000


class SlidingWindow:
    """Counts events during the most recent period."""

    def __init__(self, limit: int, period_s: float) -> None:
        self._limit = limit
        self._period_s = period_s
        self._events: deque[float] = deque()

    def try_add(self) -> float:
        """Record an event and return 0, or return the seconds until one is allowed."""
        now = time.monotonic()
        self._forget_old(now)
        if len(self._events) < self._limit:
            self._events.append(now)
            return 0
        return self._events[0] + self._period_s - now

    def is_idle(self) -> bool:
        self._forget_old(time.monotonic())
        return not self._events

    def _forget_old(self, now: float) -> None:
        while self._events and now - self._events[0] >= self._period_s:
            self._events.popleft()


class DailyBudget:
    """Caps the requests sent to a provider during one UTC day."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._day = 0
        self._used = 0

    def check(self) -> None:
        now = time.time()
        if (today := int(now // DAY_S)) != self._day:
            self._day, self._used = today, 0
        if self._used >= self._limit:
            raise AppError(
                429,
                "daily_limit_reached",
                "LocalLeaf has used its business searches for today. Try again tomorrow.",
                max(1, ceil((today + 1) * DAY_S - now)),
            )

    def spend(self) -> None:
        self.check()
        self._used += 1


class VisitorLimiter:
    """Limits how often one visitor can search.

    Addresses are kept only as keyed hashes. The key is random and never leaves this
    process, and an entry is dropped soon after the visitor's last search.
    """

    def __init__(self, limit: int, max_visitors: int = MAX_TRACKED_VISITORS) -> None:
        self._limit = limit
        self._max_visitors = max_visitors
        self._key = token_bytes(32)
        # Ordered by each visitor's latest accepted search, oldest first.
        self._visitors: OrderedDict[bytes, SlidingWindow] = OrderedDict()

    def check(self, address: str) -> None:
        visitor = blake2b(address.encode(), key=self._key, digest_size=16).digest()
        window = self._visitors.get(visitor) or SlidingWindow(self._limit, VISITOR_WINDOW_S)
        if wait := window.try_add():
            raise AppError(
                429,
                "visitor_rate_limited",
                "You have made several searches in a short time. Wait a moment, then try again.",
                ceil(wait),
            )
        self._visitors[visitor] = window
        self._visitors.move_to_end(visitor)
        self._drop_old_entries()

    def _drop_old_entries(self) -> None:
        while len(self._visitors) > self._max_visitors or (
            next(iter(self._visitors.values())).is_idle()
        ):
            self._visitors.popitem(last=False)


def visitor_address(peer: str | None, forwarded_for: str, trusted_hops: int) -> str:
    """Identify the visitor by an address that they cannot choose themselves.

    Each trusted proxy appends the address it received the request from, so only that many
    entries at the end of X-Forwarded-For are reliable. Anything before them is client input.
    """
    address = peer or "unknown"
    entries = [entry.strip() for entry in forwarded_for.split(",")]
    if 0 < trusted_hops <= len(entries):
        try:
            address = str(ip_address(entries[-trusted_hops]))
        except ValueError:
            pass
    try:
        parsed = ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, IPv6Address):
        if parsed.ipv4_mapped:
            return str(parsed.ipv4_mapped)
        # One IPv6 customer usually controls a whole /64 network.
        return parsed.packed[:8].hex()
    return address
