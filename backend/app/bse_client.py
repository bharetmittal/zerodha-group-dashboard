"""Per-symbol sector/industry lookup against BSE's own public (unofficial)
API -- used as a fallback for stocks not covered by the static NSE Nifty 500
sector_map.csv (small-caps, recently-listed stocks, BSE-only listings, etc).

Same trade-off as app/nse_news.py: no SLA, undocumented, can break if BSE
changes their site. Deliberately scoped to one-symbol-at-a-time lookups
(not a bulk download) -- BSE's bulk securities list endpoint
(ListofScripData) does NOT populate industry/sector at all (verified: every
entry comes back with INDUSTRY=null), so real classification only exists on
the per-scrip ComHeadernew endpoint. Callers should look up and cache each
held symbol once (see scheduler.refresh_bse_sectors), not call this per
request.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

import requests

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
}

_SEARCH_URL = "https://api.bseindia.com/BseIndiaAPI/api/PeerSmartSearch/w"
_HEADER_URL = "https://api.bseindia.com/BseIndiaAPI/api/ComHeadernew/w"
_ANNOUNCEMENTS_URL = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
_ATTACHMENT_BASE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"

# Each search result list item looks like:
#   <li ...><a>...<span><strong>SYM</strong>PART&nbsp;&nbsp;&nbsp;ISIN&nbsp;&nbsp;&nbsp;SCRIPCODE</span></a></li>
# -- symbol/ISIN/scripcode are the 3 &nbsp;&nbsp;&nbsp;-separated fields inside <span>.
_LI_RE = re.compile(r"<li[^>]*>.*?</li>")
_SPAN_RE = re.compile(r"<span>(.*?)</span>")
_TAG_RE = re.compile(r"</?strong>")


def _parse_search_results(html: str) -> list[tuple[str, str, str]]:
    results = []
    for li in _LI_RE.findall(html):
        span = _SPAN_RE.search(li)
        if not span:
            continue
        inner = _TAG_RE.sub("", span.group(1))
        parts = [p.strip() for p in inner.split("&nbsp;&nbsp;&nbsp;") if p.strip()]
        if len(parts) == 3:
            results.append((parts[0], parts[1], parts[2]))  # (symbol, isin, scrip_code)
    return results


def _search_scrip_code(query: str, exact_symbol: str) -> Optional[str]:
    try:
        resp = requests.get(_SEARCH_URL, params={"Type": "SS", "text": query}, headers=_HEADERS, timeout=10)
        resp.raise_for_status()
        html = resp.json()  # response body is a JSON string containing an HTML <li> fragment
    except Exception:
        return None

    for symbol, _isin, scrip_code in _parse_search_results(html or ""):
        if symbol.strip().upper() == exact_symbol:
            return scrip_code
    return None


def lookup_scrip_code(tradingsymbol: str) -> Optional[str]:
    """Resolves a trading symbol to BSE's numeric scrip code via the search
    typeahead endpoint. Returns None if no exact symbol match is found (the
    search does fuzzy substring matching and can return several results).

    NSE appends trading-series suffixes to some symbols (e.g. "SUBEXLTD-BE"
    for the trade-to-trade "Book Entry" series) that BSE's own listing
    doesn't carry -- verified: searching "SUBEXLTD-BE" finds nothing, but
    "SUBEXLTD" resolves immediately. If the direct search fails and the
    symbol has a trailing "-XXX" suffix, retry once with it stripped."""
    wanted = tradingsymbol.strip().upper()
    scrip_code = _search_scrip_code(wanted, wanted)
    if scrip_code:
        return scrip_code

    if "-" in wanted:
        base = wanted.rsplit("-", 1)[0]
        return _search_scrip_code(base, base)
    return None
    return None


def _fetch_header(scrip_code: str) -> Optional[dict]:
    try:
        resp = requests.get(
            _HEADER_URL,
            params={"quotetype": "EQ", "scripcode": scrip_code, "seriesid": ""},
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def fetch_sector(scrip_code: str) -> Optional[str]:
    """Sector/industry classification for a BSE scrip code -- uses the
    `IndustryNew` field on ComHeadernew rather than the coarser `Sector`
    field, since it empirically matches the existing NSE-sourced
    sector_map.csv's granularity closely (e.g. Reliance: NSE's static CSV
    has "Oil Gas & Consumable Fuels"; BSE's IndustryNew gives "Oil, Gas &
    Consumable Fuels" -- near-exact. BSE's own `Sector` field would instead
    give the much coarser "Energy", inconsistent with the rest of the map)."""
    data = _fetch_header(scrip_code)
    if not data:
        return None
    industry = data.get("IndustryNew")
    if not industry:
        return None
    # BSE's IndustryNew punctuates with commas ("Oil, Gas & Consumable
    # Fuels"); NSE's static sector_map.csv never does ("Oil Gas &
    # Consumable Fuels") -- strip commas so the same real-world sector
    # doesn't fragment into two near-duplicate buckets depending on which
    # source happened to classify a given stock.
    return industry.replace(",", "").strip()


def _to_float(value) -> Optional[float]:
    try:
        return float(value) if value not in (None, "", "null") else None
    except (TypeError, ValueError):
        return None


def fetch_ratios(scrip_code: str) -> Optional[dict]:
    """Standalone + consolidated valuation ratios for a BSE scrip code.
    Unlike fetch_sector, these are live/day-to-day figures (P/E moves with
    price) -- not meant to be cached long-term like BseSectorCache, fetch
    fresh on each request."""
    data = _fetch_header(scrip_code)
    if not data:
        return None
    return {
        "eps": _to_float(data.get("EPS")),
        "pe": _to_float(data.get("PE")),
        "pb": _to_float(data.get("PB")),
        "roe": _to_float(data.get("ROE")),
        "opm": _to_float(data.get("OPM")),
        "npm": _to_float(data.get("NPM")),
        "consolidated_eps": _to_float(data.get("ConEPS")),
        "consolidated_pe": _to_float(data.get("ConPE")),
        "consolidated_pb": _to_float(data.get("ConPB")),
        "consolidated_roe": _to_float(data.get("ConROE")),
        "consolidated_opm": _to_float(data.get("ConOPM")),
        "consolidated_npm": _to_float(data.get("ConNPM")),
    }


def fetch_sector_for_symbol(tradingsymbol: str) -> Optional[str]:
    scrip_code = lookup_scrip_code(tradingsymbol)
    if not scrip_code:
        return None
    return fetch_sector(scrip_code)


def fetch_ratios_for_symbol(tradingsymbol: str) -> Optional[dict]:
    scrip_code = lookup_scrip_code(tradingsymbol)
    if not scrip_code:
        return None
    return fetch_ratios(scrip_code)


def _parse_announcement_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def fetch_company_announcements(tradingsymbol: str, scrip_code: str, from_date: datetime, to_date: datetime) -> list[dict]:
    """Per-company corporate announcements (Regulation 30 disclosures, board
    meeting outcomes, newspaper clippings, etc). Unlike NSE's feed, this
    endpoint is per-scrip-code only -- it has no market-wide/all-companies
    mode (verified: strscrip="" returns an empty {}), so this is meant to be
    called once per held symbol, not as a bulk fetch. Returns the same dict
    shape as app.nse_news.fetch_announcements for a shared cache table.
    `tradingsymbol` is stamped onto every result as-is (the response itself
    only carries BSE's full company name, e.g. "Reliance Industries Ltd",
    not the ticker -- the caller already knows the ticker it queried for)."""
    try:
        resp = requests.get(
            _ANNOUNCEMENTS_URL,
            params={
                "pageno": 1,
                "strCat": "-1",
                "subcategory": "-1",
                "strPrevDate": from_date.strftime("%Y%m%d"),
                "strToDate": to_date.strftime("%Y%m%d"),
                "strSearch": "P",
                "strscrip": scrip_code,
                "strType": "C",
            },
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    rows = data.get("Table") or []
    results = []
    for row in rows:
        attachment = row.get("ATTACHMENTNAME")
        results.append(
            {
                "tradingsymbol": tradingsymbol,
                "subject": row.get("NEWSSUB"),
                "description": row.get("MORE") or row.get("HEADLINE"),
                "attachment_url": f"{_ATTACHMENT_BASE}{attachment}" if attachment else None,
                "broadcast_date": _parse_announcement_date(row.get("NEWS_DT") or row.get("DT_TM")),
            }
        )
    return results


def fetch_company_announcements_for_symbol(tradingsymbol: str, from_date: datetime, to_date: datetime) -> list[dict]:
    scrip_code = lookup_scrip_code(tradingsymbol)
    if not scrip_code:
        return []
    return fetch_company_announcements(tradingsymbol, scrip_code, from_date, to_date)
