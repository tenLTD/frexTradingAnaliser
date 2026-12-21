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


def seed(client, rows):
    lines = ["timestamp,open,high,low,close,volume"] + rows
    r = client.post("/api/data/candles/import", json={"instrument_symbol":"EURUSD","timeframe":"H1","csv_text":"\n".join(lines),"source":"test"})
    assert r.status_code == 200


def test_monitor_closes_on_stop_loss():
    client = make_client()
    # seed base candles
    base = []
    price = 1.1000
    for i in range(40):
        o=price; c=price+0.0001; h=c+0.0001; l=o-0.0001
        base.append(f"2026-01-{1+i//24:02d}T{i%24:02d}:00:00Z,{o:.5f},{h:.5f},{l:.5f},{c:.5f},100")
        price=c
    seed(client, base)

    r = client.post('/api/trading/paper/orders', json={"symbol":"EURUSD","timeframe":"H1","side":"BUY","quantity":1000,"stop_loss":1.1000,"take_profit":1.2000,"idempotency_key":"m1"})
    assert r.status_code == 200
    pos_id = r.json()["position"]["id"]

    # add candle that hits stop
    seed(client, ["2026-01-03T16:00:00Z,1.1010,1.1012,1.0995,1.1005,100"])
    m = client.post('/api/trading/paper/monitor')
    assert m.status_code == 200
    body = m.json()
    assert body["closed_count"] == 1
    assert body["closed"][0]["position_id"] == pos_id
    assert body["closed"][0]["reason"] == "stop_loss_hit"

    positions = client.get('/api/trading/positions?status=closed').json()
    assert any(p["id"] == pos_id for p in positions)
