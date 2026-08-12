"""Account-level wrapper over kite_client: takes an Account, decrypts its
stored access token, and forwards to the raw client. Callers (scheduler,
routers) should go through this module rather than importing kite_client
directly so token decryption lives in one place.

This used to dispatch between Kite and Groww; the Groww integration was
removed once it was clear every account here is a Kite account (its two
unverified response-field names were never validated against a real Groww
account either -- see git history if it's ever needed again).
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from app import kite_client
from app.models import Account
from app.security import decrypt_value


def fetch_holdings(account: Account) -> list[dict]:
    return kite_client.fetch_holdings(account.api_key, decrypt_value(account.encrypted_access_token))


def fetch_positions(account: Account) -> list[dict]:
    return kite_client.fetch_positions(account.api_key, decrypt_value(account.encrypted_access_token))


def fetch_available_cash(account: Account) -> float:
    return kite_client.fetch_available_cash(account.api_key, decrypt_value(account.encrypted_access_token))


def fetch_historical(
    account: Account,
    tradingsymbol: str,
    from_date: date,
    to_date: date,
    instrument_token: Optional[int] = None,
) -> list[dict]:
    """`instrument_token` is looked up once per refresh cycle by the caller
    via kite_client.build_instrument_token_map -- `tradingsymbol` is kept in
    the signature for call-site readability and error messages."""
    if instrument_token is None:
        raise ValueError(f"instrument_token is required for Kite historical data ({tradingsymbol})")
    return kite_client.fetch_historical(
        account.api_key, decrypt_value(account.encrypted_access_token), instrument_token, from_date, to_date
    )


def fetch_mf_holdings(account: Account) -> list[dict]:
    return kite_client.fetch_mf_holdings(account.api_key, decrypt_value(account.encrypted_access_token))


def fetch_mf_sips(account: Account) -> list[dict]:
    return kite_client.fetch_mf_sips(account.api_key, decrypt_value(account.encrypted_access_token))


def toggle_sip(account: Account, sip_id: str, active: bool) -> dict:
    return kite_client.update_mf_sip_status(
        account.api_key, decrypt_value(account.encrypted_access_token), sip_id, "active" if active else "paused"
    )


def fetch_mf_order_status(account: Account, order_id: str) -> dict:
    return kite_client.fetch_mf_order_status(
        account.api_key, decrypt_value(account.encrypted_access_token), order_id
    )
