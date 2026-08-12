from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:///./data/app.db"
    encryption_key: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    session_ttl_minutes: int = 60 * 12
    # Used instead of session_ttl_minutes when "keep me signed in" is ticked
    # at login. Only ever extends this app's own session cookie -- the user's
    # password is never stored anywhere to make this work.
    remember_me_ttl_minutes: int = 60 * 24 * 30
    # Keep True in production (served over HTTPS behind a reverse proxy). Only
    # set COOKIE_SECURE=false for local http://localhost development/tests.
    cookie_secure: bool = True

    # Public URL this app is served at -- used to build the Kite login
    # redirect target AND the email verification link.
    app_base_url: str = "http://localhost:8000"

    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_address: str = "no-reply@example.com"
    smtp_use_tls: bool = True

    refresh_interval_minutes: int = 5
    historical_refresh_hour_ist: int = 16  # once/day, after market close
    news_refresh_interval_minutes: int = 30
    historical_lookback_days: int = 280  # comfortably covers 200 trading days
    bse_sector_refresh_hour_ist: int = 17  # once/day -- sectors rarely change

    # AI news summaries are disabled (endpoints return a clear "not
    # configured" message) unless this is set to a real Anthropic API key.
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-4-5-20251001"


settings = Settings()
