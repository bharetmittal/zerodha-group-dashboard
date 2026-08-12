import logging

from app.migrate import run_migrations


def test_run_migrations_does_not_leave_root_logger_capped_at_warn():
    """alembic.ini's [logger_root] sets level=WARN as a side effect of
    running migrations -- left uncorrected, this silently swallows every
    logger.info() call anywhere in the app (e.g. scheduler.py's job
    logging) for the rest of the process, with no error to indicate it."""
    logging.getLogger().setLevel(logging.WARNING)  # simulate alembic's side effect
    run_migrations()
    assert logging.getLogger().getEffectiveLevel() <= logging.INFO
