"""One-off local helper: creates a pre-verified user, bypassing the
SMTP-dependent signup/verification flow. For local dev only -- not part
of the app's normal code path, safe to delete after use.
"""
import secrets

from app.db import SessionLocal
from app.models import User
from app.security import hash_password

NAME = "Bharet"
EMAIL = "MITTAL@bharet.in"

db = SessionLocal()
existing = db.query(User).filter(User.email == EMAIL).one_or_none()
if existing:
    print(f"User already exists: {EMAIL} (id={existing.id}, verified={existing.is_verified})")
else:
    password = secrets.token_urlsafe(12)
    user = User(
        name=NAME,
        email=EMAIL,
        phone_number=None,
        password_hash=hash_password(password),
        is_verified=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    print(f"Created verified user id={user.id}")
    print(f"Email:    {EMAIL}")
    print(f"Password: {password}")
db.close()
