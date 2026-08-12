import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app import email_sender
from app.config import settings
from app.db import get_db
from app.models import User
from app.security import COOKIE_NAME, create_session_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

VERIFICATION_TOKEN_TTL_HOURS = 24


class SignupRequest(BaseModel):
    name: str
    email: EmailStr
    phone_number: str
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    remember: bool = False


class ResendVerificationRequest(BaseModel):
    email: EmailStr


def _issue_verification_token(user: User, db: Session) -> None:
    """Generates a fresh token, stores it, and emails the link. Raises
    HTTPException (502) if the email can't be sent -- callers that just
    created the user should delete it on that path rather than leave a
    permanently stuck, unverifiable account."""
    user.verification_token = secrets.token_urlsafe(32)
    user.verification_token_expires_at = datetime.utcnow() + timedelta(hours=VERIFICATION_TOKEN_TTL_HOURS)
    db.commit()

    link = f"{settings.app_base_url}/api/auth/verify-email?token={user.verification_token}"
    try:
        email_sender.send_verification_email(user.email, user.name, link)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not send verification email -- check SMTP settings and try again",
        ) from exc


@router.post("/signup")
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == body.email).one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    user = User(
        name=body.name,
        email=body.email,
        phone_number=body.phone_number,
        password_hash=hash_password(body.password),
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    try:
        _issue_verification_token(user, db)
    except HTTPException:
        db.delete(user)
        db.commit()
        raise

    return {"ok": True, "message": "Check your email to verify your account."}


@router.get("/verify-email")
def verify_email(token: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.verification_token == token).one_or_none()
    if not user or not user.verification_token_expires_at or user.verification_token_expires_at < datetime.utcnow():
        return RedirectResponse(f"{settings.app_base_url}/login?verified=failed")

    user.is_verified = True
    user.verification_token = None
    user.verification_token_expires_at = None
    db.commit()

    return RedirectResponse(f"{settings.app_base_url}/login?verified=success")


@router.post("/resend-verification")
def resend_verification(body: ResendVerificationRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).one_or_none()
    if not user or user.is_verified:
        # Don't reveal whether an email is registered, and no-op if already verified.
        return {"ok": True}

    _issue_verification_token(user, db)
    return {"ok": True}


@router.post("/login")
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Please verify your email first")

    # "Keep me signed in" only lengthens this app's own session cookie --
    # the password itself is never stored to achieve it, so a stolen
    # database still can't be used to log into Zerodha.
    ttl_minutes = settings.remember_me_ttl_minutes if body.remember else settings.session_ttl_minutes
    token = create_session_token(user.id, ttl_minutes)
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=ttl_minutes * 60,
    )
    return {"ok": True, "name": user.name}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}
