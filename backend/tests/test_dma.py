from datetime import date, timedelta
from statistics import mean
from types import SimpleNamespace

from app.db import SessionLocal
from app.dma import annotate_with_sma, latest_crossover
from app.models import HistoricalCandle


def _fake_candle(i: int, close: float):
    return SimpleNamespace(date=date(2026, 1, 1) + timedelta(days=i), open=close, high=close, low=close,
                            close=close, volume=1000)


def test_sma_matches_independent_rolling_mean():
    closes = list(range(1, 61))  # 60 daily closes, 1..60
    candles = [_fake_candle(i, c) for i, c in enumerate(closes)]

    rows = annotate_with_sma(candles)

    assert rows[48]["sma50"] is None  # only 49 values so far, window not filled
    assert rows[49]["sma50"] == mean(closes[0:50])
    assert rows[59]["sma50"] == mean(closes[10:60])
    assert all(r["sma200"] is None for r in rows)  # never 200 values in this series


def test_latest_crossover_detects_upward_cross():
    db = SessionLocal()
    try:
        db.query(HistoricalCandle).filter(HistoricalCandle.tradingsymbol == "TESTSYM").delete()

        # 55 flat days at 100 (fills the 50-day window), then a dip below the
        # average and a rise back above it on the final day.
        closes = [100.0] * 55 + [90.0, 110.0]
        for i, close in enumerate(closes):
            db.add(
                HistoricalCandle(
                    exchange="NSE",
                    tradingsymbol="TESTSYM",
                    date=date(2026, 1, 1) + timedelta(days=i),
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    volume=1000,
                )
            )
        db.commit()

        result = latest_crossover(db, "NSE", "TESTSYM")
        assert result == {"dma": 50, "direction": "up"}
    finally:
        db.query(HistoricalCandle).filter(HistoricalCandle.tradingsymbol == "TESTSYM").delete()
        db.commit()
        db.close()
