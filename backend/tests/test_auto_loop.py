from fastapi.testclient import TestClient
from app.main import app
from app.services.mt5_adapter import MT5Adapter
from tests.test_mt5_adapter import DemoConfig


def test_auto_run_once_is_dry_run_and_blocked_by_default():
    r = TestClient(app).post('/api/trading/auto/run-once', json={})
    assert r.status_code == 200
    b = r.json()
    assert b['ok'] is True
    assert b['dry_run'] is True
    assert b['ready'] is False
    assert b['action'] == 'none'
    assert 'validated_model' in b['blocked_reasons']
    assert 'live_mode' in b['blocked_reasons']
    assert 'owner_approved' in b['blocked_reasons']


def test_live_order_blocked_without_live_mode():
    cfg = DemoConfig()
    cfg.live_trading_enabled = True
    cfg.automation_enabled = True
    cfg.live_owner_approved = True
    result = MT5Adapter(cfg).place_live_order('EURUSD', 'BUY', 0.01, 1.06, 1.08)
    assert result['ok'] is False
    assert 'TRADING_MODE=live' in result['error']


def test_live_order_blocked_without_owner_approval():
    cfg = DemoConfig()
    cfg.trading_mode = 'live'
    cfg.live_trading_enabled = True
    cfg.automation_enabled = True
    cfg.live_owner_approved = False
    result = MT5Adapter(cfg).place_live_order('EURUSD', 'BUY', 0.01, 1.06, 1.08)
    assert result['ok'] is False
    assert 'LIVE_OWNER_APPROVED=true' in result['error']
