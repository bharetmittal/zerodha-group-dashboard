"""Corporate announcements from NSE's own public (unofficial) JSON endpoint.

This is the free option the user chose over a paid news API, knowing the
trade-off: it's not a sanctioned public API, has no SLA, and can break if NSE
changes their site or starts blocking this request pattern. It's isolated in
this one module so it's easy to swap for a paid provider later without
touching anything else.

Approach (same pattern several unofficial open-source NSE client libraries
use): NSE's API rejects requests without cookies from a prior visit to the
site, so we first GET the homepage to collect session cookies, then reuse
that session for the announcements endpoint with browser-like headers.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import requests

LOOKBACK_DAYS = 30

_BASE = "https://www.nseindia.com"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": f"{_BASE}/companies-listing/corporate-filings-announcements",
}


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update(_HEADERS)
    session.get(_BASE, timeout=10)  # picks up the cookies the API needs
    return session


def fetch_announcements(symbols: list[str]) -> list[dict]:
    """Fetch corporate announcements from the last LOOKBACK_DAYS for the
    given NSE trading symbols. Returns [] on any failure rather than
    raising -- this feed is best-effort and shouldn't take down the
    scheduler's other jobs if NSE blocks us.

    Without an explicit from_date/to_date, this endpoint only returns the
    ~20 most recent announcements across the ENTIRE market (not per-symbol)
    -- with thousands of listed companies, the odds any specific held
    symbol shows up in that tiny slice are low, so a real date range is
    required to get meaningful coverage (verified: a 30-day range returns
    ~20k rows across ~2.3k symbols, vs ~20 rows/~10 symbols with none)."""
    if not symbols:
        return []

    to_date = datetime.now()
    from_date = to_date - timedelta(days=LOOKBACK_DAYS)
    try:
        session = _session()
        resp = session.get(
            f"{_BASE}/api/corporate-announcements",
            params={
                "index": "equities",
                "from_date": from_date.strftime("%d-%m-%Y"),
                "to_date": to_date.strftime("%d-%m-%Y"),
            },
            timeout=10,
        )
        resp.raise_for_status()
        rows = resp.json()
    except Exception:
        return []

    wanted = {s.strip().upper() for s in symbols}
    results = []
    for row in rows:
        symbol = (row.get("symbol") or "").strip().upper()
        if symbol not in wanted:
            continue
        results.append(
            {
                "tradingsymbol": symbol,
                "subject": row.get("desc"),
                "description": row.get("attchmntText"),
                "attachment_url": row.get("attchmntFile"),
                "broadcast_date": _parse_date(row.get("an_dt") or row.get("sort_date")),
            }
        )
    return results


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None
