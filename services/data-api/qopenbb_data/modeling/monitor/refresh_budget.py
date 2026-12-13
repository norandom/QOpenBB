"""Limit fresh acquisitions across a subject's tabs and logins on this Gateway."""

import os
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import monotonic

_MAX_KEYS = 4096


class RefreshCooldown(Exception):
    def __init__(self, seconds: float):
        self.retry_at = datetime.now(UTC) + timedelta(seconds=seconds)


class RefreshBudget:
    def __init__(self):
        self._deadlines: dict[bytes, float] = {}

    def reserve(self, subject: str, instrument: str) -> None:
        floor = os.environ.get("QOPENBB_MONITOR_REFRESH_FLOOR_MS", "")
        if not re.fullmatch(r"[1-9][0-9]{0,9}", floor) or int(floor) > 2_147_483_647:
            return

        now = monotonic()
        # The digest identifies a subject/instrument pair without retaining login or source data.
        key = sha256(f"{len(subject)}:{subject}{instrument}".encode()).digest()
        until = self._deadlines.get(key, now)
        if until > now:
            raise RefreshCooldown(until - now)
        if len(self._deadlines) >= _MAX_KEYS:
            self._deadlines = {k: t for k, t in self._deadlines.items() if t > now}
            if len(self._deadlines) >= _MAX_KEYS:
                # Evicting a live deadline would let churn bypass the provider budget.
                raise RefreshCooldown(min(self._deadlines.values()) - now)
        self._deadlines[key] = now + int(floor) / 1000
