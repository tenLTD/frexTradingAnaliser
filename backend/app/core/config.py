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

