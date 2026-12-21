from datetime import datetime
from pydantic import BaseModel, Field


class DataSourceOut(BaseModel):
    name: str
    category: str
    provider: str
    status: str
    enabled: bool
    config_note: str | None = None
    last_checked_at: datetime | None = None
    last_error: str | None = None
    configured: bool = False
    auth_required: bool = False
    auth_env_vars: list[str] = []
    rate_limit_note: str | None = None
    licensing_note: str | None = None
    docs_url: str | None = None

    class Config:
        from_attributes = True


class InstrumentCreate(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    name: str = Field(min_length=2, max_length=100)
    asset_class: str = "forex"
    base_currency: str | None = Field(default=None, max_length=10)
    quote_currency: str | None = Field(default=None, max_length=10)


class InstrumentOut(InstrumentCreate):
    enabled: bool
    data_status: str

    class Config:
        from_attributes = True


class CandleIn(BaseModel):
    instrument_symbol: str
    timeframe: str = Field(pattern=r'^(M1|M5|M15|M30|H1|H4|D1|W1)$')
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None
    source: str = "manual_import"
    is_simulated: bool = False


class CandleOut(CandleIn):
    id: int

    class Config:
        from_attributes = True


class CandleImportRequest(BaseModel):
    instrument_symbol: str
    timeframe: str = Field(pattern=r'^(M1|M5|M15|M30|H1|H4|D1|W1)$')
    csv_text: str = Field(min_length=10, description="CSV with headers: timestamp,open,high,low,close[,volume]")
    source: str = "csv_import"


class CandleImportResult(BaseModel):
    imported: int
    skipped_duplicates: int
    rejected: int
    errors: list[str]
    instrument_symbol: str
    timeframe: str


class InstrumentDataSummary(BaseModel):
    symbol: str
    timeframe: str
    candle_count: int
    latest_timestamp: datetime | None = None
    oldest_timestamp: datetime | None = None
    data_status: str
    is_stale: bool
    freshness_note: str


class EconomicEventOut(BaseModel):
    id: int
    source: str
    country: str
    currency: str | None
    title: str
    category: str
    impact: str
    timestamp: datetime
    actual: str | None
    forecast: str | None
    previous: str | None

    class Config:
        from_attributes = True


class NewsItemOut(BaseModel):
    id: int
    source: str
    headline: str
    url: str | None
    country: str | None
    currency: str | None
    sentiment: str
    published_at: datetime
    summary: str | None

    class Config:
        from_attributes = True
from datetime import datetime
from pydantic import BaseModel, Field


class EconomicEventIn(BaseModel):
    source: str = Field(min_length=2, max_length=100)
    country: str = Field(min_length=2, max_length=80)
    currency: str | None = Field(default=None, max_length=10)
    title: str = Field(min_length=2, max_length=255)
    category: str = Field(default="economic", max_length=80)
    impact: str = Field(default="unknown", pattern=r'^(low|medium|high|unknown)$')
    timestamp: datetime
    actual: str | None = Field(default=None, max_length=50)
    forecast: str | None = Field(default=None, max_length=50)
    previous: str | None = Field(default=None, max_length=50)


class NewsItemIn(BaseModel):
    source: str = Field(min_length=2, max_length=100)
    headline: str = Field(min_length=2, max_length=500)
    url: str | None = Field(default=None, max_length=1000)
    country: str | None = Field(default=None, max_length=80)
    currency: str | None = Field(default=None, max_length=10)
    sentiment: str = Field(default="unknown", pattern=r'^(positive|negative|neutral|unknown)$')
    published_at: datetime
    summary: str | None = None
