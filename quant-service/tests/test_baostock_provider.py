from contextlib import contextmanager
from datetime import date

from app.providers import BaoStockProvider


class _Result:
    error_code = "0"
    error_msg = ""
    fields = ["date", "code", "close"]

    def __init__(self):
        self._done = False

    def next(self):
        if self._done:
            return False
        self._done = True
        return True

    def get_row_data(self):
        return ["2026-08-07", "sz.000001", "10.0"]


class _BaoStock:
    def __init__(self):
        self.starts = []

    def query_history_k_data_plus(self, _code, _fields, **kwargs):
        self.starts.append(kwargs["start_date"])
        return _Result()


def test_history_groups_reuses_one_login_for_different_start_dates(monkeypatch):
    provider = BaoStockProvider()
    client = _BaoStock()
    sessions = 0

    @contextmanager
    def session():
        nonlocal sessions
        sessions += 1
        yield client

    monkeypatch.setattr(provider, "session", session)
    rows = list(provider.history_groups([
        (date(2026, 8, 1), ["000001"]),
        (date(2026, 8, 5), ["600000"]),
    ], date(2026, 8, 7), delay=0))

    assert sessions == 1
    assert client.starts == ["2026-08-01", "2026-08-05"]
    assert [symbol for symbol, _frame, error in rows if error is None] == ["000001", "600000"]
