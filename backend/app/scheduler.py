from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

from app import ai_summary, broker_client, bse_client, kite_client, nse_news
from app.aggregation import compute_grand_totals
from app.config import settings
from app.db import SessionLocal
from app.models import (
    Account,
    AnnouncementSnapshot,
    BseSectorCache,
    HistoricalCandle,
    HoldingSnapshot,
    MFHoldingSnapshot,
    MFSipSnapshot,
    NewsSummary,
    PortfolioValueHistory,
    PositionSnapshot,
)
from app.routers.accounts import today_ist, token_status
from app.sector_map import UNCATEGORIZED, get_sector
from app.security import decrypt_value, encrypt_value

logger = logging.getLogger("scheduler")

_scheduler: BackgroundScheduler | None = None


def refresh_account(db: Session, account: Account) -> bool:
    """Fetch fresh holdings/positions/margin for one account and cache them. Returns True on success."""
    if token_status(account) != "valid":
        return False

    try:
        holdings = broker_client.fetch_holdings(account)
        time.sleep(0.4)
        positions = broker_client.fetch_positions(account)
        time.sleep(0.4)
        cash = broker_client.fetch_available_cash(account)
    except Exception:
        logger.exception("Refresh failed for account %s (%s)", account.id, account.nickname)
        return False

    # Mutual funds are Kite-only and best-effort -- a failure here (e.g. MF
    # not enabled on this Kite Connect app) shouldn't fail the whole refresh.
    mf_holdings, mf_sips = [], []
    try:
        mf_holdings = broker_client.fetch_mf_holdings(account)
        time.sleep(0.4)
        mf_sips = broker_client.fetch_mf_sips(account)
    except Exception:
        logger.exception("MF refresh failed for account %s (%s)", account.id, account.nickname)

    db.query(HoldingSnapshot).filter(HoldingSnapshot.account_id == account.id).delete()
    db.query(PositionSnapshot).filter(PositionSnapshot.account_id == account.id).delete()
    db.query(MFHoldingSnapshot).filter(MFHoldingSnapshot.account_id == account.id).delete()
    db.query(MFSipSnapshot).filter(MFSipSnapshot.account_id == account.id).delete()

    for h in holdings:
        db.add(
            HoldingSnapshot(
                account_id=account.id,
                tradingsymbol=h["tradingsymbol"],
                exchange=h["exchange"],
                quantity=h["quantity"],
                average_price=h["average_price"],
                last_price=h["last_price"],
                close_price=h.get("close_price"),
                pnl=h["pnl"],
                day_change_percentage=h.get("day_change_percentage"),
            )
        )

    for p in positions:
        db.add(
            PositionSnapshot(
                account_id=account.id,
                tradingsymbol=p["tradingsymbol"],
                exchange=p["exchange"],
                product=p.get("product"),
                quantity=p["quantity"],
                average_price=p["average_price"],
                last_price=p["last_price"],
                pnl=p["pnl"],
            )
        )

    for m in mf_holdings:
        db.add(
            MFHoldingSnapshot(
                account_id=account.id,
                folio=m.get("folio"),
                fund=m["fund"],
                tradingsymbol=m.get("tradingsymbol"),
                quantity=m["quantity"],
                average_price=m["average_price"],
                last_price=m["last_price"],
                # Kite Connect's mf_holdings() always reports pnl=0 -- it isn't
                # computed server-side the way equity holdings' pnl is. Derive
                # it ourselves rather than trusting the API's value.
                pnl=(m["last_price"] - m["average_price"]) * m["quantity"],
            )
        )

    for s in mf_sips:
        db.add(
            MFSipSnapshot(
                account_id=account.id,
                sip_id=s["sip_id"],
                fund=s["fund"],
                status=s.get("status"),
                frequency=s.get("frequency"),
                instalment_amount=s.get("instalment_amount"),
                next_instalment=_parse_sip_date(s.get("next_instalment")),
                pending_instalments=s.get("pending_instalments"),
            )
        )

    account.cash_available = cash
    account.cash_updated_at = datetime.utcnow()
    db.commit()
    return True


def _parse_sip_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def refresh_all_accounts(db: Session) -> dict:
    accounts = db.query(Account).all()
    refreshed, skipped = [], []
    for account in accounts:
        if refresh_account(db, account):
            refreshed.append(account.nickname)
        else:
            skipped.append(account.nickname)

    snapshot_portfolio_value(db)
    return {"refreshed": refreshed, "skipped_no_valid_token": skipped}


