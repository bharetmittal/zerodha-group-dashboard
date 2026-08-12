from datetime import datetime

from sqlalchemy import Boolean, Column, Integer, String, Float, DateTime, Date, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True, index=True)
    phone_number = Column(String, nullable=True)
    password_hash = Column(String, nullable=False)
    is_verified = Column(Boolean, nullable=False, default=False)
    verification_token = Column(String, nullable=True, index=True)
    verification_token_expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    nickname = Column(String, nullable=False)
    broker = Column(String, nullable=False, default="kite")  # "kite" | "groww"
    api_key = Column(String, nullable=False)
    encrypted_api_secret = Column(Text, nullable=True)  # Kite only
    encrypted_totp_secret = Column(Text, nullable=True)  # Groww only
    encrypted_access_token = Column(Text, nullable=True)
    token_date = Column(Date, nullable=True)  # date the current access_token was issued
    cash_available = Column(Float, nullable=True)
    cash_updated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    holdings = relationship("HoldingSnapshot", back_populates="account", cascade="all, delete-orphan")
    positions = relationship("PositionSnapshot", back_populates="account", cascade="all, delete-orphan")
    mf_holdings = relationship("MFHoldingSnapshot", back_populates="account", cascade="all, delete-orphan")
    mf_sips = relationship("MFSipSnapshot", back_populates="account", cascade="all, delete-orphan")


class HoldingSnapshot(Base):
    __tablename__ = "holding_snapshots"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    tradingsymbol = Column(String, nullable=False)
    exchange = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    average_price = Column(Float, nullable=False)
    last_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=True)
    pnl = Column(Float, nullable=False)
    day_change_percentage = Column(Float, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    account = relationship("Account", back_populates="holdings")


class PositionSnapshot(Base):
    __tablename__ = "position_snapshots"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    tradingsymbol = Column(String, nullable=False)
    exchange = Column(String, nullable=False)
    product = Column(String, nullable=True)
    quantity = Column(Integer, nullable=False)
    average_price = Column(Float, nullable=False)
    last_price = Column(Float, nullable=False)
    pnl = Column(Float, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    account = relationship("Account", back_populates="positions")


class HistoricalCandle(Base):
    """Daily OHLCV candles, keyed by symbol (not account) -- a stock held in
    multiple accounts is only fetched/stored once."""

    __tablename__ = "historical_candles"
    __table_args__ = (UniqueConstraint("exchange", "tradingsymbol", "date", name="uq_candle_symbol_date"),)

    id = Column(Integer, primary_key=True)
    exchange = Column(String, nullable=False)
    tradingsymbol = Column(String, nullable=False)
    date = Column(Date, nullable=False)
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Float, nullable=False)


class PortfolioValueHistory(Base):
    """One upserted row per day: the group's grand-total value/P&L/cash."""

    __tablename__ = "portfolio_value_history"

    id = Column(Integer, primary_key=True)
    date = Column(Date, nullable=False, unique=True)
    total_current_value = Column(Float, nullable=False)
    total_invested_value = Column(Float, nullable=False)
    total_pnl = Column(Float, nullable=False)
    total_cash = Column(Float, nullable=False)


class MFHoldingSnapshot(Base):
    """Mutual fund holdings (Kite Connect only -- Groww's SDK has no MF
    endpoints as of this build)."""

    __tablename__ = "mf_holding_snapshots"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    folio = Column(String, nullable=True)
    fund = Column(String, nullable=False)
    tradingsymbol = Column(String, nullable=True)  # ISIN
    quantity = Column(Float, nullable=False)
    average_price = Column(Float, nullable=False)
    last_price = Column(Float, nullable=False)
    pnl = Column(Float, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    account = relationship("Account", back_populates="mf_holdings")


class MFSipSnapshot(Base):
    __tablename__ = "mf_sip_snapshots"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    sip_id = Column(String, nullable=False)
    fund = Column(String, nullable=False)
    status = Column(String, nullable=True)
    frequency = Column(String, nullable=True)
    instalment_amount = Column(Float, nullable=True)
    next_instalment = Column(Date, nullable=True)
    pending_instalments = Column(Integer, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    account = relationship("Account", back_populates="mf_sips")


class MfOrderAudit(Base):
    """Local record of every MF buy/sell/SIP action submitted through this
    app -- not a source of truth (Kite's own mf_orders()/mf_sips() are), but
    Kite has no concept of this app's User accounts, so this is what
    attributes an action to the person who submitted it."""

    __tablename__ = "mf_order_audit"

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action_type = Column(String, nullable=False)  # buy|sell|sip_create|sip_pause|sip_resume|sip_stop
    tradingsymbol = Column(String, nullable=False)
    amount = Column(Float, nullable=True)
    quantity = Column(Float, nullable=True)
    sip_id = Column(String, nullable=True)
    kite_order_id = Column(String, nullable=True)  # order_id or sip_id returned by Kite
    status = Column(String, nullable=False)  # submitted|failed
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class BseSectorCache(Base):
    """Per-symbol BSE metadata cache: sector classification (for stocks not
    covered by the static NSE Nifty 500 sector_map.csv) and the resolved
    numeric BSE scrip_code, which app.bse_client's per-company endpoints
    (sector, ratios, announcements) all need but only NSE-style trading
    symbols are stored elsewhere in this app. Populated lazily by
    scheduler.refresh_bse_sectors() -- one BSE search round-trip per symbol
    to resolve scrip_code, so this cache exists to make that a one-time
    cost, reused by scheduler.refresh_news() for BSE announcements too."""

    __tablename__ = "bse_sector_cache"

    tradingsymbol = Column(String, primary_key=True)
    sector = Column(String, nullable=True)  # may be unresolved even if scrip_code is known
    scrip_code = Column(String, nullable=True)  # may be unresolved even if sector is known (legacy rows)
    fetched_at = Column(DateTime, default=datetime.utcnow)


class NewsSummary(Base):
    """AI-generated summary cache. Only the "default" scope (the News page's
    default no-filter view) is proactively regenerated by the scheduler
    after each news refresh; custom date ranges and per-symbol summaries are
    generated on demand and not persisted here."""

    __tablename__ = "news_summaries"

    id = Column(Integer, primary_key=True)
    scope = Column(String, nullable=False, unique=True)
    summary_text = Column(Text, nullable=False)
    generated_at = Column(DateTime, default=datetime.utcnow)


class AnnouncementSnapshot(Base):
    __tablename__ = "announcement_snapshots"

    id = Column(Integer, primary_key=True)
    tradingsymbol = Column(String, nullable=False)
    subject = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    attachment_url = Column(String, nullable=True)
    broadcast_date = Column(DateTime, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)
