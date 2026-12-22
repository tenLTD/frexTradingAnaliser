from fastapi.testclient import TestClient
from app.main import app as fastapi_app
from app.services.mt5_adapter import MT5Adapter


def make_client():
    return TestClient(fastapi_app)


class DemoConfig:
    trading_mode = "paper"
    mt5_enabled = False
    mt5_allow_execution = False
    mt5_login = None
    mt5_password = "secret-should-never-leak"
    mt5_server = None
    mt5_terminal_path = None


def test_mt5_status_is_safe_without_credentials():
    client = make_client()
    r = client.get('/api/mt5/status')
    assert r.status_code == 200
    body = r.json()
    assert body['connected'] is False
    assert 'password' not in str(body).lower()


def test_mt5_connect_never_leaks_password():
    adapter = MT5Adapter(DemoConfig())
    result = adapter.connect()
    assert result['ok'] is False
    assert 'secret-should-never-leak' not in str(result)


def test_mt5_execution_blocked_until_demo_allowed():
    cfg = DemoConfig()
    cfg.mt5_allow_execution = True
    assert MT5Adapter(cfg).place_order({})['ok'] is False
    cfg.trading_mode = 'live'
    assert MT5Adapter(cfg).place_order({})['ok'] is False


def test_mt5_import_without_connection_is_safe():
    client = make_client()
    r = client.post('/api/mt5/import?symbol=EURUSD&timeframe=H1&count=5')
    assert r.status_code == 200
    assert r.json()['ok'] is False
