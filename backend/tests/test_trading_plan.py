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


def test_plan_endpoint_returns_risk_block_for_stale_data():
    client = make_client()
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
    imp = client.post("/api/data/candles/import", json={"instrument_symbol":"EURUSD","timeframe":"H1","csv_text":"\n".join(lines),"source":"test"})
    assert imp.status_code == 200
    r = client.get('/api/trading/plan', params={'symbol':'EURUSD','timeframe':'H1'})
    assert r.status_code == 200
    body = r.json()
    assert 'risk' in body and 'plan' in body
    assert body['risk']['approved'] is False
    assert any(('stale' in reason.lower() or 'paper mode only' in reason.lower()) for reason in body['risk']['reasons'])