def snapshot_portfolio_value(db: Session) -> None:
    """Upsert today's grand-total row, so the dashboard can show a value/P&L
    trend over time using the data we're already caching."""
    totals = compute_grand_totals(db)
    today = today_ist()
    row = db.query(PortfolioValueHistory).filter(PortfolioValueHistory.date == today).one_or_none()
    if row is None:
        row = PortfolioValueHistory(date=today)
        db.add(row)
    row.total_current_value = totals["current_value"]
    row.total_invested_value = totals["invested_value"]
    row.total_pnl = totals["pnl"]
    row.total_cash = totals["cash_available"]
    db.commit()


def _held_symbols(db: Session) -> list[tuple[Account, str, str]]:
    """One (account, exchange, tradingsymbol) per distinct held symbol, picking
    any account that holds it and has a valid token -- historical price data
    is symbol-level, not account-level, so no need to fetch it more than once."""
    seen: dict[tuple[str, str], tuple[Account, str, str]] = {}
    accounts = db.query(Account).filter(Account.token_date == today_ist()).all()
    for account in accounts:
        for h in account.holdings:
            key = (h.exchange, h.tradingsymbol)
            if key not in seen:
                seen[key] = (account, h.exchange, h.tradingsymbol)
    return list(seen.values())


def refresh_historical_candles(db: Session) -> dict:
    """Once/day: fetch ~historical_lookback_days of daily candles for every
    distinct symbol currently held anywhere in the group, and upsert them."""
    to_date = today_ist()
    from_date = to_date - timedelta(days=settings.historical_lookback_days)

    fetched, failed = 0, 0
    kite_instrument_maps: dict[int, dict[str, int]] = {}  # account_id -> {tradingsymbol: instrument_token}

    for account, exchange, tradingsymbol in _held_symbols(db):
        try:
            instrument_token = None
            if account.broker == "kite":
                if account.id not in kite_instrument_maps:
                    kite_instrument_maps[account.id] = kite_client.build_instrument_token_map(
                        account.api_key, decrypt_value(account.encrypted_access_token), exchange
                    )
                instrument_token = kite_instrument_maps[account.id].get(tradingsymbol)
                if instrument_token is None:
                    failed += 1
                    continue

            candles = broker_client.fetch_historical(
                account, tradingsymbol, from_date, to_date, instrument_token=instrument_token
            )
            time.sleep(0.4)
        except Exception:
            logger.exception("Historical fetch failed for %s:%s", exchange, tradingsymbol)
            failed += 1
            continue

        for c in candles:
            existing = (
                db.query(HistoricalCandle)
                .filter(
                    HistoricalCandle.exchange == exchange,
                    HistoricalCandle.tradingsymbol == tradingsymbol,
                    HistoricalCandle.date == c["date"],
                )
                .one_or_none()
            )
            if existing is None:
                db.add(
                    HistoricalCandle(
                        exchange=exchange,
                        tradingsymbol=tradingsymbol,
                        date=c["date"],
                        open=c["open"],
                        high=c["high"],
                        low=c["low"],
                        close=c["close"],
                        volume=c["volume"],
                    )
                )
            else:
                existing.open, existing.high, existing.low, existing.close, existing.volume = (
                    c["open"],
                    c["high"],
                    c["low"],
                    c["close"],
                    c["volume"],
                )
        db.commit()
        fetched += 1

    return {"symbols_refreshed": fetched, "symbols_failed": failed}


def _get_or_resolve_scrip_code(db: Session, symbol: str) -> str | None:
    """Reuses a cached BSE scrip_code (from refresh_bse_sectors or a prior
    call here) if there is one, otherwise resolves and caches it now."""
    row = db.get(BseSectorCache, symbol)
    if row and row.scrip_code:
        return row.scrip_code

    scrip_code = bse_client.lookup_scrip_code(symbol)
    if not scrip_code:
        return None
    if row:
        row.scrip_code = scrip_code
    else:
        db.add(BseSectorCache(tradingsymbol=symbol, scrip_code=scrip_code))
    db.commit()
    return scrip_code


