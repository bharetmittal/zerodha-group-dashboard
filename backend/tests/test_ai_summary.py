from datetime import datetime
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import ai_summary, bse_client, nse_news, scheduler
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import NewsSummary

_SAMPLE_ITEMS = [
    {
        "tradingsymbol": "RELIANCE",
        "subject": "Q1 results",
        "description": "Net profit up 12% YoY.",
        "attachment_url": None,
        "broadcast_date": datetime(2026, 6, 1, 10, 0),
    }
]


def _login(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
    assert res.status_code == 200


class _FakeAnthropicClient:
    def __init__(self, text="- RELIANCE: Q1 net profit up 12% YoY."):
        self._text = text
        self.last_call = None
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.last_call = kwargs
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self._text)])


def test_is_configured_reflects_api_key(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    assert ai_summary.is_configured() is False
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    assert ai_summary.is_configured() is True


def test_summarize_announcements_raises_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    try:
        ai_summary.summarize_announcements(_SAMPLE_ITEMS, "your holdings")
        assert False, "should have raised"
    except ai_summary.AISummaryError:
        pass


def test_summarize_announcements_returns_message_text(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    fake_client = _FakeAnthropicClient()
    monkeypatch.setattr(ai_summary, "_client", lambda: fake_client)

    result = ai_summary.summarize_announcements(_SAMPLE_ITEMS, "your holdings")

    assert result == "- RELIANCE: Q1 net profit up 12% YoY."
    assert "RELIANCE" in fake_client.last_call["messages"][0]["content"]


def test_summarize_announcements_empty_list_skips_the_api_call(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    fake_client = _FakeAnthropicClient()
    monkeypatch.setattr(ai_summary, "_client", lambda: fake_client)

    result = ai_summary.summarize_announcements([], "RELIANCE")

    assert "No announcements" in result
    assert fake_client.last_call is None


def test_summarize_announcements_wraps_api_errors(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")

    class _BoomClient:
        def __init__(self):
            self.messages = SimpleNamespace(create=self._create)

        def _create(self, **kwargs):
            raise RuntimeError("rate limited")

    monkeypatch.setattr(ai_summary, "_client", lambda: _BoomClient())

    try:
        ai_summary.summarize_announcements(_SAMPLE_ITEMS, "your holdings")
        assert False, "should have raised"
    except ai_summary.AISummaryError as exc:
        assert "rate limited" in str(exc)


def test_news_summary_endpoint_returns_unavailable_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    with TestClient(app) as client:
        _login(client)
        res = client.get("/api/dashboard/news/summary")
        assert res.status_code == 200
        assert res.json() == {"available": False, "summary": None}


def test_news_summary_endpoint_serves_cached_default_without_calling_the_api(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    # The background news-refresh job is also live during TestClient's
    # lifespan (see test_news_endpoint.py) and would independently call
    # refresh_news() -> _refresh_default_news_summary() on its own schedule.
    # That's a separate, legitimate call path from the one under test here
    # (the GET endpoint reading its cache) -- neutering it for this test is
    # what isolates "did the endpoint itself avoid calling the API".
    monkeypatch.setattr(scheduler, "refresh_news", lambda db: None)
    called = []

    def _must_not_be_called(*args, **kwargs):
        called.append(1)
        return "should not be used"

    monkeypatch.setattr(ai_summary, "summarize_announcements", _must_not_be_called)

    db = SessionLocal()
    db.query(NewsSummary).filter(NewsSummary.scope == "default").delete()
    db.add(NewsSummary(scope="default", summary_text="cached summary text"))
    db.commit()
    db.close()

    try:
        with TestClient(app) as client:
            _login(client)
            res = client.get("/api/dashboard/news/summary")
            assert res.status_code == 200
            body = res.json()
            assert body["available"] is True
            assert body["summary"] == "cached summary text"
            assert called == []  # served from cache, never hit the API
    finally:
        db = SessionLocal()
        db.query(NewsSummary).filter(NewsSummary.scope == "default").delete()
        db.commit()
        db.close()


def test_news_summary_endpoint_with_custom_date_range_generates_live(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: _SAMPLE_ITEMS)
    monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: None)
    db = SessionLocal()
    scheduler.refresh_news(db)
    db.close()

    fake_client = _FakeAnthropicClient(text="live-generated summary")
    monkeypatch.setattr(ai_summary, "_client", lambda: fake_client)

    with TestClient(app) as client:
        _login(client)
        res = client.get(
            "/api/dashboard/news/summary", params={"from_date": "2026-01-01", "to_date": "2026-12-31"}
        )
        assert res.status_code == 200
        body = res.json()
        assert body["available"] is True
        assert body["summary"] == "live-generated summary"


def test_news_summary_for_symbol_endpoint(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: _SAMPLE_ITEMS)
    monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: None)
    db = SessionLocal()
    scheduler.refresh_news(db)
    db.close()

    fake_client = _FakeAnthropicClient(text="RELIANCE-specific summary")
    monkeypatch.setattr(ai_summary, "_client", lambda: fake_client)

    with TestClient(app) as client:
        _login(client)
        res = client.get("/api/dashboard/news/summary/RELIANCE")
        assert res.status_code == 200
        body = res.json()
        assert body["available"] is True
        assert body["summary"] == "RELIANCE-specific summary"
        assert "RELIANCE" in fake_client.last_call["messages"][0]["content"]


def test_scheduler_refresh_news_caches_default_summary_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: _SAMPLE_ITEMS)
    monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: None)

    fake_client = _FakeAnthropicClient(text="scheduler-generated summary")
    monkeypatch.setattr(ai_summary, "_client", lambda: fake_client)

    db = SessionLocal()
    try:
        db.query(NewsSummary).filter(NewsSummary.scope == "default").delete()
        db.commit()

        scheduler.refresh_news(db)

        row = db.query(NewsSummary).filter(NewsSummary.scope == "default").one_or_none()
        assert row is not None
        assert row.summary_text == "scheduler-generated summary"
    finally:
        db.query(NewsSummary).filter(NewsSummary.scope == "default").delete()
        db.commit()
        db.close()


def test_scheduler_refresh_news_skips_summary_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: _SAMPLE_ITEMS)
    monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: None)

    db = SessionLocal()
    try:
        db.query(NewsSummary).filter(NewsSummary.scope == "default").delete()
        db.commit()

        scheduler.refresh_news(db)  # must not raise even though AI isn't configured

        row = db.query(NewsSummary).filter(NewsSummary.scope == "default").one_or_none()
        assert row is None
    finally:
        db.close()
