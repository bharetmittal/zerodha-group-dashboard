import json
from datetime import datetime

from app import bse_client

# Shape verified against the real (unofficial) BSE endpoints during development.
_SEARCH_HTML = json.dumps(
    "<li class='quotemenu quotemenuselect' ng-click=\"liclick('500325','RELIANCE INDUSTRIES LTD')\">"
    "<a><strong>RELIANCE</strong> INDUSTRIES LTD<br />"
    "<span><strong>RELIANCE</strong>&nbsp;&nbsp;&nbsp;INE002A01018&nbsp;&nbsp;&nbsp;500325</span></a></li>"
    "<li class='quotemenu' ng-click=\"liclick('500390','RELIANCE INFRASTRUCTURE LTD')\">"
    "<a><strong>RELIANCE</strong> INFRASTRUCTURE LTD<br />"
    "<span>RELINFRA&nbsp;&nbsp;&nbsp;INE036A01016&nbsp;&nbsp;&nbsp;500390</span></a></li>"
)

_HEADER_JSON = {
    "SecurityId": "RELIANCE",
    "SecurityCode": "500325",
    "ISIN": "INE002A01018",
    "Sector": "Energy",
    "IndustryNew": "Oil, Gas & Consumable Fuels",
}


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_lookup_scrip_code_picks_the_exact_symbol_match(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_SEARCH_HTML))

    assert bse_client.lookup_scrip_code("RELIANCE") == "500325"


def test_lookup_scrip_code_returns_none_when_no_exact_match(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_SEARCH_HTML))

    # "RELINFRA" is a substring hit inside the fixture but not an exact-symbol match target here
    assert bse_client.lookup_scrip_code("NOTLISTED") is None


def test_lookup_scrip_code_retries_with_nse_series_suffix_stripped(monkeypatch):
    """NSE appends trading-series suffixes BSE doesn't carry (e.g. "-BE" for
    trade-to-trade stocks) -- verified live: "SUBEXLTD-BE" finds nothing on
    BSE, but "SUBEXLTD" resolves immediately."""
    queries = []

    def fake_get(url, params=None, headers=None, timeout=None):
        queries.append(params["text"])
        if params["text"] == "RELIANCE-BE":
            return _FakeResponse(json.dumps(""))  # no match for the suffixed form
        return _FakeResponse(_SEARCH_HTML)  # matches "RELIANCE" once stripped

    monkeypatch.setattr(bse_client.requests, "get", fake_get)

    assert bse_client.lookup_scrip_code("RELIANCE-BE") == "500325"
    assert queries == ["RELIANCE-BE", "RELIANCE"]


def test_lookup_scrip_code_does_not_retry_symbols_without_a_hyphen(monkeypatch):
    queries = []
    monkeypatch.setattr(
        bse_client.requests,
        "get",
        lambda url, params=None, headers=None, timeout=None: (queries.append(params["text"]), _FakeResponse(json.dumps("")))[1],
    )

    assert bse_client.lookup_scrip_code("NOTLISTED") is None
    assert queries == ["NOTLISTED"]


def test_fetch_sector_uses_industry_new_field_and_strips_commas(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_HEADER_JSON))

    # BSE punctuates with commas ("Oil, Gas & Consumable Fuels"); NSE's
    # static sector_map.csv never does -- stripped so the two sources'
    # labels for the same real sector don't fragment into separate buckets.
    assert bse_client.fetch_sector("500325") == "Oil Gas & Consumable Fuels"


def test_fetch_sector_for_symbol_combines_both_calls(monkeypatch):
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        if url == bse_client._SEARCH_URL:
            return _FakeResponse(_SEARCH_HTML)
        return _FakeResponse(_HEADER_JSON)

    monkeypatch.setattr(bse_client.requests, "get", fake_get)

    assert bse_client.fetch_sector_for_symbol("RELIANCE") == "Oil Gas & Consumable Fuels"
    assert calls == [bse_client._SEARCH_URL, bse_client._HEADER_URL]


def test_fetch_sector_for_symbol_returns_none_when_scrip_code_not_found(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_SEARCH_HTML))

    assert bse_client.fetch_sector_for_symbol("NOTLISTED") is None


