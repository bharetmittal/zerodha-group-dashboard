"""Thin wrapper around pykiteconnect for the per-account calls this app needs.

Includes mutual fund order/SIP placement -- these submit real orders against
real money through the caller's Kite Connect API keys. Callers (routers) are
responsible for confirmation-before-submit and audit logging; this module
just forwards to the SDK and lets `kiteconnect.exceptions.*` propagate.
"""
from __future__ import annotations

from datetime import date, datetime

from kiteconnect import KiteConnect


def login_url(api_key: str) -> str:
    return KiteConnect(api_key=api_key).login_url()


def exchange_request_token(api_key: str, api_secret: str, request_token: str) -> str:
    kite = KiteConnect(api_key=api_key)
    data = kite.generate_session(request_token, api_secret=api_secret)
    return data["access_token"]


def fetch_holdings(api_key: str, access_token: str) -> list[dict]:
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return kite.holdings()


def fetch_positions(api_key: str, access_token: str) -> list[dict]:
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return kite.positions().get("net", [])


def fetch_available_cash(api_key: str, access_token: str) -> float:
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    margins = kite.margins()
    return margins.get("equity", {}).get("available", {}).get("live_balance", 0.0)


def build_instrument_token_map(api_key: str, access_token: str, exchange: str = "NSE") -> dict[str, int]:
    """tradingsymbol -> instrument_token, needed to call historical_data().

    Fetches the full (large) instrument dump for one exchange; call this once
    per refresh cycle and reuse the map, not once per symbol.
    """
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return {row["tradingsymbol"]: row["instrument_token"] for row in kite.instruments(exchange)}


def fetch_historical(
    api_key: str, access_token: str, instrument_token: int, from_date: date, to_date: date
) -> list[dict]:
    """Daily OHLCV candles. Requires the Kite Connect app to have historical
    data access enabled -- check this on the app's page at developers.kite.trade."""
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    candles = kite.historical_data(instrument_token, from_date, to_date, interval="day")
    return [
        {
            "date": c["date"].date() if isinstance(c["date"], datetime) else c["date"],
            "open": c["open"],
            "high": c["high"],
            "low": c["low"],
            "close": c["close"],
            "volume": c["volume"],
        }
        for c in candles
    ]


def fetch_mf_holdings(api_key: str, access_token: str) -> list[dict]:
    """Mutual fund holdings (Coin). Field names verified against Kite Connect's
    public docs: folio, fund, tradingsymbol (ISIN), average_price, last_price,
    quantity, pnl."""
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return kite.mf_holdings()


def fetch_mf_sips(api_key: str, access_token: str) -> list[dict]:
    """Active/paused mutual fund SIPs. Field names verified against Kite
    Connect's public docs: sip_id, fund, status, frequency, instalment_amount,
    next_instalment (yyyy-mm-dd), pending_instalments."""
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return kite.mf_sips()


def update_mf_sip_status(api_key: str, access_token: str, sip_id: str, status: str) -> dict:
    """`status` is "paused" or "active" -- Kite Connect has no separate
    pause/resume endpoint, both go through modify_mf_sip."""
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return kite.modify_mf_sip(sip_id=sip_id, status=status)


def fetch_mf_order_status(api_key: str, access_token: str, order_id: str) -> dict:
    """Field names verified against Kite Connect's public docs: status
    (COMPLETE, REJECTED, CANCELLED, OPEN, and possibly others), status_message
    (human-readable explanation, mainly populated on failure)."""
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)
    return kite.mf_orders(order_id=order_id)

