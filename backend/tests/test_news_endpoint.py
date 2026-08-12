from datetime import datetime

from fastapi.testclient import TestClient

from app import bse_client, nse_news, scheduler
from app.db import SessionLocal
from app.main import app


def _login(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
    assert res.status_code == 200


def _refresh_news_with(monkeypatch, announcements: list[dict]):
    """The background scheduler also calls refresh_news() -- with
    next_run_time=now, meaning it can fire (and wipe+rebuild
    announcement_snapshots) at any point while a TestClient's lifespan is
    active, racing directly seeded rows. Monkeypatching the fetcher and
    driving refresh_news() ourselves sidesteps that: whenever the background
    job fires, it lands on the same fixed data, so the end state is
    deterministic regardless of timing.

    Also monkeypatches the BSE side of refresh_news() to a no-op -- without
    this, any Account/HoldingSnapshot rows left over from other tests would
    make refresh_news() hit the real BSE API during this test."""
    monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: announcements)
    monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: None)
    db = SessionLocal()
    scheduler.refresh_news(db)
    db.close()


def test_news_date_range_filters_to_the_requested_window(monkeypatch):
    _refresh_news_with(
        monkeypatch,
        [
            {
                "tradingsymbol": "OLDSTOCK",
                "subject": "old",
                "description": "d",
                "attachment_url": None,
                "broadcast_date": datetime(2026, 1, 5, 10, 0),
            },
            {
                "tradingsymbol": "MIDSTOCK",
                "subject": "mid",
                "description": "d",
                "attachment_url": None,
                "broadcast_date": datetime(2026, 3, 15, 10, 0),
            },
            {
                "tradingsymbol": "NEWSTOCK",
                "subject": "new",
                "description": "d",
                "attachment_url": None,
                "broadcast_date": datetime(2026, 6, 1, 10, 0),
            },
        ],
    )
    with TestClient(app) as client:
        _login(client)
        res = client.get("/api/dashboard/news", params={"from_date": "2026-03-01", "to_date": "2026-03-31"})
        assert res.status_code == 200
        symbols = {r["tradingsymbol"] for r in res.json()}
        assert symbols == {"MIDSTOCK"}


def test_news_to_date_is_inclusive_of_the_whole_day(monkeypatch):
    _refresh_news_with(
        monkeypatch,
        [
            {
                "tradingsymbol": "LATESTOCK",
                "subject": "late",
                "description": "d",
                "attachment_url": None,
                "broadcast_date": datetime(2026, 3, 31, 23, 45),
            },
        ],
    )
    with TestClient(app) as client:
        _login(client)
        res = client.get("/api/dashboard/news", params={"from_date": "2026-03-31", "to_date": "2026-03-31"})
        assert res.status_code == 200
        symbols = {r["tradingsymbol"] for r in res.json()}
        assert "LATESTOCK" in symbols
