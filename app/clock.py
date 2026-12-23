from __future__ import annotations

import os
from datetime import date, datetime


def business_today() -> date:
    """Return the business date used by policy/risk evaluation.

    Tests and reproducible demos may pin ``APP_TODAY=YYYY-MM-DD``. Production
    deployments leave it unset and use the real calendar date.
    """

    raw = os.getenv("APP_TODAY", "").strip()
    if raw:
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    return date.today()


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
