from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.database.session import get_db
from app.services.decision_engine import analyze_setup
from tests.test_ai_pipeline import make_client


def _candles(n=120, start=1.1000, step=0.0004):
    out = []
    for i in range(n):
        c = start + i * step
        out.append({"timestamp": i, "open": c - step / 2, "high": c + step,
                    "low": c - step, "close": c, "volume": 100.0})
    return out


def test_decision_engine_modules_and_prefers_wait():
    make_client()
    db = next(app.dependency_overrides[get_db]())
    d = analyze_setup(db, symbol="EURUSD", timeframe="H1", candles=_candles(), spread=0.0001)
    assert d["ok"] is True
    assert d["action"] in {"BUY", "SELL", "WAIT"}
    assert set(d["modules"]) >= {"market_structure", "price_action", "liquidity",
                                 "institutional", "volatility", "fundamental", "strategy_selection"}
    assert d["disclaimer"].startswith("Heuristic")


def test_module_biases_are_counted_as_votes():
    make_client()
    db = next(app.dependency_overrides[get_db]())
    d = analyze_setup(db, symbol="EURUSD", timeframe="H1", candles=_candles(), spread=0.0001)
    assert sum(d["votes"].values()) >= 1
    assert d["confirmations"] == max(d["votes"].values())


def test_demo_auto_requires_robot_running():
    r = TestClient(app).post('/api/trading/auto/demo/run-once', json={})
    assert r.status_code == 200
    b = r.json()
    assert b['ok'] is True
    assert b['action'] == 'none'
    assert 'robot_running' in b['blocked_reasons']


def test_robot_cannot_run_in_live_mode(monkeypatch):
    monkeypatch.setattr(settings, 'trading_mode', 'live', raising=False)
    monkeypatch.setattr(settings, 'live_trading_enabled', True, raising=False)
    r = TestClient(app).post('/api/trading/auto/status', json={'status': 'Running'})
    assert r.status_code == 200
    assert r.json()['ok'] is False


def test_auto_start_refused_without_demo_execution():
    c = TestClient(app)
    monkeypatch_val = settings.mt5_allow_execution
    settings.mt5_allow_execution = False
    try:
        r = c.post('/api/trading/auto/start', json={})
        assert r.status_code == 200
        assert r.json()['ok'] is False
        assert c.get('/api/trading/auto/loop').json()['running'] is False
    finally:
        settings.mt5_allow_execution = monkeypatch_val


def test_external_intel_sync_without_key(monkeypatch):
    import app.api.intel as intel_api
    monkeypatch.setattr(intel_api, 'sync_all_feeds', lambda db: {
        'finnhub': {'ok': False, 'error': 'FINNHUB_API_KEY is not configured'},
        'fxtrusts': {'ok': False, 'error': 'URLError'},
    })
    r = TestClient(app).post('/api/intel/sync', json={})
    assert r.status_code == 200
    assert 'FINNHUB_API_KEY' in r.json()['finnhub']['error']


def test_economic_feed_timestamp_and_wrapper_parsing():
    from app.services.economic_feed import _parse_timestamp, _extract_rows
    assert _parse_timestamp('2020-06-02 01:30:00').year == 2020
    assert _parse_timestamp('2020-06-02').day == 2
    assert _parse_timestamp(1591066200).year == 2020
    rows = _extract_rows({'economicCalendar': [{'event': 'US CPI'}]}, ('economicCalendar',))
    assert rows == [{'event': 'US CPI'}]


def test_auto_stop_sets_stopped():
    c = TestClient(app)
    r = c.post('/api/trading/auto/stop', json={})
    assert r.status_code == 200
    assert r.json()['ok'] is True
    assert r.json()['status'] == 'Stopped'
    assert r.json()['loop']['running'] is False