def test_lookup_scrip_code_returns_none_on_network_failure(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("network down")

    monkeypatch.setattr(bse_client.requests, "get", boom)

    assert bse_client.lookup_scrip_code("RELIANCE") is None


def test_fetch_sector_returns_none_on_network_failure(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("network down")

    monkeypatch.setattr(bse_client.requests, "get", boom)

    assert bse_client.fetch_sector("500325") is None


def test_fetch_ratios_parses_standalone_and_consolidated_fields(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_HEADER_JSON))

    ratios = bse_client.fetch_ratios("500325")

    assert ratios["pe"] is None  # not present in this fixture's _HEADER_JSON
    assert ratios["consolidated_pe"] is None


def test_fetch_ratios_handles_full_response_shape(monkeypatch):
    full_response = dict(
        _HEADER_JSON,
        EPS="28.98", PE="45.59", PB="3.41", ROE="7.48", OPM="14.24", NPM="7.99",
        ConEPS="65.15", ConPE="20.28", ConPB=None, ConROE=None, ConOPM="0.00", ConNPM="0.00",
    )
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(full_response))

    ratios = bse_client.fetch_ratios("500325")

    assert ratios == {
        "eps": 28.98, "pe": 45.59, "pb": 3.41, "roe": 7.48, "opm": 14.24, "npm": 7.99,
        "consolidated_eps": 65.15, "consolidated_pe": 20.28, "consolidated_pb": None,
        "consolidated_roe": None, "consolidated_opm": 0.0, "consolidated_npm": 0.0,
    }


def test_fetch_ratios_returns_none_on_network_failure(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("network down")

    monkeypatch.setattr(bse_client.requests, "get", boom)

    assert bse_client.fetch_ratios("500325") is None


def test_fetch_ratios_for_symbol_returns_none_when_scrip_code_not_found(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_SEARCH_HTML))

    assert bse_client.fetch_ratios_for_symbol("NOTLISTED") is None


# Shape verified against the real (unofficial) BSE AnnSubCategoryGetData endpoint.
_ANNOUNCEMENTS_JSON = {
    "Table": [
        {
            "SCRIP_CD": 500325,
            "NEWSSUB": "Newspaper Clippings - Special Window For Transfer",
            "MORE": "The newspaper clippings of the advertisement...",
            "HEADLINE": "The newspaper clippings...",
            "ATTACHMENTNAME": "f5129b54-de13-4e65-a1c4-e1e33d27e773.pdf",
            "NEWS_DT": "2026-08-07T17:17:39.373",
            "SLONGNAME": "Reliance Industries Ltd",
        }
    ],
    "Table1": [{"ROWCNT": 1}],
}


def test_fetch_company_announcements_parses_response_shape(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_ANNOUNCEMENTS_JSON))

    results = bse_client.fetch_company_announcements(
        "RELIANCE", "500325", datetime(2026, 7, 13), datetime(2026, 8, 12)
    )

    assert len(results) == 1
    r = results[0]
    # tradingsymbol is the ticker the caller asked for, NOT SLONGNAME (BSE's
    # response only carries the full company name, not the ticker).
    assert r["tradingsymbol"] == "RELIANCE"
    assert r["subject"] == "Newspaper Clippings - Special Window For Transfer"
    assert r["attachment_url"] == (
        "https://www.bseindia.com/xml-data/corpfiling/AttachLive/f5129b54-de13-4e65-a1c4-e1e33d27e773.pdf"
    )
    assert r["broadcast_date"] == datetime(2026, 8, 7, 17, 17, 39, 373000)


def test_fetch_company_announcements_handles_empty_table(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse({}))

    assert bse_client.fetch_company_announcements("RELIANCE", "500325", datetime(2026, 7, 13), datetime(2026, 8, 12)) == []


def test_fetch_company_announcements_returns_empty_on_network_failure(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("network down")

    monkeypatch.setattr(bse_client.requests, "get", boom)

    assert bse_client.fetch_company_announcements("RELIANCE", "500325", datetime(2026, 7, 13), datetime(2026, 8, 12)) == []


def test_fetch_company_announcements_for_symbol_returns_empty_when_scrip_code_not_found(monkeypatch):
    monkeypatch.setattr(bse_client.requests, "get", lambda *a, **kw: _FakeResponse(_SEARCH_HTML))

    assert bse_client.fetch_company_announcements_for_symbol("NOTLISTED", datetime(2026, 7, 13), datetime(2026, 8, 12)) == []
