from app.services.risk_engine import evaluate_trade_risk


def test_risk_blocks_daily_loss_and_drawdown_limits():
    d = evaluate_trade_risk(
        trading_mode='paper', live_trading_enabled=False, automation_enabled=False, data_is_stale=True,
        account_equity=10000, available_margin=10000, risk_per_trade_pct=2.0,
        entry_price=1.1, stop_loss=1.09, take_profit=1.13, direction='BUY',
        max_open_positions=5, open_positions_count=0, max_daily_loss_pct=4.0, daily_loss_pct=4.0,
        quantity=1000, max_leverage=1.0, emergency_stop=False,
        max_trades_per_day=5, trades_opened_today=0, target_risk_reward=3.0,
    )
    assert d.approved is False
    assert any('Daily loss limit' in r for r in d.reasons)


def test_risk_blocks_invalid_stale_demo_and_exposure():
    d = evaluate_trade_risk(
        trading_mode='demo', live_trading_enabled=False, automation_enabled=False, data_is_stale=True,
        account_equity=1000, available_margin=1000, risk_per_trade_pct=2.0,
        entry_price=1.1, stop_loss=1.09, take_profit=1.13, direction='BUY',
        quantity=5000, max_leverage=1.0,
        max_trades_per_day=5, trades_opened_today=0, target_risk_reward=3.0,
    )
    assert d.approved is False
    assert any('stale' in r.lower() for r in d.reasons)
    assert any('leverage' in r.lower() for r in d.reasons)


def test_risk_blocks_trade_count_and_rr():
    d = evaluate_trade_risk(
        trading_mode='paper', live_trading_enabled=False, automation_enabled=False, data_is_stale=True,
        account_equity=10000, available_margin=10000, risk_per_trade_pct=2.0,
        entry_price=1.1, stop_loss=1.09, take_profit=1.11, direction='BUY',
        max_open_positions=5, open_positions_count=0, max_daily_loss_pct=4.0, daily_loss_pct=0.0,
        quantity=1000, max_leverage=1.0, emergency_stop=False,
        max_trades_per_day=5, trades_opened_today=5, target_risk_reward=3.0,
    )
    assert d.approved is False
    assert any('Maximum trades per day' in r for r in d.reasons)
    assert any('Risk-to-reward' in r for r in d.reasons)
