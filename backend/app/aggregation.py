"""Grand-total computation shared by the dashboard API and the scheduler's
daily portfolio-value snapshot job (kept in one place to avoid duplicating
the math, and to avoid a circular import between dashboard.py and
scheduler.py)."""
from sqlalchemy.orm import Session

from app.models import Account


def compute_grand_totals(db: Session) -> dict:
    accounts = db.query(Account).all()
    invested = current = cash = 0.0
    for account in accounts:
        invested += sum(h.average_price * h.quantity for h in account.holdings)
        current += sum(h.last_price * h.quantity for h in account.holdings)
        cash += account.cash_available or 0.0

    return {
        "invested_value": invested,
        "current_value": current,
        "pnl": current - invested,
        "cash_available": cash,
    }
