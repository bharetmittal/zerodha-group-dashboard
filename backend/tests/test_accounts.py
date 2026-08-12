from datetime import date

from fastapi.testclient import TestClient

from app import kite_client
from app.main import app


def _login(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
    assert res.status_code == 200


def test_login_rejects_bad_password():
    with TestClient(app) as client:
        res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "wrong"})
        assert res.status_code == 401


def test_add_account_and_kite_callback(monkeypatch):
    with TestClient(app) as client:
        _login(client)

        create = client.post(
            "/api/accounts",
            json={"nickname": "Dad", "api_key": "testkey123", "api_secret": "shh"},
        )
        assert create.status_code == 200
        account_id = create.json()["id"]
        assert create.json()["token_status"] == "missing"

        monkeypatch.setattr(
            kite_client, "exchange_request_token", lambda api_key, api_secret, request_token: "fake-access-token"
        )

        callback = client.get(
            f"/api/accounts/{account_id}/kite/callback",
            params={"request_token": "abc", "status": "success"},
            follow_redirects=False,
        )
        assert callback.status_code in (302, 307)
        assert "login=success" in callback.headers["location"]

        accounts = client.get("/api/accounts").json()
        refreshed = next(a for a in accounts if a["id"] == account_id)
        assert refreshed["token_status"] == "valid"

        client.delete(f"/api/accounts/{account_id}")


def test_kite_callback_handles_expired_or_reused_request_token(monkeypatch):
    """Kite request_tokens are single-use and short-lived -- revisiting or
    double-submitting the callback URL should fail gracefully, not 500."""
    from kiteconnect.exceptions import TokenException

    with TestClient(app) as client:
        _login(client)

        create = client.post(
            "/api/accounts",
            json={"nickname": "Mom", "api_key": "testkey456", "api_secret": "shh"},
        )
        account_id = create.json()["id"]

        def raise_token_exception(api_key, api_secret, request_token):
            raise TokenException("Token is invalid or has expired.")

        monkeypatch.setattr(kite_client, "exchange_request_token", raise_token_exception)

        callback = client.get(
            f"/api/accounts/{account_id}/kite/callback",
            params={"request_token": "stale-or-reused", "status": "success"},
            follow_redirects=False,
        )
        assert callback.status_code in (302, 307)
        assert "login=failed" in callback.headers["location"]

        accounts = client.get("/api/accounts").json()
        refreshed = next(a for a in accounts if a["id"] == account_id)
        assert refreshed["token_status"] == "missing"

        client.delete(f"/api/accounts/{account_id}")
