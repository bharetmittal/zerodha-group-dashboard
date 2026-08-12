from app import nse_news


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, payload):
        self._payload = payload
        self.last_params = None

    def get(self, url, params=None, timeout=None):
        self.last_params = params
        return _FakeResponse(self._payload)


# Shape verified against the real (unofficial) NSE endpoint during development.
_SAMPLE_ROW = {
    "symbol": "RELIANCE",
    "desc": "Board Meeting Intimation",
    "attchmntText": "Reliance Industries has informed the Exchange about a board meeting.",
    "attchmntFile": "https://nsearchives.nseindia.com/corporate/RELIANCE_notice.pdf",
    "an_dt": "30-Jul-2026 16:35:08",
}


def test_fetch_announcements_filters_to_held_symbols(monkeypatch):
    other_row = dict(_SAMPLE_ROW, symbol="SOMEOTHERSTOCK")
    monkeypatch.setattr(nse_news, "_session", lambda: _FakeSession([_SAMPLE_ROW, other_row]))

    results = nse_news.fetch_announcements(["RELIANCE", "TCS"])

    assert len(results) == 1
    assert results[0]["tradingsymbol"] == "RELIANCE"
    assert results[0]["subject"] == "Board Meeting Intimation"
    assert "board meeting" in results[0]["description"].lower()
    assert results[0]["attachment_url"].endswith(".pdf")
    assert results[0]["broadcast_date"].year == 2026


def test_fetch_announcements_returns_empty_list_on_request_failure(monkeypatch):
    def boom():
        raise RuntimeError("network down")

    monkeypatch.setattr(nse_news, "_session", boom)

    assert nse_news.fetch_announcements(["RELIANCE"]) == []


def test_fetch_announcements_short_circuits_on_empty_symbol_list(monkeypatch):
    called = []
    monkeypatch.setattr(nse_news, "_session", lambda: called.append(True))

    assert nse_news.fetch_announcements([]) == []
    assert called == []  # never even opens a session if there's nothing to filter for


def test_fetch_announcements_requests_a_date_range_not_just_the_default(monkeypatch):
    """Without from_date/to_date, this endpoint only returns the ~20 most
    recent announcements across the WHOLE market (not per-symbol) --
    verified live: that's ~10 unique symbols out of ~2.3k listed companies,
    so a specific held stock almost never shows up by chance. A real date
    range (verified: 30 days -> ~20k rows/~2.3k symbols) is required."""
    fake_session = _FakeSession([_SAMPLE_ROW])
    monkeypatch.setattr(nse_news, "_session", lambda: fake_session)

    nse_news.fetch_announcements(["RELIANCE"])

    assert fake_session.last_params is not None
    assert "from_date" in fake_session.last_params
    assert "to_date" in fake_session.last_params
    # NSE's endpoint expects DD-MM-YYYY, not ISO -- verified against the real API.
    from datetime import datetime

    datetime.strptime(fake_session.last_params["from_date"], "%d-%m-%Y")
    datetime.strptime(fake_session.last_params["to_date"], "%d-%m-%Y")