def refresh_news(db: Session) -> dict:
    symbols = sorted({h.tradingsymbol for a in db.query(Account).all() for h in a.holdings})

    nse_results = nse_news.fetch_announcements(symbols)
    # Dedup key: NSE and BSE both carry the same real-world disclosures for
    # dual-listed stocks (results, AGMs, board meetings) -- without this,
    # the same event shows up twice with slightly different wording.
    seen = {(r["tradingsymbol"], (r["subject"] or "").strip().lower()) for r in nse_results}

    to_date = datetime.now()
    from_date = to_date - timedelta(days=nse_news.LOOKBACK_DAYS)
    bse_results = []
    for symbol in symbols:
        scrip_code = _get_or_resolve_scrip_code(db, symbol)
        time.sleep(0.4)
        if not scrip_code:
            continue
        for item in bse_client.fetch_company_announcements(symbol, scrip_code, from_date, to_date):
            key = (item["tradingsymbol"], (item["subject"] or "").strip().lower())
            if key in seen:
                continue
            seen.add(key)
            bse_results.append(item)
        time.sleep(0.4)

    announcements = nse_results + bse_results
    db.query(AnnouncementSnapshot).delete()
    for item in announcements:
        db.add(AnnouncementSnapshot(**item))
    db.commit()

    _refresh_default_news_summary(db, announcements)

    return {"announcements_cached": len(announcements), "from_nse": len(nse_results), "from_bse": len(bse_results)}


def _refresh_default_news_summary(db: Session, announcements: list[dict]) -> None:
    """Regenerates the cached "default view" AI summary so the News page
    loads it instantly instead of paying for a Claude call per page view.
    No-ops quietly if AI summaries aren't configured -- this must never
    break the news refresh job itself."""
    if not ai_summary.is_configured():
        return
    try:
        summary_text = ai_summary.summarize_announcements(announcements, "your holdings")
    except ai_summary.AISummaryError:
        logger.exception("Default news summary generation failed")
        return

    row = db.query(NewsSummary).filter(NewsSummary.scope == "default").one_or_none()
    if row is None:
        row = NewsSummary(scope="default")
        db.add(row)
    row.summary_text = summary_text
    row.generated_at = datetime.utcnow()
    db.commit()


def refresh_bse_sectors(db: Session) -> dict:
    """Fills BseSectorCache.sector for currently-held symbols the static NSE
    sector_map.csv doesn't cover -- one BSE lookup per not-yet-cached
    symbol, rate-limited the same way as the other per-symbol refresh loops
    in this module. Unresolved symbols (BSE search found no exact match)
    aren't cached as a negative result, so they're retried on the next run.
    (scrip_code is cached separately/more broadly by refresh_news, for all
    held symbols -- announcements need it regardless of sector coverage.)"""
    symbols = sorted({h.tradingsymbol for a in db.query(Account).all() for h in a.holdings})
    already_cached = {row.tradingsymbol for row in db.query(BseSectorCache).filter(BseSectorCache.sector.isnot(None))}
    to_lookup = [s for s in symbols if get_sector(s) == UNCATEGORIZED and s not in already_cached]

    found = 0
    for symbol in to_lookup:
        sector = bse_client.fetch_sector_for_symbol(symbol)
        if sector:
            row = db.get(BseSectorCache, symbol)
            if row:
                row.sector = sector
            else:
                db.add(BseSectorCache(tradingsymbol=symbol, sector=sector))
            found += 1
        time.sleep(0.4)
    db.commit()
    return {"symbols_looked_up": len(to_lookup), "symbols_found": found}


def _refresh_job():
    db = SessionLocal()
    try:
        logger.info("Scheduled refresh: %s", refresh_all_accounts(db))
    finally:
        db.close()


def _historical_job():
    db = SessionLocal()
    try:
        logger.info("Historical candle refresh: %s", refresh_historical_candles(db))
    finally:
        db.close()


def _news_job():
    db = SessionLocal()
    try:
        logger.info("News refresh: %s", refresh_news(db))
    finally:
        db.close()


def _bse_sector_job():
    db = SessionLocal()
    try:
        logger.info("BSE sector refresh: %s", refresh_bse_sectors(db))
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    _scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    _scheduler.add_job(
        _refresh_job,
        "interval",
        minutes=settings.refresh_interval_minutes,
        id="refresh_all_accounts",
        next_run_time=datetime.now(),
    )
    _scheduler.add_job(
        _historical_job,
        CronTrigger(hour=settings.historical_refresh_hour_ist, minute=0),
        id="refresh_historical_candles",
    )
    _scheduler.add_job(
        _news_job,
        "interval",
        minutes=settings.news_refresh_interval_minutes,
        id="refresh_news",
        next_run_time=datetime.now(),
    )
    _scheduler.add_job(
        _bse_sector_job,
        CronTrigger(hour=settings.bse_sector_refresh_hour_ist, minute=0),
        id="refresh_bse_sectors",
    )
    _scheduler.start()
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
