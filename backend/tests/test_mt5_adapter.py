from fastapi.testclient import TestClient
from app.main import app as fastapi_app
from app.services import mt5_adapter as mt5_adapter_module
from app.services.mt5_adapter import MT5Adapter
from app.services.mt5_reconcile import monitor_mt5, reconcile_mt5_positions
from app.services.mt5_validation import demo_validation_gates
from app.database.session import Base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import models


def make_client():
    return TestClient(fastapi_app)


class DemoConfig:
    trading_mode = "paper"
    mt5_enabled = False
    mt5_allow_execution = False
    mt5_login = 5060714960
    mt5_password = "secret-should-never-leak"
    mt5_server = "MetaQuotes-Demo"
    mt5_terminal_path = None
    live_trading_enabled = False
    automation_enabled = False
    risk_per_trade_pct = 2.0
    max_open_positions = 5
    max_daily_loss_pct = 4.0
    max_trades_per_day = 5
    require_stop_loss_take_profit = True
    target_risk_reward = 3.0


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


class FakeResult:
    retcode = 0
    order = 9001
    deal = 7001
    comment = 'Done'


class FakeTick:
    ask = 1.07000
    bid = 1.06980


class FakeAccount:
    login = 5060714960
    server = 'MetaQuotes-Demo'
    currency = 'EUR'
    balance = 100000.0
    equity = 100000.0
    margin = 0.0
    margin_free = 100000.0
    leverage = 100
    trade_mode = 0


class FakeMT5:
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 4
    ORDER_FILLING_FOK = 2
    ORDER_FILLING_RETURN = 1
    TRADE_RETCODE_DONE = 10009
    POSITION_TYPE_BUY = 0
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_LIVE = 1
    ACCOUNT_TRADE_MODE_CONTEST = 2

    def initialize(self, **kwargs):
        return True

    def shutdown(self):
        return True

    def last_error(self):
        return (0, 'OK')

    def account_info(self):
        return FakeAccount()

    def positions_get(self, ticket=None):
        return ()

    def symbol_info_tick(self, symbol):
        return FakeTick()

    def order_check(self, request):
        return FakeResult()

    def order_send(self, request):
        sent = FakeResult()
        sent.retcode = self.TRADE_RETCODE_DONE
        return sent


def test_demo_order_blocked_by_default(monkeypatch):
    monkeypatch.setattr(mt5_adapter_module, '_mt5_module', lambda: FakeMT5())
    cfg = DemoConfig()
    cfg.trading_mode = 'demo'
    result = MT5Adapter(cfg).place_demo_order('EURUSD', 'BUY', 0.01, 1.06900, 1.07300)
    assert result['ok'] is False
    assert 'MT5_ALLOW_EXECUTION=true' in result['error']


def test_demo_order_requires_demo_server(monkeypatch):
    class LiveServerMT5(FakeMT5):
        def account_info(self):
            account = FakeAccount()
            account.server = 'Broker-Live'
            account.trade_mode = self.ACCOUNT_TRADE_MODE_LIVE
            return account

    monkeypatch.setattr(mt5_adapter_module, '_mt5_module', lambda: LiveServerMT5())
    cfg = DemoConfig()
    cfg.trading_mode = 'demo'
    cfg.mt5_enabled = True
    cfg.mt5_allow_execution = True
    result = MT5Adapter(cfg).place_demo_order('EURUSD', 'BUY', 0.01, 1.06900, 1.07310)
    assert result['ok'] is False
    assert 'demo server' in result['error']


def test_demo_order_allowed_on_broker_demo_server_via_trade_mode(monkeypatch):
    class BrokerDemoMT5(FakeMT5):
        def account_info(self):
            account = FakeAccount()
            account.server = 'XMGlobal-MT5 6'
            account.trade_mode = self.ACCOUNT_TRADE_MODE_DEMO
            return account

    monkeypatch.setattr(mt5_adapter_module, '_mt5_module', lambda: BrokerDemoMT5())
    cfg = DemoConfig()
    cfg.trading_mode = 'demo'
    cfg.mt5_allow_execution = True
    cfg.mt5_enabled = True
    adapter = MT5Adapter(cfg)
    assert adapter.status()['account']['trade_mode'] == 'demo'
    result = adapter.place_demo_order('EURUSD', 'BUY', 0.01, 1.06900, 1.07310)
    assert result['ok'] is True


def test_demo_order_allowed_with_valid_risk(monkeypatch):
    monkeypatch.setattr(mt5_adapter_module, '_mt5_module', lambda: FakeMT5())
    cfg = DemoConfig()
    cfg.trading_mode = 'demo'
    cfg.mt5_allow_execution = True
    cfg.mt5_enabled = True
    result = MT5Adapter(cfg).place_demo_order('EURUSD', 'BUY', 0.01, 1.06900, 1.07310)
    assert result['ok'] is True
    assert result['order'] == 9001


