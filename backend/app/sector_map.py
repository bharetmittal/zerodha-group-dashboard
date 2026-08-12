"""Static symbol -> sector lookup, sourced from NSE's published Nifty 500
constituent list (Industry column). Covers the ~500 largest NSE stocks; a
symbol outside that list (small-cap, recently listed, BSE-only, etc.) falls
back to app.bse_sector_cache.BseSectorCache (see scheduler.refresh_bse_sectors,
which populates it via app.bse_client's per-symbol BSE lookup), and only to
"Uncategorized" if neither source has it.

Refresh the static CSV occasionally (sectors rarely change) by re-downloading
https://niftyindices.com/IndexConstituent/ind_nifty500list.csv and reducing it
to symbol,sector columns -- see README.
"""
import csv
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

UNCATEGORIZED = "Uncategorized"

_CSV_PATH = Path(__file__).parent / "data" / "sector_map.csv"


def _load() -> dict[str, str]:
    mapping: dict[str, str] = {}
    with open(_CSV_PATH, newline="") as f:
        for row in csv.DictReader(f):
            mapping[row["symbol"].strip().upper()] = row["sector"].strip()
    return mapping


_SECTOR_MAP = _load()


def _commodity_label(symbol: str) -> Optional[str]:
    """Gold/silver ETFs and Sovereign Gold Bonds genuinely have no GICS-style
    sector/industry -- they track a commodity price, not a company's
    business, so BSE/NSE search never resolves them (verified). Rather than
    lump these under "Uncategorized" next to real classification gaps, label
    them for what they are. Checked only as a last resort (after the static
    map and BSE cache both miss) so a real company whose name happens to
    contain "GOLD"/"SILVER" is never misclassified by this."""
    if symbol.startswith("SGB"):
        return "Sovereign Gold Bond"
    if "GOLD" in symbol:
        return "Gold ETF"
    if "SILVER" in symbol:
        return "Silver ETF"
    return None


def get_sector(tradingsymbol: str, db: Optional[Session] = None) -> str:
    symbol = tradingsymbol.strip().upper()
    if symbol in _SECTOR_MAP:
        return _SECTOR_MAP[symbol]
    if db is not None:
        from app.models import BseSectorCache  # local import -- avoids a circular import with app.db/app.models

        cached = db.get(BseSectorCache, symbol)
        if cached and cached.sector:
            return cached.sector
    commodity = _commodity_label(symbol)
    if commodity:
        return commodity
    return UNCATEGORIZED
