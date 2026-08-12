from app import bse_client, scheduler
from app.db import SessionLocal
from app.models import Account, BseSectorCache, HoldingSnapshot


def _seed_holding(tradingsymbol: str):
    db = SessionLocal()
    account = Account(nickname="BSE Sector Test", broker="kite", api_key="k")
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
    db.commit()
    db.close()


def test_refresh_bse_sectors_caches_a_resolved_symbol(monkeypatch):
    account_id = _seed_holding("BSEONLYSTOCKXYZ")
    try:
        monkeypatch.setattr(bse_client, "fetch_sector_for_symbol", lambda symbol: "Healthcare")
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)  # skip the real rate-limit delay

        db = SessionLocal()
        result = scheduler.refresh_bse_sectors(db)
        db.close()

        assert result == {"symbols_looked_up": 1, "symbols_found": 1}

        db = SessionLocal()
        cached = db.get(BseSectorCache, "BSEONLYSTOCKXYZ")
        assert cached.sector == "Healthcare"
        db.close()
    finally:
        _cleanup(account_id, "BSEONLYSTOCKXYZ")


def test_refresh_bse_sectors_skips_symbols_already_cached(monkeypatch):
    account_id = _seed_holding("BSEONLYSTOCKXYZ")
    try:
        db = SessionLocal()
        db.merge(BseSectorCache(tradingsymbol="BSEONLYSTOCKXYZ", sector="Existing"))
        db.commit()
        db.close()

        calls = []
        monkeypatch.setattr(bse_client, "fetch_sector_for_symbol", lambda symbol: calls.append(symbol) or "New")
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)

        db = SessionLocal()
        result = scheduler.refresh_bse_sectors(db)
        db.close()

        assert calls == []  # never looked it up again
        assert result == {"symbols_looked_up": 0, "symbols_found": 0}
    finally:
        _cleanup(account_id, "BSEONLYSTOCKXYZ")


def test_refresh_bse_sectors_skips_symbols_already_in_static_map(monkeypatch):
    account_id = _seed_holding("RELIANCE")  # already in the static NSE sector_map.csv
    try:
        calls = []
        monkeypatch.setattr(bse_client, "fetch_sector_for_symbol", lambda symbol: calls.append(symbol) or "New")
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)

        db = SessionLocal()
        result = scheduler.refresh_bse_sectors(db)
        db.close()

        assert calls == []
        assert result == {"symbols_looked_up": 0, "symbols_found": 0}
    finally:
        _cleanup(account_id, "RELIANCE")


def test_refresh_bse_sectors_does_not_cache_unresolved_symbols(monkeypatch):
    account_id = _seed_holding("BSEONLYSTOCKXYZ")
    try:
        monkeypatch.setattr(bse_client, "fetch_sector_for_symbol", lambda symbol: None)
        monkeypatch.setattr(scheduler.time, "sleep", lambda *_: None)

        db = SessionLocal()
        result = scheduler.refresh_bse_sectors(db)
        db.close()

        assert result == {"symbols_looked_up": 1, "symbols_found": 0}

        db = SessionLocal()
        assert db.get(BseSectorCache, "BSEONLYSTOCKXYZ") is None
        db.close()
    finally:
        _cleanup(account_id, "BSEONLYSTOCKXYZ")
