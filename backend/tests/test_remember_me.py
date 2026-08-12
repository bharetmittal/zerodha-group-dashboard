from fastapi.testclient import TestClient
from jose import jwt

from app.config import settings
from app.main import app


def _login(client: TestClient, remember: bool):
    payload = {"email": "admin@example.com", "password": "test-password"}
    if remember:
        payload["remember"] = True
    res = client.post("/api/auth/login", json=payload)
    assert res.status_code == 200
    return res


def _token_ttl_seconds(res) -> int:
    """Reads the session cookie's own exp claim rather than the Set-Cookie
    max-age, so this asserts the token really expires later -- a long
    max-age paired with a short exp would still force a re-login."""
    cookie = res.cookies.get("session")
    claims = jwt.decode(cookie, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    return claims["exp"]


def test_login_without_remember_uses_the_short_session_ttl():
    with TestClient(app) as client:
        res = _login(client, remember=False)
        assert "max-age=%d" % (settings.session_ttl_minutes * 60) in res.headers["set-cookie"].lower()


def test_login_with_remember_uses_the_long_session_ttl():
    with TestClient(app) as client:
        res = _login(client, remember=True)
        assert "max-age=%d" % (settings.remember_me_ttl_minutes * 60) in res.headers["set-cookie"].lower()


def test_remember_me_token_itself_expires_later_not_just_the_cookie():
    with TestClient(app) as client:
        short_exp = _token_ttl_seconds(_login(client, remember=False))
        long_exp = _token_ttl_seconds(_login(client, remember=True))

    assert long_exp > short_exp


def test_remember_me_defaults_to_off_when_field_is_omitted():
    """Existing clients that don't send the field keep the short session."""
    with TestClient(app) as client:
        res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "test-password"})
        assert res.status_code == 200
        assert "max-age=%d" % (settings.session_ttl_minutes * 60) in res.headers["set-cookie"].lower()
