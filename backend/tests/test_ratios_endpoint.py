from fastapi.testclient import TestClient

from app import bse_client
from app.main import app


def _login(client: TestClient):
    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
    assert res.status_code == 200


def test_ratios_returns_available_data(monkeypatch):
    monkeypatch.setattr(
        bse_client,
        "fetch_ratios_for_symbol",
        lambda symbol: {
            "eps": 28.98, "pe": 45.59, "pb": 3.41, "roe": 7.48, "opm": 14.24, "npm": 7.99,
            "consolidated_eps": 65.15, "consolidated_pe": 20.28, "consolidated_pb": None,
            "consolidated_roe": None, "consolidated_opm": 0.0, "consolidated_npm": 0.0,
        },
    )
    with TestClient(app) as client:
        _login(client)
        res = client.get("/api/dashboard/ratios/RELIANCE")
        assert res.status_code == 200
        body = res.json()
        assert body["available"] is True
        assert body["pe"] == 45.59


def test_ratios_degrades_gracefully_when_unresolvable(monkeypatch):
    monkeypatch.setattr(bse_client, "fetch_ratios_for_symbol", lambda symbol: None)
    with TestClient(app) as client:
        _login(client)
        res = client.get("/api/dashboard/ratios/NOTLISTED")
        assert res.status_code == 200
        assert res.json() == {"available": False}


def test_ratios_requires_authentication():
    with TestClient(app) as client:
        res = client.get("/api/dashboard/ratios/RELIANCE")
        assert res.status_code == 401
