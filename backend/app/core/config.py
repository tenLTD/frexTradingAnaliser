from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict



class Settings(BaseSettings):
    app_name: str = "Personal AI Trading System"
    app_env: str = "local"
    debug: bool = True
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"

    secret_key: str = "change-this-local-dev-secret"
    access_token_expire_minutes: int = 60

    database_url: str = "sqlite:///./data/local/app.db"

    trading_mode: str = "paper"  # paper | demo | live
    live_trading_enabled: bool = False
    automation_enabled: bool = False
    paper_starting_balance: float = 10000.0
    paper_spread_bps: float = 1.0
    paper_slippage_bps: float = 0.2
    paper_commission_bps: float = 0.5
    paper_max_leverage: float = 1.0

    # Risk defaults (enforced independently of AI). Do not relax without explicit approval/testing.
    risk_per_trade_pct: float = 2.0
    target_risk_reward: float = 3.0
    max_trades_per_day: int = 5
    max_daily_loss_pct: float = 4.0
    max_open_positions: int = 5
    require_stop_loss_take_profit: bool = True

    mt5_enabled: bool = False
    mt5_login: int | None = None
    mt5_password: str | None = Field(default=None, repr=False)
    mt5_server: str | None = None
    mt5_terminal_path: str | None = None
    mt5_allow_execution: bool = False
    live_owner_approved: bool = False
    live_max_notional_usd: float = 2000.0
    demo_min_confirmations: int = 2
    live_min_confirmations: int = 3
    demo_loop_interval_seconds: int = 60
    finnhub_api_key: str = ""
    fxtrusts_calendar_url: str = "https://fxtrusts.com/api/v1/economic-calendar?limit=50"
    fxtrusts_news_url: str = ""
    fxmacrodata_url: str = ""
    waypointquant_url: str = ""
    ecb_data_url: str = ""
    fxcal_url: str = ""
    economic_sync_interval_seconds: int = 1800

    dashboard_username: str | None = None
    dashboard_password: str | None = Field(default=None, repr=False)

    cors_origins: str = "http://localhost:5173"


    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg2://", 1)
        if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
            return url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url


settings = Settings()

