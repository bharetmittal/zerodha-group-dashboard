from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import ai_summary, bse_client
from app.aggregation import compute_grand_totals
from app.dma import annotate_with_sma, latest_crossover
from app.db import get_db
from app.models import (
    Account,
    User,
    AnnouncementSnapshot,
    HistoricalCandle,
    HoldingSnapshot,
    MFHoldingSnapshot,
    MFSipSnapshot,
    NewsSummary,
    PortfolioValueHistory,
    PositionSnapshot,
)
from app.routers.accounts import serialize_account
from app.scheduler import refresh_all_accounts
from app.sector_map import get_sector
from app.security import require_user

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    accounts = db.query(Account).order_by(Account.id).all()

    per_account = []
    for account in accounts:
        invested = sum(h.average_price * h.quantity for h in account.holdings)
        current = sum(h.last_price * h.quantity for h in account.holdings)
        pnl = sum(h.pnl for h in account.holdings)

        per_account.append(
            {
                **serialize_account(account),
                "invested_value": invested,
                "current_value": current,
                "pnl": pnl,
            }
        )

    return {"accounts": per_account, "grand_total": compute_grand_totals(db)}


@router.get("/holdings")
def holdings(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    rows = (
        db.query(HoldingSnapshot, Account.id, Account.nickname)
        .join(Account, Account.id == HoldingSnapshot.account_id)
        .order_by(Account.nickname, HoldingSnapshot.tradingsymbol)
        .all()
    )
    return [
        {
            "account_id": account_id,
            "account_nickname": nickname,
            "tradingsymbol": h.tradingsymbol,
            "exchange": h.exchange,
            "sector": get_sector(h.tradingsymbol, db),
            "quantity": h.quantity,
            "average_price": h.average_price,
            "last_price": h.last_price,
            "pnl": h.pnl,
            "day_change_percentage": h.day_change_percentage,
            "dma_crossover": latest_crossover(db, h.exchange, h.tradingsymbol),
        }
        for h, account_id, nickname in rows
    ]


@router.get("/positions")
def positions(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    rows = (
        db.query(PositionSnapshot, Account.id, Account.nickname)
        .join(Account, Account.id == PositionSnapshot.account_id)
        .order_by(Account.nickname, PositionSnapshot.tradingsymbol)
        .all()
    )
    return [
        {
            "account_id": account_id,
            "account_nickname": nickname,
            "tradingsymbol": p.tradingsymbol,
            "exchange": p.exchange,
            "product": p.product,
            "quantity": p.quantity,
            "average_price": p.average_price,
            "last_price": p.last_price,
            "pnl": p.pnl,
        }
        for p, account_id, nickname in rows
    ]


@router.get("/sectors")
def sectors(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    all_holdings = db.query(HoldingSnapshot).all()
    buckets: dict[str, dict] = {}
    for h in all_holdings:
        sector = get_sector(h.tradingsymbol, db)
        bucket = buckets.setdefault(
            sector, {"sector": sector, "current_value": 0.0, "invested_value": 0.0, "pnl": 0.0, "symbol_count": 0}
        )
        bucket["current_value"] += h.last_price * h.quantity
        bucket["invested_value"] += h.average_price * h.quantity
        bucket["pnl"] += h.pnl
        bucket["symbol_count"] += 1

    total_current = sum(b["current_value"] for b in buckets.values()) or 1.0
    result = sorted(buckets.values(), key=lambda b: b["current_value"], reverse=True)
    for b in result:
        b["percent_of_total"] = b["current_value"] / total_current * 100
    return result


@router.get("/history")
def history(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    rows = db.query(PortfolioValueHistory).order_by(PortfolioValueHistory.date).all()
    return [
        {
            "date": r.date,
            "total_current_value": r.total_current_value,
            "total_invested_value": r.total_invested_value,
            "total_pnl": r.total_pnl,
            "total_cash": r.total_cash,
        }
        for r in rows
    ]


@router.get("/chart/{exchange}/{tradingsymbol}")
def chart(exchange: str, tradingsymbol: str, db: Session = Depends(get_db), _user: User = Depends(require_user)):
    candles = (
        db.query(HistoricalCandle)
        .filter(HistoricalCandle.exchange == exchange, HistoricalCandle.tradingsymbol == tradingsymbol)
        .order_by(HistoricalCandle.date)
        .all()
    )
    return annotate_with_sma(candles)


@router.get("/ratios/{tradingsymbol}")
def ratios(tradingsymbol: str, _user: User = Depends(require_user)):
    """Live valuation ratios (P/E, P/B, ROE, EPS, margins) from BSE --
    best-effort: BSE is an unofficial data source, so this returns
    available=False rather than erroring if the symbol can't be resolved or
    BSE is unreachable."""
    result = bse_client.fetch_ratios_for_symbol(tradingsymbol)
    if result is None:
        return {"available": False}
    return {"available": True, **result}


@router.get("/mf-holdings")
def mf_holdings(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    rows = (
        db.query(MFHoldingSnapshot, Account.id, Account.nickname)
        .join(Account, Account.id == MFHoldingSnapshot.account_id)
        .order_by(Account.nickname, MFHoldingSnapshot.fund)
        .all()
    )
    holdings = [
        {
            "account_id": account_id,
            "account_nickname": nickname,
            "folio": m.folio,
            "fund": m.fund,
            "tradingsymbol": m.tradingsymbol,
            "quantity": m.quantity,
            "average_price": m.average_price,
            "last_price": m.last_price,
            "pnl": m.pnl,
            "invested_value": m.average_price * m.quantity,
            "current_value": m.last_price * m.quantity,
        }
        for m, account_id, nickname in rows
    ]
    grand_total = {
        "invested_value": sum(h["invested_value"] for h in holdings),
        "current_value": sum(h["current_value"] for h in holdings),
        "pnl": sum(h["pnl"] for h in holdings),
    }
    return {"holdings": holdings, "grand_total": grand_total}


@router.get("/mf-sips")
def mf_sips(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    rows = (
        db.query(MFSipSnapshot, Account.id, Account.nickname)
        .join(Account, Account.id == MFSipSnapshot.account_id)
        .order_by(MFSipSnapshot.next_instalment)
        .all()
    )
    return [
        {
            "account_id": account_id,
            "account_nickname": nickname,
            "sip_id": s.sip_id,
            "fund": s.fund,
            "status": s.status,
            "frequency": s.frequency,
            "instalment_amount": s.instalment_amount,
            "next_instalment": s.next_instalment,
            "pending_instalments": s.pending_instalments,
        }
        for s, account_id, nickname in rows
    ]


def _query_announcements(
    db: Session, from_date: Optional[date], to_date: Optional[date], symbol: Optional[str], limit: int
):
    query = db.query(AnnouncementSnapshot)
    if from_date:
        query = query.filter(AnnouncementSnapshot.broadcast_date >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        query = query.filter(
            AnnouncementSnapshot.broadcast_date < datetime.combine(to_date + timedelta(days=1), datetime.min.time())
        )
    if symbol:
        query = query.filter(AnnouncementSnapshot.tradingsymbol == symbol.strip().upper())
    return query.order_by(AnnouncementSnapshot.broadcast_date.desc().nullslast()).limit(limit).all()


def _serialize_announcements(rows) -> list[dict]:
    return [
        {
            "tradingsymbol": r.tradingsymbol,
            "subject": r.subject,
            "description": r.description,
            "attachment_url": r.attachment_url,
            "broadcast_date": r.broadcast_date,
        }
        for r in rows
    ]


@router.get("/news")
def news(
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    symbol: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_user),
):
    """Without a date filter, returns the 100 most recent cached
    announcements. Filtering by date searches the local cache only -- this
    app only stores announcements it happened to fetch while they were
    "recent" on NSE's/BSE's feeds, not their full historical archives, so an
    old from_date may legitimately return nothing if nothing was cached that
    day. `symbol` narrows to one stock (used by the per-stock chart panel)."""
    limit = 500 if (from_date or to_date or symbol) else 100
    rows = _query_announcements(db, from_date, to_date, symbol, limit)
    return _serialize_announcements(rows)


@router.get("/news/summary")
def news_summary(
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_user),
):
    """The default (no date filter) view is pre-generated by the scheduler
    after each news refresh and served from cache here -- instant, and
    doesn't cost an API call per page view. A custom date range is
    summarized live on demand instead (not cached, since ranges vary)."""
    if not ai_summary.is_configured():
        return {"available": False, "summary": None}

    if not from_date and not to_date:
        cached = db.query(NewsSummary).filter(NewsSummary.scope == "default").one_or_none()
        if cached:
            return {"available": True, "summary": cached.summary_text, "generated_at": cached.generated_at}

    rows = _query_announcements(db, from_date, to_date, None, 500)
    try:
        summary_text = ai_summary.summarize_announcements(_serialize_announcements(rows), "your holdings")
    except ai_summary.AISummaryError as exc:
        return {"available": False, "summary": None, "error": str(exc)}
    return {"available": True, "summary": summary_text, "generated_at": datetime.utcnow()}


@router.get("/news/summary/{tradingsymbol}")
def news_summary_for_symbol(tradingsymbol: str, db: Session = Depends(get_db), _user: User = Depends(require_user)):
    if not ai_summary.is_configured():
        return {"available": False, "summary": None}

    rows = _query_announcements(db, None, None, tradingsymbol, 50)
    try:
        summary_text = ai_summary.summarize_announcements(_serialize_announcements(rows), tradingsymbol.upper())
    except ai_summary.AISummaryError as exc:
        return {"available": False, "summary": None, "error": str(exc)}
    return {"available": True, "summary": summary_text, "generated_at": datetime.utcnow()}


@router.post("/refresh")
def refresh_now(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    result = refresh_all_accounts(db)
    return result
