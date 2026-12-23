"""Remember which deals were seen recently, so the same one is not reported twice."""

from datetime import datetime, timedelta


class RecentKeys:
    """A set whose entries expire after `ttl`.

    Time is passed in by the caller (the timestamp of each message), so the
    behaviour is the same for a live feed and for a replayed file, and tests do
    not need to sleep.
    """

    def __init__(self, ttl: timedelta) -> None:
        self.ttl = ttl
        self._last_seen: dict[str, datetime] = {}

    def seen_recently(self, key: str, now: datetime) -> bool:
        """Return True if `key` was seen within `ttl` before `now`, and record this sighting."""
        self._forget_older_than(now - self.ttl)
        duplicate = key in self._last_seen
        self._last_seen[key] = now
        return duplicate

    def _forget_older_than(self, limit: datetime) -> None:
        expired = [key for key, seen in self._last_seen.items() if seen <= limit]
        for key in expired:
            del self._last_seen[key]
