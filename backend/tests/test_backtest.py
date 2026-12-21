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


def seed_trending_candles(client: TestClient, count: int = 90):
    lines = ["timestamp,open,high,low,close,volume"]
    price = 1.1000
    for i in range(count):
        day = 1 + (i // 24)
        hour = i % 24
        o = price
        c = price + 0.0005
        h = c + 0.0001
        low = o - 0.0001
        lines.append(f"2026-02-{day:02d}T{hour:02d}:00:00Z,{o:.5f},{h:.5f},{low:.5f},{c:.5f},100")
        price = c
    r = client.post("/api/data/candles/import", json={
        "instrument_symbol": "EURUSD",
        "timeframe": "H1",
        "csv_text": "\n".join(lines),
        "source": "test",
    })
    assert r.status_code == 200


def test_backtest_runs_on_stored_candles():
    client = make_client()
    seed_trending_candles(client)

    r = client.post("/api/trading/backtest", json={
        "symbol": "EURUSD",
        "timeframe": "H1",
        "limit": 90,
        "initial_equity": 10000.0,
        "risk_per_trade_pct": 1.0,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["symbol"] == "EURUSD"
    assert body["timeframe"] == "H1"
    assert body["candles_used"] == 90
    assert body["trades_count"] >= 0
    assert len(body["equity_curve"]) >= 1
    assert body["assumptions"]["risk_per_trade_pct"] == 1.0
    if body["trades_count"] > 0:
        trade = body["trades"][0]
        assert trade["entry_index"] < trade["exit_index"]
        assert trade["exit_reason"] in {"stop_loss", "take_profit", "end_of_data"}
        assert abs(trade["pnl"] - (trade["gross_pnl"] - trade["fees"])) < 1e-6


def test_backtest_requires_stored_data():
    client = make_client()
    r = client.post("/api/trading/backtest", json={"symbol": "EURUSD", "timeframe": "H1"})
    assert r.status_code == 400


def test_walk_forward_uses_out_of_sample_folds():
    client = make_client()
    seed_trending_candles(client, count=150)

    r = client.post("/api/trading/backtest/walk-forward", json={
        "symbol": "EURUSD",
        "timeframe": "H1",
        "limit": 150,
        "initial_equity": 10000.0,
        "risk_per_trade_pct": 1.0,
        "train_window": 60,
        "test_window": 30,
        "max_folds": 2,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["symbol"] == "EURUSD"
    assert len(body["folds"]) >= 2
    assert body["assumptions"]["out_of_sample_only"] is True
    assert body["trades_count"] >= 0
    assert body["parameter_grid"]
    for fold in body["folds"]:
        assert fold["train_end"] == fold["test_start"]
        assert fold["test_start"] > fold["train_start"]
        assert fold["selected_params"]["target_atr_multiple"] > fold["selected_params"]["stop_atr_multiple"]
        assert fold["candidates"]


def test_walk_forward_requires_enough_data():
    client = make_client()
    seed_trending_candles(client)
    r = client.post("/api/trading/backtest/walk-forward", json={
        "symbol": "EURUSD",
        "timeframe": "H1",
        "limit": 90,
        "train_window": 120,
        "test_window": 60,
    })
    assert r.status_code == 400
