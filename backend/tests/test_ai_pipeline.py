from datetime import datetime, timedelta, timezone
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


def seed_candles(client):
    lines = ["timestamp,open,high,low,close,volume"]
    price = 1.1000
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(260):
        ts = start + timedelta(hours=i)
        o = price
        c = price + (0.0004 if i % 2 == 0 else -0.0002)
        h = max(o, c) + 0.0002
        l = min(o, c) - 0.0002
        lines.append(f"{ts.strftime('%Y-%m-%dT%H:%M:%SZ')},{o:.5f},{h:.5f},{l:.5f},{c:.5f},100")
        price = c
    r = client.post("/api/data/candles/import", json={"instrument_symbol":"EURUSD","timeframe":"H1","csv_text":"\n".join(lines),"source":"test"})
    assert r.status_code == 200


def test_train_baseline_model_endpoint():
    client = make_client()
    seed_candles(client)
    r = client.post('/api/ai/train', json={'symbol':'EURUSD','timeframe':'H1','limit':160})
    assert r.status_code == 200
    b = r.json()
    assert b['ok'] is True
    assert b['status'] == 'trained'
    assert 'metrics' in b and 'test' in b['metrics']

    m = client.get('/api/ai/models')
    assert m.status_code == 200
    assert len(m.json()) >= 1

    v = client.post(f"/api/ai/models/{b['model_version_id']}/validate")
    assert v.status_code == 200
    assert v.json()['ok'] is True
    assert isinstance(v.json()['passed'], bool)
    assert 'walk_forward_consistent_net_of_cost' in v.json()['checks']


def test_walk_forward_endpoint_reports_cost_aware_folds():
    client = make_client()
    seed_candles(client)
    r = client.post('/api/ai/walk-forward', json={
        'symbol': 'EURUSD', 'timeframe': 'H1', 'limit': 260,
        'train_window': 60, 'test_window': 30, 'max_folds': 2,
    })
    assert r.status_code == 200
    b = r.json()
    assert b['ok'] is True
    assert b['cost_bps_per_flip'] > 0
    assert 1 <= len(b['folds']) <= 2
    assert isinstance(b['consistent'], bool)
    assert 'net_return_pct' in b['folds'][0]