def test_demo_order_falls_back_when_ioc_unsupported(monkeypatch):
    class FokOnlyMT5(FakeMT5):
        def order_check(self, request):
            check = FakeResult()
            if request['type_filling'] == self.ORDER_FILLING_IOC:
                check.retcode = 10030
                check.comment = 'Unsupported filling mode'
            return check

    monkeypatch.setattr(mt5_adapter_module, '_mt5_module', lambda: FokOnlyMT5())
    cfg = DemoConfig()
    cfg.trading_mode = 'demo'
    cfg.mt5_allow_execution = True
    cfg.mt5_enabled = True
    result = MT5Adapter(cfg).place_demo_order('EURUSD', 'BUY', 0.01, 1.06900, 1.07310)
    assert result['ok'] is True


def test_reconcile_detects_untracked_and_missing():
    engine = create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(models.Order(symbol='EURUSD', timeframe='tick', side='BUY', quantity=0.01,
                        status='filled', mode='demo', broker='mt5_demo', reason='mt5_demo ticket=111 deal=1', is_simulated=False))
    db.add(models.AuditLog(component='mt5', action='demo_position_closed', message='closed', details_json='{"ticket": 222}'))
    db.commit()
    result = reconcile_mt5_positions(db, [{'ticket': 333}])
    assert result['consistent'] is False
    assert result['untracked_in_db'] == ['333']
    assert result['missing_in_mt5'] == ['111']
    db.close()


def test_monitor_flags_missing_stops_and_loss():
    status = {'connected': True, 'account': {'equity': 1000.0}}
    positions = {'ok': True, 'positions': [{'ticket': 9, 'sl': 0, 'tp': 0, 'profit': -60.0}]}
    recon = {'consistent': True}
    result = monitor_mt5(None, status, positions, recon, max_daily_loss_pct=4.0,
                         max_open_positions=5, require_stops=True, emergency_stop=False)
    assert result['should_stop'] is True
    assert any('without SL/TP' in a for a in result['alerts'])
    assert any('Floating loss' in a for a in result['alerts'])


def test_monitor_endpoint_when_mt5_unavailable():
    from fastapi.testclient import TestClient
    from app.main import app
    response = TestClient(app).post('/api/mt5/monitor')
    assert response.status_code == 200
    body = response.json()
    assert body['ok'] is True
    assert body['should_stop'] is True
    assert any('MT5 not connected' in a for a in body['alerts'])


def test_validation_gates_block_on_unsafe_state():
    status = {'connected': True, 'mode': 'demo', 'execution_allowed': True,
              'account': {'server': 'MetaQuotes-Demo'}}
    recon = {'consistent': True, 'untracked_in_db': [], 'missing_in_mt5': []}
    mon = {'should_stop': False, 'alerts': []}
    result = demo_validation_gates(status, recon, mon, live_trading_enabled=False,
                                   automation_enabled=False, max_daily_loss_pct=4.0,
                                   target_risk_reward=3.0, max_open_positions=5,
                                   require_stops=True, candle_count=500, ai_model_validated=False)
    assert result['ready_for_live'] is False
    assert 'execution_locked' in result['blocked_reasons']
    assert 'ai_model_validated' in result['blocked_reasons']


def test_validation_gates_allow_broker_demo_server_via_trade_mode():
    status = {'connected': True, 'mode': 'demo', 'execution_allowed': False,
              'account': {'server': 'XMGlobal-MT5 6', 'trade_mode': 'demo'}}
    recon = {'consistent': True, 'untracked_in_db': [], 'missing_in_mt5': []}
    mon = {'should_stop': False, 'alerts': []}
    result = demo_validation_gates(status, recon, mon, live_trading_enabled=False,
                                   automation_enabled=False, max_daily_loss_pct=4.0,
                                   target_risk_reward=3.0, max_open_positions=5,
                                   require_stops=True, candle_count=500, ai_model_validated=False)
    demo_gate = next(g for g in result['gates'] if g['key'] == 'demo_server_only')
    assert demo_gate['passed'] is True
    assert 'demo_server_only' not in result['blocked_reasons']
    assert 'ai_model_validated' in result['blocked_reasons']


def test_validation_endpoint_returns_gates():
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).get('/api/mt5/validation')
    assert r.status_code == 200
    body = r.json()
    assert body['ok'] is True
    assert isinstance(body['gates'], list)
    assert body['ready_for_live'] is False
