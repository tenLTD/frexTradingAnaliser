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


def seed_candles(client: TestClient, symbol="EURUSD"):
    lines = ["timestamp,open,high,low,close,volume"]
    price = 1.1000
    for i in range(60):
        day = 1 + (i // 24)
        hour = i % 24
        o = price
        c = price + (0.0004 if i % 3 != 0 else -0.0001)
        h = max(o, c) + 0.0002
        l = min(o, c) - 0.0002
        lines.append(f"2026-01-{day:02d}T{hour:02d}:00:00Z,{o:.5f},{h:.5f},{l:.5f},{c:.5f},100")
        price = c
    r = client.post("/api/data/candles/import", json={"instrument_symbol":symbol,"timeframe":"H1","csv_text":"\n".join(lines),"source":"test"})
    assert r.status_code == 200


def test_end_to_end_paper_workflow():
    client = make_client()

    # health/start
    h = client.get('/api/health')
    assert h.status_code == 200
    assert h.json()['trading']['mode'] == 'paper'

    # load market info
    instruments = client.get('/api/data/instruments')
    assert instruments.status_code == 200
    assert any(i['symbol'] == 'EURUSD' for i in instruments.json())
    seed_candles(client)
    summary = client.get('/api/data/instruments/EURUSD/summary?timeframe=H1')
    assert summary.status_code == 200
    assert summary.json()['candle_count'] >= 50

    # AI/analysis
    analysis = client.get('/api/analysis/technical?symbol=EURUSD&timeframe=H1')
    assert analysis.status_code == 200
    assert analysis.json()['status'] == 'ok'

    # plan + risk
    plan = client.get('/api/trading/plan?symbol=EURUSD&timeframe=H1')
    assert plan.status_code == 200
    pb = plan.json()
    assert 'risk' in pb and 'plan' in pb

    # execute eligible paper trade (manual controlled order to ensure deterministic risk pass)
    order = client.post('/api/trading/paper/orders', json={
        'symbol':'EURUSD','timeframe':'H1','side':'BUY','quantity':1000,
        'stop_loss':1.0,'take_profit':1.5,'idempotency_key':'e2e-1'
    })
    assert order.status_code == 200
    ob = order.json()
    pos_id = ob['position']['id']
    assert ob['position']['status'] == 'open'

    # monitor (no trigger expected) then close
    mon = client.post('/api/trading/paper/monitor')
    assert mon.status_code == 200
    close = client.post(f'/api/trading/paper/positions/{pos_id}/close')
    assert close.status_code == 200
    assert close.json()['position']['status'] == 'closed'

    # verify history and performance
    trades = client.get('/api/trading/trades')
    positions = client.get('/api/trading/positions')
    perf = client.get('/api/trading/summary')
    assert trades.status_code == 200 and len(trades.json()) >= 1
    assert any(p['id'] == pos_id and p['status'] == 'closed' for p in positions.json())
    assert perf.status_code == 200
    assert perf.json()['trades_count'] >= 1
    assert perf.json()['is_simulated'] is True
