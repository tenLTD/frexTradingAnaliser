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


def seed_candles(client: TestClient):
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
    r = client.post("/api/data/candles/import", json={"instrument_symbol":"EURUSD","timeframe":"H1","csv_text":"\n".join(lines),"source":"test"})
    assert r.status_code == 200


def test_emergency_stop_blocks_new_paper_orders():
    client = make_client()
    seed_candles(client)
    on = client.post('/api/system/emergency-stop', json={'enabled': True, 'note': 'test'})
    assert on.status_code == 200
    assert on.json()['enabled'] is True

    r = client.post('/api/trading/paper/orders', json={"symbol":"EURUSD","timeframe":"H1","side":"BUY","quantity":1000,"stop_loss":1.0,"take_profit":1.3})
    assert r.status_code == 400
    body = r.json()
    reasons = body.get('detail', {}).get('reasons', [])
    assert any('Emergency stop' in x for x in reasons)

    off = client.post('/api/system/emergency-stop', json={'enabled': False})
    assert off.status_code == 200
    assert off.json()['enabled'] is False
