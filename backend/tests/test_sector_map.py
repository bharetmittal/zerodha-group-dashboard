from app.db import SessionLocal
from app.models import BseSectorCache
from app.sector_map import get_sector, UNCATEGORIZED


def test_known_symbol_maps_to_its_sector():
    assert get_sector("RELIANCE") == "Oil Gas & Consumable Fuels"


def test_lookup_is_case_insensitive():
    assert get_sector("reliance") == get_sector("RELIANCE")


def test_unknown_symbol_falls_back_to_uncategorized():
    assert get_sector("NOT_A_REAL_SYMBOL_XYZ") == UNCATEGORIZED


def test_gold_etf_labeled_as_commodity_not_uncategorized():
    assert get_sector("GOLDBEES") == "Gold ETF"
    assert get_sector("TATAGOLD") == "Gold ETF"


def test_silver_etf_labeled_as_commodity_not_uncategorized():
    assert get_sector("SILVERBEES") == "Silver ETF"
    assert get_sector("SILVER1") == "Silver ETF"


def test_sovereign_gold_bond_labeled_distinctly():
    assert get_sector("SGBAUG28V-GB") == "Sovereign Gold Bond"
    assert get_sector("SGBJUL28IV") == "Sovereign Gold Bond"


def test_commodity_heuristic_is_only_a_last_resort_after_static_map():
    """A real company in the static NSE map should never be reclassified by
    the commodity heuristic, even if its name happens to contain a matching
    substring."""
    assert get_sector("RELIANCE") == "Oil Gas & Consumable Fuels"


def test_commodity_heuristic_does_not_override_bse_cache():
    db = SessionLocal()
    db.merge(BseSectorCache(tradingsymbol="GOLDIAMTEST", sector="Consumer Durables"))
    db.commit()
    try:
        assert get_sector("GOLDIAMTEST", db) == "Consumer Durables"
    finally:
        db.query(BseSectorCache).filter(BseSectorCache.tradingsymbol == "GOLDIAMTEST").delete()
        db.commit()
        db.close()


def test_unknown_symbol_without_db_stays_uncategorized_even_if_cached():
    """Without a db session passed, only the static CSV is consulted --
    matches the scheduler/refresh-loop code paths that call get_sector()
    with no db to check whether a symbol still needs a BSE lookup."""
    db = SessionLocal()
    db.merge(BseSectorCache(tradingsymbol="BSEONLYSTOCKXYZ", sector="Healthcare"))
    db.commit()
    try:
        assert get_sector("BSEONLYSTOCKXYZ") == UNCATEGORIZED
    finally:
        db.query(BseSectorCache).filter(BseSectorCache.tradingsymbol == "BSEONLYSTOCKXYZ").delete()
        db.commit()
        db.close()


def test_symbol_not_in_static_map_falls_back_to_bse_cache_when_db_passed():
    db = SessionLocal()
    db.merge(BseSectorCache(tradingsymbol="BSEONLYSTOCKXYZ", sector="Healthcare"))
    db.commit()
    try:
        assert get_sector("BSEONLYSTOCKXYZ", db) == "Healthcare"
        assert get_sector("bseonlystockxyz", db) == "Healthcare"  # case-insensitive
    finally:
        db.query(BseSectorCache).filter(BseSectorCache.tradingsymbol == "BSEONLYSTOCKXYZ").delete()
        db.commit()
        db.close()


def test_static_map_takes_priority_over_bse_cache():
    """If a symbol is somehow in both, the static NSE map wins -- it's the
    authoritative source; the BSE cache only fills genuine gaps."""
    db = SessionLocal()
    db.merge(BseSectorCache(tradingsymbol="RELIANCE", sector="Some Other Label"))
    db.commit()
    try:
        assert get_sector("RELIANCE", db) == "Oil Gas & Consumable Fuels"
    finally:
        db.query(BseSectorCache).filter(BseSectorCache.tradingsymbol == "RELIANCE").delete()
        db.commit()
        db.close()
