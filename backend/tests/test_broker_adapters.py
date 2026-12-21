from broker_integration.adapters import get_broker_adapter, PaperBrokerAdapter, UnconfiguredLiveBrokerAdapter


def test_paper_adapter_contract():
    a = get_broker_adapter('paper')
    assert isinstance(a, PaperBrokerAdapter)
    h = a.health()
    assert h['connected'] is True
    assert h['is_simulated'] is True
    r = a.place_order({'symbol': 'EURUSD'})
    assert r.success is True


def test_live_adapter_unconfigured_contract():
    a = get_broker_adapter('live')
    assert isinstance(a, UnconfiguredLiveBrokerAdapter)
    h = a.health()
    assert h['connected'] is False
    r = a.place_order({'symbol': 'EURUSD'})
    assert r.success is False
    assert r.status == 'rejected'
