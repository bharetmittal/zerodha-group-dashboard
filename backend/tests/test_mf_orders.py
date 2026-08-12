from datetime import datetime

from fastapi.testclient import TestClient

from app import kite_client
from app.db import SessionLocal
from app.main import app
from app.models import Account, MfOrderAudit, User
from app.security import encrypt_value


def _login(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
    assert res.status_code == 200


def _make_kite_account(broker="kite"):
    db = SessionLocal()
    account = Account(
        nickname="MF Order Test",
        broker=broker,
        api_key="testkey123",
        encrypted_api_secret=encrypt_value("shh"),
        encrypted_access_token=encrypt_value("fake-access-token"),
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    account_id = account.id
    db.close()
    return account_id


def _cleanup(account_id: int):
    db = SessionLocal()
    db.query(MfOrderAudit).filter(MfOrderAudit.account_id == account_id).delete()
    db.query(Account).filter(Account.id == account_id).delete()
    db.commit()
    db.close()


def test_order_status(monkeypatch):
    account_id = _make_kite_account()
    try:
        monkeypatch.setattr(
            kite_client,
            "fetch_mf_order_status",
            lambda *a, **kw: {"status": "COMPLETE", "status_message": None, "order_id": "order-9"},
        )
        with TestClient(app) as client:
            _login(client)
            res = client.get("/api/mf-orders/order-9/status", params={"account_id": account_id})
            assert res.status_code == 200
            assert res.json() == {"status": "COMPLETE", "status_message": None}
    finally:
        _cleanup(account_id)


def test_audit_log_lists_actions_newest_first():
    """Rows are seeded directly rather than driven through order endpoints:
    buy/sell placement was removed from the app, so pause/resume are now the
    only writers -- but the log still has to render older buy/sell rows that
    already exist in the table."""
    account_id = _make_kite_account()
    db = SessionLocal()
    user_id = db.query(User).filter(User.email == "admin@example.com").one().id
    db.add(
        MfOrderAudit(
            account_id=account_id, user_id=user_id, action_type="buy",
            tradingsymbol="INF000K01ZZ9", amount=1000, status="submitted",
            created_at=datetime(2026, 1, 1, 10, 0),
        )
    )
    db.add(
        MfOrderAudit(
            account_id=account_id, user_id=user_id, action_type="sell",
            tradingsymbol="INF000K01ZZ9", quantity=5, status="submitted",
            created_at=datetime(2026, 1, 2, 10, 0),
        )
    )
    db.commit()
    db.close()

    try:
        with TestClient(app) as client:
            _login(client)
            res = client.get("/api/mf-orders/audit")
            assert res.status_code == 200
            our_rows = [r for r in res.json() if r["account_nickname"] == "MF Order Test"]
            assert len(our_rows) == 2
            assert our_rows[0]["action_type"] == "sell"  # newest first
            assert our_rows[1]["action_type"] == "buy"
            assert our_rows[0]["user_name"] == "Test User"
    finally:
        _cleanup(account_id)
