"""Persistent daily model account. Readers never execute trades."""
from __future__ import annotations

import copy
import fcntl
import json
import math
import os
from datetime import date
from pathlib import Path

from .backtest import _commission, _price_book, _slippage_rate
from .local_db import connect_database

STRATEGY_VERSION = 'daily-top5-v2'
INITIAL_CASH = 100_000.0


def _write(path: Path, state: dict) -> None:
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temp, path)


def advance_day(state: dict, signal: dict, day: str, bars: dict) -> dict:
    """Commit a whole trading day or none. All prices must be real, tradable bars."""
    if day <= signal['date']:
        raise ValueError('成交日必须晚于信号日')
    if state.get('asOfDate') and day <= state['asOfDate']:
        return state
    result = copy.deepcopy(state)
    positions = {p['code']: p for p in result['positions']}
    ranked = signal['recommendations']
    top20 = {row['code'] for row in ranked[:20]}
    scores = signal['stocks']
    sell = [code for code in positions if code not in top20 or
            scores.get(code, {}).get('flags') or scores.get(code, {}).get('score', 0) < 55]
    keep = set(positions) - set(sell)
    buy = [row for row in ranked if row['code'] not in keep and not scores.get(row['code'], {}).get('flags')
           and scores.get(row['code'], {}).get('score', 0) >= 55][:max(0, 5 - len(keep))]
    required = set(positions) | {row['code'] for row in buy}
    for code in sorted(required):
        bar = bars.get(code, {})
        if any(not isinstance(bar.get(field), (int, float)) or not math.isfinite(bar[field]) or bar[field] <= 0
               for field in ('open', 'close')):
            raise ValueError(f'{day} {code} 缺少可交易开盘/收盘价，暂停该日处理')
    cash = result['cash']
    operations = result['operations']

    def operation(code, action, shares, value, fee, slip, reason):
        operations.append({'date': day, 'signalDate': signal['date'], 'code': code,
            'name': scores.get(code, {}).get('name', positions.get(code, {}).get('name', code)),
            'action': action, 'price': bars[code]['open'], 'shares': shares,
            'fee': round(fee, 2), 'slippage': round(slip, 2), 'reason': reason,
            'modelVersion': signal['modelVersion'], 'strategyVersion': STRATEGY_VERSION})

    for code in sell:
        shares = positions[code]['shares']
        value = shares * bars[code]['open']
        fee = _commission(value, .0003) + value * .0005
        slip = value * _slippage_rate(value, bars[code].get('averageAmount20'))
        cash += value - fee - slip
        operation(code, '卖出', shares, value, fee, slip, '退出前20或触发风险过滤/评分低于55')
        del positions[code]
    equity = cash + sum(pos['shares'] * bars[code]['open'] for code, pos in positions.items())
    # Same target budget for every new position, including estimated transaction costs.
    budget = equity / 5
    for row in buy:
        code = row['code']; price = bars[code]['open']
        allowance = min(budget, cash)
        shares = math.floor(allowance / price / 100) * 100
        while shares > 0:
            value = shares * price
            fee = _commission(value, .0003)
            slip = value * _slippage_rate(value, bars[code].get('averageAmount20'))
            if value + fee + slip <= allowance: break
            shares -= 100
        if shares <= 0: continue
        cash -= value + fee + slip
        positions[code] = {'code': code, 'name': row.get('name', code), 'shares': shares,
                           'entryPrice': price, 'entryDate': day}
        operation(code, '买入', shares, value, fee, slip, '统一按账户开盘资产的20%预算建仓，整手及费用留余款')
    for code, pos in positions.items():
        pos['price'] = bars[code]['close']
    value = cash + sum(pos['shares'] * pos['price'] for pos in positions.values())
    result.update(cash=cash, positions=list(positions.values()), value=round(value, 2),
                  totalReturn=value / INITIAL_CASH - 1, asOfDate=day, status='ready', message=None)
    return result


