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


def test_ingest_event_and_news():
    client = make_client()
    e = client.post('/api/intel/events', json={
        'source':'manual','country':'United States','currency':'USD','title':'CPI','category':'inflation',
        'impact':'high','timestamp':'2026-01-10T13:30:00Z','actual':'3.0%','forecast':'2.9%','previous':'3.1%'
    })
    assert e.status_code == 200
    n = client.post('/api/intel/news', json={
        'source':'manual','headline':'Fed holds rates steady','url':None,'country':'United States','currency':'USD',
        'sentiment':'neutral','published_at':'2026-01-10T14:00:00Z','summary':'Test summary'
    })
    assert n.status_code == 200
    ev = client.get('/api/data/events')
    nw = client.get('/api/data/news')
    assert ev.status_code == 200 and len(ev.json()) == 1
    assert nw.status_code == 200 and len(nw.json()) == 1

    ov = client.get('/api/intel/overview', params={'symbol':'EURUSD'})
    assert ov.status_code == 200
    body = ov.json()
    assert body['events'][0]['relevance']['is_relevant'] is True
    assert body['events'][0]['analysis']['direction'] == 'above_forecast'

