import pytest


@pytest.fixture(autouse=True)
def _pin_business_date(monkeypatch):
    """Keep date-sensitive legacy fixtures deterministic (2026-07-10 business date)."""

    monkeypatch.setenv("APP_TODAY", "2026-07-10")
