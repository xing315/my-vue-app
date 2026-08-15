from datetime import date

from app.backtest import _commission


def test_commission_uses_five_yuan_minimum():
    assert _commission(10_000, 0.0003) == 5
    assert _commission(100_000, 0.0003) == 30

