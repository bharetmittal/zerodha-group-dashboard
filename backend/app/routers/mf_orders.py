from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from kiteconnect.exceptions import GeneralException, InputException, OrderException, TokenException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import broker_client
from app.db import get_db
from app.models import Account, MfOrderAudit, User
from app.security import require_user

router = APIRouter(prefix="/api/mf-orders", tags=["mf-orders"])


def _kite_error_to_http(exc: Exception) -> HTTPException:
    if isinstance(exc, InputException):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, TokenException):
        return HTTPException(status_code=401, detail="Kite access token is invalid or expired -- re-authenticate this account")
    if isinstance(exc, OrderException):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, GeneralException):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=502, detail=f"Unexpected error from broker: {exc}")


def _get_account(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


def _audit(
    db: Session,
    account_id: int,
    user_id: int,
    action_type: str,
    tradingsymbol: str,
    amount: float | None = None,
    quantity: float | None = None,
    sip_id: str | None = None,
    kite_order_id: str | None = None,
    status: str = "submitted",
    error_message: str | None = None,
) -> None:
    db.add(
        MfOrderAudit(
            account_id=account_id,
            user_id=user_id,
            action_type=action_type,
            tradingsymbol=tradingsymbol,
            amount=amount,
            quantity=quantity,
            sip_id=sip_id,
            kite_order_id=kite_order_id,
            status=status,
            error_message=error_message,
        )
    )
    db.commit()


class AccountScopedRequest(BaseModel):
    account_id: int


@router.patch("/sips/{sip_id}/pause")
def pause_sip(sip_id: str, body: AccountScopedRequest, db: Session = Depends(get_db), user: User = Depends(require_user)):
    account = _get_account(db, body.account_id)
    try:
        broker_client.toggle_sip(account, sip_id, active=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        _audit(db, account.id, user.id, "sip_pause", "", sip_id=sip_id, status="failed", error_message=str(exc))
        raise _kite_error_to_http(exc)
    _audit(db, account.id, user.id, "sip_pause", "", sip_id=sip_id, kite_order_id=sip_id)
    return {"status": "paused"}


@router.patch("/sips/{sip_id}/resume")
def resume_sip(sip_id: str, body: AccountScopedRequest, db: Session = Depends(get_db), user: User = Depends(require_user)):
    account = _get_account(db, body.account_id)
    try:
        broker_client.toggle_sip(account, sip_id, active=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        _audit(db, account.id, user.id, "sip_resume", "", sip_id=sip_id, status="failed", error_message=str(exc))
        raise _kite_error_to_http(exc)
    _audit(db, account.id, user.id, "sip_resume", "", sip_id=sip_id, kite_order_id=sip_id)
    return {"status": "active"}


@router.get("/{order_id}/status")
def order_status(
    order_id: str, account_id: int, db: Session = Depends(get_db), _user: User = Depends(require_user)
):
    account = _get_account(db, account_id)
    try:
        result = broker_client.fetch_mf_order_status(account, order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise _kite_error_to_http(exc)
    return {"status": result.get("status"), "status_message": result.get("status_message")}


@router.get("/audit")
def audit_log(db: Session = Depends(get_db), _user: User = Depends(require_user)):
    rows = (
        db.query(MfOrderAudit, Account.nickname, User.name)
        .join(Account, Account.id == MfOrderAudit.account_id)
        .join(User, User.id == MfOrderAudit.user_id)
        .order_by(MfOrderAudit.created_at.desc())
        .limit(200)
        .all()
    )
    return [
        {
            "id": a.id,
            "created_at": a.created_at,
            "account_nickname": nickname,
            "user_name": user_name,
            "action_type": a.action_type,
            "tradingsymbol": a.tradingsymbol,
            "amount": a.amount,
            "quantity": a.quantity,
            "sip_id": a.sip_id,
            "kite_order_id": a.kite_order_id,
            "status": a.status,
            "error_message": a.error_message,
        }
        for a, nickname, user_name in rows
    ]
