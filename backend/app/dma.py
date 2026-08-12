"""Rolling 50/200-day moving averages and crossover detection, computed on
read from cached HistoricalCandle rows -- no extra storage, no pandas
dependency needed for a plain rolling average."""
from __future__ import annotations

from typing import Optional

from app.models import HistoricalCandle


def _rolling_sma(values: list[float], window: int) -> list[Optional[float]]:
    result: list[Optional[float]] = []
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= window:
            total -= values[i - window]
        result.append(total / window if i >= window - 1 else None)
    return result


def annotate_with_sma(candles: list[HistoricalCandle]) -> list[dict]:
    closes = [c.close for c in candles]
    sma50 = _rolling_sma(closes, 50)
    sma200 = _rolling_sma(closes, 200)
    return [
        {
            "date": c.date,
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "volume": c.volume,
            "sma50": sma50[i],
            "sma200": sma200[i],
        }
        for i, c in enumerate(candles)
    ]


def _crossover_at(closes: list[float], sma_series: list[Optional[float]], i: int) -> Optional[str]:
    if i == 0 or sma_series[i] is None or sma_series[i - 1] is None:
        return None
    prev_diff = closes[i - 1] - sma_series[i - 1]
    curr_diff = closes[i] - sma_series[i]
    if prev_diff <= 0 < curr_diff:
        return "up"
    if prev_diff >= 0 > curr_diff:
        return "down"
    return None


def latest_crossover(db, exchange: str, tradingsymbol: str) -> Optional[dict]:
    """None, or {"dma": 50|200, "direction": "up"|"down"} if the most recent
    cached trading day crossed above/below that moving average."""
    candles = (
        db.query(HistoricalCandle)
        .filter(HistoricalCandle.exchange == exchange, HistoricalCandle.tradingsymbol == tradingsymbol)
        .order_by(HistoricalCandle.date)
        .all()
    )
    if len(candles) < 2:
        return None

    closes = [c.close for c in candles]
    i = len(candles) - 1

    cross200 = _crossover_at(closes, _rolling_sma(closes, 200), i)
    if cross200:
        return {"dma": 200, "direction": cross200}

    cross50 = _crossover_at(closes, _rolling_sma(closes, 50), i)
    if cross50:
        return {"dma": 50, "direction": cross50}

    return None
