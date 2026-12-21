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


def test_load_bundled_sample_dataset():
    client = make_client()
    r = client.post('/api/data/samples/load?key=EURUSD_H1')
    assert r.status_code == 200
    body = r.json()
    assert body['ok'] is True
    assert body['imported'] > 100
    candles = client.get('/api/data/candles', params={'symbol':'EURUSD','timeframe':'H1','limit':5})
    assert candles.status_code == 200
    assert len(candles.json()) == 5
