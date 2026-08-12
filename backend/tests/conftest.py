import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("ENCRYPTION_KEY", "5fCni4QzI7CxCBQFakqf2WgI--CzWsiUnLoVjztKxc8=")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("DATABASE_URL", "sqlite:///./data/test.db")
os.environ.setdefault("COOKIE_SECURE", "false")

from app.migrate import run_migrations  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402

run_migrations()  # ensure schema exists even if a test file is run in isolation

TEST_USER_EMAIL = "admin@example.com"
TEST_USER_PASSWORD = "test-password"


@pytest.fixture(autouse=True, scope="session")
def _seed_verified_test_user():
    """Every test authenticates as this pre-verified user rather than a
    hard-coded admin -- matches the real signup/verify flow's end state."""
    db = SessionLocal()
    if not db.query(User).filter(User.email == TEST_USER_EMAIL).one_or_none():
        db.add(
            User(
                name="Test User",
                email=TEST_USER_EMAIL,
                phone_number="9999999999",
                password_hash=hash_password(TEST_USER_PASSWORD),
                is_verified=True,
            )
        )
        db.commit()
    db.close()
    yield
