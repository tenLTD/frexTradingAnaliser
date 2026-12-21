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


def test_trading_summary_empty():
    client = make_client()
    r = client.get('/api/trading/summary')
    assert r.status_code == 200
    b = r.json()
    assert b['mode'] == 'paper'
    assert b['is_simulated'] is True
    assert b['trades_count'] == 0
    assert b['equity_curve'][0]['equity'] == b['starting_balance']
    assert b['cost_model']['spread_bps'] >= 0
    assert b['max_drawdown_pct'] == 0

