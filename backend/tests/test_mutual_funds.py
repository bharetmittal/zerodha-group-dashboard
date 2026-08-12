from datetime import date

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Account, MFHoldingSnapshot, MFSipSnapshot


def _login(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
    assert res.status_code == 200


def test_mf_holdings_and_sips_endpoints():
    db = SessionLocal()
    account = Account(nickname="MF Test", broker="kite", api_key="k", encrypted_api_secret="unused")
    db.add(account)
    db.commit()
    db.refresh(account)

    db.add(
        MFHoldingSnapshot(
            account_id=account.id,
            folio="1234",
            fund="Test Fund - Direct Plan",
            tradingsymbol="INF000K01ZZ9",
            quantity=100.0,
            average_price=50.0,
            last_price=60.0,
            pnl=1000.0,
        )
    )
    db.add(
        MFSipSnapshot(
            account_id=account.id,
            sip_id="sip123",
            fund="Test Fund - Direct Plan",
            status="ACTIVE",
            frequency="monthly",
            instalment_amount=5000.0,
            next_instalment=date(2026, 8, 5),
            pending_instalments=-1,
        )
    )
    db.commit()
    account_id = account.id
    db.close()

    try:
        with TestClient(app) as client:
            _login(client)

            holdings_resp = client.get("/api/dashboard/mf-holdings")
            assert holdings_resp.status_code == 200
            body = holdings_resp.json()
            assert body["holdings"][0]["fund"] == "Test Fund - Direct Plan"
            assert body["holdings"][0]["current_value"] == 6000.0
            assert body["grand_total"]["pnl"] == 1000.0

            sips_resp = client.get("/api/dashboard/mf-sips")
            assert sips_resp.status_code == 200
            sips = sips_resp.json()
            assert sips[0]["frequency"] == "monthly"
            assert sips[0]["next_instalment"] == "2026-08-05"
    finally:
        db = SessionLocal()
        db.query(MFHoldingSnapshot).filter(MFHoldingSnapshot.account_id == account_id).delete()
        db.query(MFSipSnapshot).filter(MFSipSnapshot.account_id == account_id).delete()
        db.query(Account).filter(Account.id == account_id).delete()
        db.commit()
        db.close()
