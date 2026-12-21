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


def test_technical_analysis_insufficient_data():
    client = make_client()
    r = client.get("/api/analysis/technical", params={"symbol": "EURUSD", "timeframe": "H1"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "insufficient_data"


def test_technical_analysis_with_imported_candles():
    client = make_client()
    # 40 hourly candles across two days (valid hours)
    lines = ["timestamp,open,high,low,close,volume"]
    price = 1.1000
    for i in range(40):
        day = 1 + (i // 24)
        hour = i % 24
        o = price
        c = price + (0.0003 if i % 2 == 0 else -0.0001)
        h = max(o, c) + 0.0002
        l = min(o, c) - 0.0002
        lines.append(f"2026-01-{day:02d}T{hour:02d}:00:00Z,{o:.5f},{h:.5f},{l:.5f},{c:.5f},100")
        price = c
    payload = {"instrument_symbol": "EURUSD", "timeframe": "H1", "csv_text": "\n".join(lines), "source": "test"}
    imp = client.post("/api/data/candles/import", json=payload)
    assert imp.status_code == 200

    r = client.get("/api/analysis/technical", params={"symbol": "EURUSD", "timeframe": "H1"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["trend"] in {"bullish", "bearish", "mixed", "unknown"}
    assert "rsi_14" in body["indicators"]


def test_instrument_context():
    client = make_client()
    r = client.get("/api/analysis/context", params={"symbol": "EURUSD"})
    assert r.status_code == 200
    body = r.json()
    assert body["base_currency"]["code"] == "EUR"
    assert body["quote_currency"]["code"] == "USD"
    assert "Eurozone" in body["relevant_countries_regions"]
    assert len(body.get('country_profiles', [])) >= 2

