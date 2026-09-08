import copy
import json
from datetime import date

import pandas as pd
import pytest

from app.local_db import connect_database
from app.paper_portfolio import advance_day, update_paper_portfolio, public_account


def state():
    return {'cash': 100000., 'positions': [], 'operations': [], 'asOfDate': '2026-09-01'}


def signal(day='2026-09-01'):
    stocks = {f'60000{i}': {'code': f'60000{i}', 'name': f'Stock{i}', 'score': 80, 'flags': []} for i in range(5)}
    return {'date': day, 'stocks': stocks, 'recommendations': list(stocks.values()), 'modelVersion': 'test'}


def bars():
    return {code: {'open': 10., 'close': 11., 'averageAmount20': 10_000_000.} for code in signal()['stocks']}


def test_equal_budget_includes_fees_and_does_not_use_remaining_cash_fraction():
    result = advance_day(state(), signal(), '2026-09-02', bars())
    assert len(result['positions']) == 5
    assert {p['shares'] for p in result['positions']} == {1900}
    assert result['cash'] > 0
    expected_cost = 5 * (19000 + 5.7 + 19000 * .00119)
    assert result['cash'] == pytest.approx(100000 - expected_cost)
    assert all(op['signalDate'] < op['date'] for op in result['operations'])
    assert advance_day(result, signal(), '2026-09-02', bars()) == result


def test_missing_quote_rolls_back_entire_day_and_no_same_day_execution():
    before = state(); original = copy.deepcopy(before)
    incomplete = bars(); del incomplete['600003']
    with pytest.raises(ValueError, match='暂停'):
        advance_day(before, signal(), '2026-09-02', incomplete)
    assert before == original
    with pytest.raises(ValueError, match='晚于'):
        advance_day(before, signal(), '2026-09-01', bars())


def test_sell_charges_stamp_tax_and_missing_held_price_does_not_use_entry_price():
    before = advance_day(state(), signal(), '2026-09-02', bars())
    next_signal = signal('2026-09-02')
    next_signal['recommendations'] = []
    result = advance_day(before, next_signal, '2026-09-03', bars())
    sells = [op for op in result['operations'] if op['action'] == '卖出']
    assert len(sells) == 5
    assert sells[0]['fee'] == pytest.approx(5.7 + 9.5)
    assert result['positions'] == []
    with pytest.raises(ValueError):
        advance_day(before, next_signal, '2026-09-03', {})


def seed(root, days=('2026-09-01', '2026-09-02', '2026-09-03'), missing_score=None):
    history = root / 'raw' / 'history'; history.mkdir(parents=True, exist_ok=True)
    for code in signal()['stocks']:
        pd.DataFrame([{'date': day, 'open': 10., 'close': 11., 'amount': 10000000., 'tradestatus': '1'} for day in days]).to_parquet(history / f'{code}.parquet')
    db = connect_database(root)
    try:
        for day in days:
            if day == missing_score: continue
            for rank, (code, stock) in enumerate(signal()['stocks'].items(), 1):
                db.execute('insert or replace into daily_scores (trade_date,symbol,model_version,release_mode,score,confidence,excluded,detail,created_at) values (?,?,?,?,?,?,?,?,?)',
                           [day, code, 'test', 'live', 80, 90, False, json.dumps(stock), day + 'T16:00:00+08:00'])
                db.execute('insert or replace into daily_recommendations (trade_date,rank,symbol,model_version) values (?,?,?,?)', [day, rank, code, 'test'])
    finally:
        db.close()


def payload(day='2026-09-03', mode='live'):
    return {'mode': mode, 'updatedAt': day + 'T16:00:00+08:00'}


def test_pipeline_persists_replays_days_and_retry_is_idempotent(tmp_path):
    seed(tmp_path)
    first = update_paper_portfolio(tmp_path, payload('2026-09-01'))
    assert first['operations'] == []
    result = update_paper_portfolio(tmp_path, payload())
    assert result['asOfDate'] == '2026-09-03'
    assert len(result['operations']) == 5
    assert {op['date'] for op in result['operations']} == {'2026-09-02'}
    assert update_paper_portfolio(tmp_path, payload()) == result
    assert 'pendingSignal' not in public_account(result)
    assert json.loads((tmp_path / 'paper-portfolio-v2.json').read_text()) == result


def test_gap_pauses_then_resumes_from_checkpoint(tmp_path):
    seed(tmp_path, missing_score='2026-09-02')
    paused = update_paper_portfolio(tmp_path, payload())
    assert paused['status'] == 'paused'
    assert paused['asOfDate'] == '2026-09-01'
    assert paused['operations'] == []
    seed(tmp_path)
    resumed = update_paper_portfolio(tmp_path, payload())
    assert resumed['status'] == 'ready'
    assert len(resumed['operations']) == 5


def test_demo_and_preview_do_not_mutate_existing_account(tmp_path):
    seed(tmp_path)
    update_paper_portfolio(tmp_path, payload())
    path = tmp_path / 'paper-portfolio-v2.json'; before = path.read_bytes()
    for mode in ('demo', 'preview', 'unavailable'):
        assert update_paper_portfolio(tmp_path, payload(mode=mode))['status'] == 'unavailable'
        assert path.read_bytes() == before


def test_suspended_symbol_pauses_without_fabricated_trade(tmp_path):
    seed(tmp_path)
    path = tmp_path / 'raw/history/600002.parquet'
    frame = pd.read_parquet(path); frame.loc[frame.date == '2026-09-02', 'tradestatus'] = '0'; frame.to_parquet(path)
    result = update_paper_portfolio(tmp_path, payload())
    assert result['status'] == 'paused'
    assert result['operations'] == []