def update_paper_portfolio(data_root: Path, payload: dict) -> dict:
    if payload.get('mode') != 'live':
        return {'status': 'unavailable', 'message': '仅正式盘后数据可生成模拟账户'}
    data_root = Path(data_root)
    data_root.mkdir(parents=True, exist_ok=True)
    path = data_root / 'paper-portfolio-v2.json'
    with (data_root / 'paper-portfolio-v2.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
        if state and state['strategyVersion'] != STRATEGY_VERSION:
            raise ValueError('模拟策略版本不匹配，须建立新的账户版本')
        try:
            state = _advance(data_root, payload, state, path)
        except Exception as error:
            state = state or {'strategyVersion': STRATEGY_VERSION, 'initialCash': INITIAL_CASH,
                             'cash': INITIAL_CASH, 'positions': [], 'operations': [], 'asOfDate': None}
            # A prior day may have committed before a later day failed.
            if path.exists(): state = json.loads(path.read_text(encoding='utf-8'))
            state.update(status='paused', message=str(error))
            _write(path, state)
        return state


def _advance(data_root: Path, payload: dict, state: dict | None, path: Path) -> dict:
    until = date.fromisoformat(payload.get('asOfDate') or payload['updatedAt'][:10])
    db = connect_database(data_root)
    try:
        rows = db.execute('''select trade_date, model_version, symbol, detail from daily_scores
            where release_mode='live' and trade_date <= ?
            order by trade_date, created_at desc, model_version desc, symbol''', [until]).fetchall()
        rankings = db.execute('''select trade_date, model_version, symbol, rank from daily_recommendations
            where trade_date <= ? order by trade_date, rank''', [until]).fetchall()
        calendar = [row[0] for row in db.execute('select distinct cast(date as date) from daily_bars where cast(date as date) <= ? order by 1', [until]).fetchall()]
    finally:
        db.close()
    snapshots = {}
    for day, model, code, detail in rows:
        snapshot = snapshots.setdefault(day, {'date': str(day), 'modelVersion': model, 'stocks': {}, 'recommendations': []})
        if model == snapshot['modelVersion']:
            snapshot['stocks'][code] = json.loads(detail) if isinstance(detail, str) else detail
    for day, model, code, rank in rankings:
        snapshot = snapshots.get(day)
        if snapshot and snapshot['modelVersion'] == model and code in snapshot['stocks']:
            snapshot['recommendations'].append({**snapshot['stocks'][code], 'code': code, 'rank': rank})
    if not snapshots or until not in snapshots:
        raise ValueError('缺少本次正式评分快照，等待流水线补齐')
    start = date.fromisoformat(state['asOfDate']) if state and state.get('asOfDate') else min(snapshots)
    if until not in calendar:
        raise ValueError(f'{until} 缺少市场行情，暂停模拟')
    if not state or not state.get('asOfDate'):
        if not snapshots[start]['recommendations']:
            raise ValueError(f'{start} 缺少正式排名，暂停模拟')
        state = {'strategyVersion': STRATEGY_VERSION, 'initialCash': INITIAL_CASH, 'cash': INITIAL_CASH,
                 'positions': [], 'operations': [], 'startedAt': str(start), 'asOfDate': str(start),
                 'value': INITIAL_CASH, 'totalReturn': 0, 'status': 'ready', 'message': None,
                 'pendingSignal': snapshots[start]}
        _write(path, state)
    if date.fromisoformat(state['asOfDate']) == until:
        state.update(status='ready', message=None)
        _write(path, state)
        return state
    symbols = {row['code'] for snapshot in snapshots.values() for row in snapshot['recommendations']}
    symbols.update(row['code'] for row in state['pendingSignal']['recommendations'])
    symbols.update(pos['code'] for pos in state['positions'])
    prices = _price_book(data_root, symbols, min(snapshots), until)
    for day in calendar:
        if day <= date.fromisoformat(state['asOfDate']): continue
        if day not in snapshots or not snapshots[day]['recommendations']:
            raise ValueError(f'{day} 缺少正式评分或排名，暂停跨日处理')
        bars = {}
        for code, frame in prices.items():
            if day not in frame.index: continue
            # Opening orders may only use turnover known before the execution date.
            earlier = frame.loc[frame.index < day, 'avg_amount_20'].dropna()
            bars[code] = {'open': float(frame.loc[day, 'open']), 'close': float(frame.loc[day, 'close']),
                          'averageAmount20': float(earlier.iloc[-1]) if len(earlier) else None}
        state = advance_day(state, state['pendingSignal'], str(day), bars)
        state['pendingSignal'] = snapshots[day]
        _write(path, state)
    state.update(status='ready', message=None)
    _write(path, state)
    return state


def public_account(state: dict) -> dict:
    return {key: value for key, value in state.items() if key != 'pendingSignal'}
