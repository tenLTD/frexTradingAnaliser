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


def test_paper_order_lifecycle_and_idempotency():
    client = make_client()
    seed_candles(client)

    payload = {"symbol":"EURUSD","timeframe":"H1","side":"BUY","quantity":1000,"stop_loss":1.1000,"take_profit":1.1248,"idempotency_key":"k1"}
    r = client.post('/api/trading/paper/orders', json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body['ok'] is True
    assert body['order']['status'] == 'filled'
    assert body['order']['reference_price'] is not None
    assert body['order']['filled_price'] > body['order']['reference_price']
    assert body['order']['fees'] > 0
    assert body['position']['status'] == 'open'
    assert body['position']['entry_price'] == body['order']['filled_price']
    assert body['position']['entry_fee'] > 0
    pos_id = body['position']['id']


    # idempotent retry
    r2 = client.post('/api/trading/paper/orders', json=payload)
    assert r2.status_code == 200
    assert r2.json()['idempotent'] is True
    assert r2.json()['order']['id'] == body['order']['id']

    # close
    c = client.post(f'/api/trading/paper/positions/{pos_id}/close')
    assert c.status_code == 200
    cb = c.json()
    assert cb['position']['status'] == 'closed'
    assert cb['position']['exit_fee'] > 0
    assert cb['trade']['position_id'] == pos_id
    assert cb['trade']['fees'] > 0
    assert abs(cb['trade']['pnl'] - (cb['trade']['gross_pnl'] - cb['trade']['fees'])) < 1e-6


    orders = client.get('/api/trading/orders')
    positions = client.get('/api/trading/positions')
    trades = client.get('/api/trading/trades')
    assert len(orders.json()) == 1
    assert len(positions.json()) == 1
    assert len(trades.json()) == 1
