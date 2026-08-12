"""Runs Alembic migrations programmatically on app startup (replaces the old
Base.metadata.create_all -- now that schema changes are tracked as migrations,
create_all would fight with Alembic's version table)."""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

_BACKEND_DIR = Path(__file__).resolve().parent.parent


def run_migrations() -> None:
    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")
    # alembic.ini's [logger_root] sets level=WARN, which -- since this runs
    # at import time before the app's own loggers (e.g. scheduler.py's) are
    # used -- silently caps every logger.info() call anywhere in this app
    # for the life of the process, with no error or warning to indicate it.
    # Reset it back to a sane default now that migrations are done.
    logging.getLogger().setLevel(logging.INFO)
