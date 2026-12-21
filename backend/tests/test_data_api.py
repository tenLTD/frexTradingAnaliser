from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app as fastapi_app
from app.database.session import Base, get_db
import app.database.models  # noqa: F401


def make_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db
    return TestClient(fastapi_app)


def test_health_endpoint():
    client = make_client()
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["trading"]["mode"] == "paper"
    assert body["trading"]["live_trading_enabled"] is False
    assert "services" in body
    assert "market_data" in body["services"]


def test_data_sources_and_instruments_seeded():
    client = make_client()
    r = client.get("/api/data/sources")
    assert r.status_code == 200
    names = {s["name"] for s in r.json()}
    assert {"market_data", "economic_data", "economic_calendar", "news"}.issubset(names)

    r2 = client.get("/api/data/instruments")
    assert r2.status_code == 200
    symbols = {i["symbol"] for i in r2.json()}
    assert "EURUSD" in symbols


def test_candle_ingest_validation():
    client = make_client()
    bad = {
        "instrument_symbol": "EURUSD",
        "timeframe": "H1",
        "timestamp": "2026-01-01T00:00:00Z",
        "open": 1.1,
        "high": 1.0,
        "low": 1.2,
        "close": 1.05,
        "source": "manual_import",
        "is_simulated": False,
    }
    r = client.post("/api/data/candles", json=bad)
    assert r.status_code == 400


def test_csv_import_and_read_candles():
    client = make_client()
    csv_text = """timestamp,open,high,low,close,volume
2026-01-01T00:00:00Z,1.1000,1.1010,1.0990,1.1005,100
2026-01-01T01:00:00Z,1.1005,1.1020,1.1000,1.1015,120
2026-01-01T01:00:00Z,1.1005,1.1020,1.1000,1.1015,120
"""
    r = client.post("/api/data/candles/import", json={
        "instrument_symbol": "EURUSD",
        "timeframe": "H1",
        "csv_text": csv_text,
        "source": "csv_import_test"
    })
    assert r.status_code == 200
    body = r.json()
    assert body["imported"] == 2
    assert body["skipped_duplicates"] == 1

    g = client.get("/api/data/candles", params={"symbol": "EURUSD", "timeframe": "H1"})
    assert g.status_code == 200
    rows = g.json()
    assert len(rows) == 2
    assert rows[0]["is_simulated"] is False

    s = client.get("/api/data/instruments/EURUSD/summary", params={"timeframe": "H1"})
    assert s.status_code == 200
    summary = s.json()
    assert summary["candle_count"] == 2
    assert summary["data_status"] == "historical_available"
    assert summary["is_stale"] is True


def test_source_check_endpoint():
    client = make_client()
    r = client.post("/api/data/sources/check")
    assert r.status_code == 200
    rows = r.json()
    by_name = {x["name"]: x for x in rows}
    assert by_name["historical_data"]["status"] == "ready_for_import"
    assert by_name["market_data"]["status"] == "not_configured"
    assert by_name["news"]["status"] == "not_configured"

