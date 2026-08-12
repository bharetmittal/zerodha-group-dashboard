from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app import email_sender
from app.db import SessionLocal
from app.main import app
from app.models import User


def _cleanup_user(email: str):
    db = SessionLocal()
    db.query(User).filter(User.email == email).delete()
    db.commit()
    db.close()


def test_signup_creates_unverified_user_and_blocks_login(monkeypatch):
    sent = {}
    monkeypatch.setattr(
        email_sender,
        "send_verification_email",
        lambda to_address, name, link: sent.update(to=to_address, name=name, link=link),
    )

    email = "newmember@example.com"
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/auth/signup",
                json={"name": "New Member", "email": email, "phone_number": "9876543210", "password": "pw123456"},
            )
            assert res.status_code == 200
            assert sent["to"] == email
            assert "token=" in sent["link"]

            # Not verified yet -- login should be blocked.
            login = client.post("/api/auth/login", json={"email": email, "password": "pw123456"})
            assert login.status_code == 403

            token = sent["link"].split("token=")[1]
            verify = client.get(f"/api/auth/verify-email?token={token}", follow_redirects=False)
            assert verify.status_code in (302, 307)
            assert "verified=success" in verify.headers["location"]

            login_after = client.post("/api/auth/login", json={"email": email, "password": "pw123456"})
            assert login_after.status_code == 200
    finally:
        _cleanup_user(email)


def test_signup_rejects_duplicate_email(monkeypatch):
    monkeypatch.setattr(email_sender, "send_verification_email", lambda *a, **k: None)

    email = "dupe@example.com"
    try:
        with TestClient(app) as client:
            first = client.post(
                "/api/auth/signup",
                json={"name": "A", "email": email, "phone_number": "1", "password": "pw123456"},
            )
            assert first.status_code == 200

            second = client.post(
                "/api/auth/signup",
                json={"name": "B", "email": email, "phone_number": "2", "password": "pw123456"},
            )
            assert second.status_code == 400
    finally:
        _cleanup_user(email)


def test_signup_rolls_back_user_if_email_send_fails(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(email_sender, "send_verification_email", boom)

    email = "willfail@example.com"
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/auth/signup",
                json={"name": "C", "email": email, "phone_number": "3", "password": "pw123456"},
            )
            assert res.status_code == 502

        db = SessionLocal()
        assert db.query(User).filter(User.email == email).one_or_none() is None
        db.close()
    finally:
        _cleanup_user(email)


def test_verify_email_rejects_expired_token():
    db = SessionLocal()
    user = User(
        name="Expired",
        email="expired@example.com",
        phone_number="4",
        password_hash="unused",
        is_verified=False,
        verification_token="expired-token-123",
        verification_token_expires_at=datetime.utcnow() - timedelta(hours=1),
    )
    db.add(user)
    db.commit()
    db.close()

    try:
        with TestClient(app) as client:
            res = client.get("/api/auth/verify-email?token=expired-token-123", follow_redirects=False)
            assert "verified=failed" in res.headers["location"]
    finally:
        _cleanup_user("expired@example.com")


def test_verify_email_rejects_unknown_token():
    with TestClient(app) as client:
        res = client.get("/api/auth/verify-email?token=not-a-real-token", follow_redirects=False)
        assert "verified=failed" in res.headers["location"]


def test_resend_verification_issues_new_token(monkeypatch):
    links = []
    monkeypatch.setattr(
        email_sender, "send_verification_email", lambda to_address, name, link: links.append(link)
    )

    email = "resend@example.com"
    try:
        with TestClient(app) as client:
            client.post(
                "/api/auth/signup",
                json={"name": "D", "email": email, "phone_number": "5", "password": "pw123456"},
            )
            first_token = links[0].split("token=")[1]

            resend = client.post("/api/auth/resend-verification", json={"email": email})
            assert resend.status_code == 200
            second_token = links[1].split("token=")[1]

            assert first_token != second_token
    finally:
        _cleanup_user(email)
