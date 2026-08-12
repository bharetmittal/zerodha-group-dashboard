from datetime import datetime

from app import bse_client, nse_news, scheduler
from app.db import SessionLocal
from app.models import Account, AnnouncementSnapshot, BseSectorCache, HoldingSnapshot


def _seed_holding(tradingsymbol: str):
    db = SessionLocal()
    account = Account(nickname="News BSE Test", broker="kite", api_key="k")
    db.add(account)
    db.commit()
    db.refresh(account)
    db.add(
        HoldingSnapshot(
            account_id=account.id,
            tradingsymbol=tradingsymbol,
            exchange="BSE",
            quantity=10,
            average_price=100.0,
            last_price=110.0,
            pnl=100.0,
        )
    )
    db.commit()
    account_id = account.id
    db.close()
    return account_id


def _cleanup(account_id: int, tradingsymbol: str):
    db = SessionLocal()
    db.query(HoldingSnapshot).filter(HoldingSnapshot.account_id == account_id).delete()
    db.query(Account).filter(Account.id == account_id).delete()
    db.query(BseSectorCache).filter(BseSectorCache.tradingsymbol == tradingsymbol).delete()
    db.query(AnnouncementSnapshot).delete()
    db.commit()
    db.close()


def test_refresh_news_merges_bse_announcements_with_nse(monkeypatch):
    account_id = _seed_holding("MYSTOCK")
    try:
        monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: [])
        monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: "999999")
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)
        monkeypatch.setattr(
            bse_client,
            "fetch_company_announcements",
            lambda symbol, scrip_code, from_date, to_date: [
                {
                    "tradingsymbol": "MYSTOCK",
                    "subject": "Board Meeting Outcome",
                    "description": "details",
                    "attachment_url": None,
                    "broadcast_date": datetime.now(),
                }
            ],
        )

        db = SessionLocal()
        result = scheduler.refresh_news(db)
        db.close()

        assert result == {"announcements_cached": 1, "from_nse": 0, "from_bse": 1}

        db = SessionLocal()
        row = db.query(AnnouncementSnapshot).one()
        assert row.tradingsymbol == "MYSTOCK"
        assert row.subject == "Board Meeting Outcome"
        db.close()
    finally:
        _cleanup(account_id, "MYSTOCK")


def test_refresh_news_dedupes_same_subject_between_nse_and_bse(monkeypatch):
    account_id = _seed_holding("MYSTOCK")
    try:
        monkeypatch.setattr(
            nse_news,
            "fetch_announcements",
            lambda symbols: [
                {
                    "tradingsymbol": "MYSTOCK",
                    "subject": "Board Meeting Outcome",
                    "description": "from nse",
                    "attachment_url": None,
                    "broadcast_date": datetime.now(),
                }
            ],
        )
        monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: "999999")
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)
        monkeypatch.setattr(
            bse_client,
            "fetch_company_announcements",
            lambda symbol, scrip_code, from_date, to_date: [
                {
                    "tradingsymbol": "MYSTOCK",
                    "subject": "board meeting outcome",  # same subject, different case
                    "description": "from bse -- should be dropped as a duplicate",
                    "attachment_url": None,
                    "broadcast_date": datetime.now(),
                },
                {
                    "tradingsymbol": "MYSTOCK",
                    "subject": "Newspaper Clipping",  # genuinely different -- should be kept
                    "description": "from bse",
                    "attachment_url": None,
                    "broadcast_date": datetime.now(),
                },
            ],
        )

        db = SessionLocal()
        result = scheduler.refresh_news(db)
        db.close()

        assert result == {"announcements_cached": 2, "from_nse": 1, "from_bse": 1}

        db = SessionLocal()
        subjects = {r.subject for r in db.query(AnnouncementSnapshot).all()}
        assert subjects == {"Board Meeting Outcome", "Newspaper Clipping"}
        db.close()
    finally:
        _cleanup(account_id, "MYSTOCK")


def test_refresh_news_reuses_cached_scrip_code(monkeypatch):
    account_id = _seed_holding("MYSTOCK")
    try:
        db = SessionLocal()
        db.add(BseSectorCache(tradingsymbol="MYSTOCK", scrip_code="123456"))
        db.commit()
        db.close()

        lookup_calls = []
        monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: [])
        monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: lookup_calls.append(symbol) or "999999")
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)
        monkeypatch.setattr(bse_client, "fetch_company_announcements", lambda *a, **kw: [])

        db = SessionLocal()
        scheduler.refresh_news(db)
        db.close()

        assert lookup_calls == []  # never re-resolved -- reused the cached scrip_code
    finally:
        _cleanup(account_id, "MYSTOCK")


def test_refresh_news_skips_bse_when_scrip_code_unresolvable(monkeypatch):
    account_id = _seed_holding("MYSTOCK")
    try:
        monkeypatch.setattr(nse_news, "fetch_announcements", lambda symbols: [])
        monkeypatch.setattr(bse_client, "lookup_scrip_code", lambda symbol: None)
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)
        called = []
        monkeypatch.setattr(
            bse_client, "fetch_company_announcements", lambda *a, **kw: called.append(True) or []
        )

        db = SessionLocal()
        result = scheduler.refresh_news(db)
        db.close()

        assert called == []
        assert result == {"announcements_cached": 0, "from_nse": 0, "from_bse": 0}
    finally:
        _cleanup(account_id, "MYSTOCK")
