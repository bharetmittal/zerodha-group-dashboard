from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from kiteconnect.exceptions import KiteException
from pydantic import BaseModel, model_validator
from sqlalchemy.orm import Session

from app import kite_client
from app.config import settings
from app.db import get_db
from app.models import Account, User
from app.security import decrypt_value, encrypt_value, require_user

router = APIRouter(prefix="/api/accounts", tags=["accounts"])

IST = ZoneInfo("Asia/Kolkata")


def today_ist():
    return datetime.now(IST).date()


def token_status(account: Account) -> str:
    if not account.encrypted_access_token or not account.token_date:
        return "missing"
    return "valid" if account.token_date == today_ist() else "expired"


def serialize_account(account: Account) -> dict:
    return {
        "id": account.id,
        "nickname": account.nickname,
        "broker": account.broker,
        "api_key": account.api_key,
        "token_status": token_status(account),
        "cash_available": account.cash_available,
        "cash_updated_at": account.cash_updated_at,
    }


class AccountCreate(BaseModel):
    nickname: str
    broker: str = "kite"
    api_key: str
    api_secret: Optional[str] = None

    @model_validator(mode="after")
    def _check_broker_fields(self):
        # Kite is the only supported broker; `broker` is kept on the model
        # (and column) so existing rows stay valid and a second broker could
        # be reintroduced without a migration.
        if self.broker != "kite":
            raise ValueError("broker must be 'kite'")
        if not self.api_secret:
            raise ValueError("api_secret is required for a Kite account")
        return self


@router.get("")
def list_accounts(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    accounts = db.query(Account).order_by(Account.id).all()
    return [serialize_account(a) for a in accounts]


@router.post("")
def create_account(
    body: AccountCreate, db: Session = Depends(get_db), _user: User = Depends(require_user)
):
    account = Account(
        nickname=body.nickname,
        broker=body.broker,
        api_key=body.api_key,
        encrypted_api_secret=encrypt_value(body.api_secret) if body.api_secret else None,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return serialize_account(account)


@router.delete("/{account_id}")
def delete_account(
    account_id: int, db: Session = Depends(get_db), _user: User = Depends(require_user)
):
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    db.delete(account)
    db.commit()
    return {"ok": True}


@router.get("/{account_id}/login-url")
def get_login_url(
    account_id: int, db: Session = Depends(get_db), _user: User = Depends(require_user)
):
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.broker != "kite":
        raise HTTPException(status_code=400, detail="Only Kite accounts use the login-url/callback flow")
    return {"login_url": kite_client.login_url(account.api_key)}


@router.get("/{account_id}/kite/callback")
def kite_callback(account_id: int, request_token: str, status: str = "success", db: Session = Depends(get_db)):
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if status != "success":
        return RedirectResponse(f"{settings.app_base_url}/accounts?login=failed")

    api_secret = decrypt_value(account.encrypted_api_secret)
    try:
        access_token = kite_client.exchange_request_token(account.api_key, api_secret, request_token)
    except KiteException:
        # request_token is single-use and short-lived -- this is expected if
        # the callback URL is revisited/reloaded/double-submitted, not just a
        # theoretical edge case. Fail gracefully instead of a bare 500.
        return RedirectResponse(f"{settings.app_base_url}/accounts?login=failed")

    account.encrypted_access_token = encrypt_value(access_token)
    account.token_date = today_ist()
    db.commit()

    return RedirectResponse(f"{settings.app_base_url}/accounts?login=success")
