from app.services.risk_engine import evaluate_trade_risk


def test_risk_blocks_daily_loss_and_drawdown_limits():
    d = evaluate_trade_risk(
        trading_mode='paper', live_trading_enabled=False, automation_enabled=False, data_is_stale=True,
        account_equity=10000, available_margin=10000, risk_per_trade_pct=1.0,
        entry_price=1.1, stop_loss=1.09, take_profit=1.12, direction='BUY',
        max_open_positions=5, open_positions_count=0, max_daily_loss_pct=5.0, daily_loss_pct=5.0,
        quantity=1000, max_leverage=1.0, emergency_stop=False,
    )
    assert d.approved is False
    assert any('Daily loss limit' in r for r in d.reasons)


def test_risk_blocks_invalid_stale_demo_and_exposure():
    d = evaluate_trade_risk(
        trading_mode='demo', live_trading_enabled=False, automation_enabled=False, data_is_stale=True,
        account_equity=1000, available_margin=1000, risk_per_trade_pct=1.0,
        entry_price=1.1, stop_loss=1.09, take_profit=1.12, direction='BUY',
        quantity=5000, max_leverage=1.0,
    )
    assert d.approved is False
    assert any('stale' in r.lower() for r in d.reasons)
    assert any('leverage' in r.lower() for r in d.reasons)
