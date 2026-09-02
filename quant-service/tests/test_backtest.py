from datetime import date

from app.backtest import _commission, _slippage_rate


def test_commission_uses_five_yuan_minimum():
    assert _commission(10_000, 0.0003) == 5
    assert _commission(100_000, 0.0003) == 30


def test_slippage_increases_with_market_impact_and_is_capped():
    assert _slippage_rate(10_000, None) == 0.001
    assert _slippage_rate(10_000, 1_000_000) > 0.001
    assert _slippage_rate(10_000_000, 1_000_000) == 0.01
