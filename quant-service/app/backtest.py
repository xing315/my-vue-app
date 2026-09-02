from __future__ import annotations

import json
import math
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .config import MODEL_VERSION
from .local_db import connect_database


def _commission(value: float, rate: float) -> float:
    return round(max(5.0, value * rate), 2) if value > 0 else 0.0


def _slippage_rate(value: float, avg_amount: float | None) -> float:
    """Base spread plus a market-impact term: each 1% of the symbol's 20-day
    average turnover consumed by the order adds 0.1%, capped at 1%."""
    if not avg_amount or avg_amount <= 0 or value <= 0:
        return 0.001
    return min(0.01, 0.001 + 0.001 * (value / avg_amount * 100))


@lru_cache(maxsize=8)
def _equal_weight_benchmark(data_root: str, start: date, end: date) -> pd.Series:
    """Equal-weight whole-market daily return series, computed from local parquet bars.

    No index license or network needed, and it answers the real question --
    did the model beat the average stock it was selecting from?
    """
    db = connect_database(Path(data_root))
    try:
        rows = db.execute("""select date, avg(pctChg/100.0) as market_return
                             from daily_bars
                             where date between ? and ? and tradestatus='1'
                               and pctChg is not null
                             group by date order by date""", [start, end]).fetchall()
    finally:
        db.close()
    index = pd.DatetimeIndex([pd.Timestamp(row[0]) for row in rows])
    returns = pd.Series([float(row[1]) for row in rows], index=index, dtype=float)
    return (1 + returns).cumprod()


def _price_book(data_root: Path, symbols: set[str], start: date, end: date) -> dict[str, pd.DataFrame]:
    book = {}
    for symbol in symbols:
        path = data_root / "raw" / "history" / f"{symbol}.parquet"
        if not path.exists():
            continue
        frame = pd.read_parquet(path, columns=["date", "open", "close", "amount", "tradestatus"])
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce").dt.date
        for column in ("open", "close", "amount"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame[(frame["date"] >= start) & (frame["date"] <= end)]
        if "tradestatus" in frame:
            frame = frame[frame["tradestatus"].astype(str) == "1"]
        frame = frame.dropna(subset=["date", "open", "close"]).drop_duplicates("date").set_index("date").sort_index()
        frame["avg_amount_20"] = frame["amount"].rolling(20, min_periods=5).mean()
        book[symbol] = frame
    return book


def run_walk_forward(data_root: Path, initial_cash: float = 100_000, days: int = 365,
                     holdings: int = 5, commission_rate: float = 0.0003,
                     stamp_tax_rate: float = 0.0005, min_score: int = 70,
                     min_confidence: int = 70, max_per_industry: int = 2) -> dict:
    """Replay recorded score snapshots; signals at T close execute at the next available open."""
    db = connect_database(data_root)
    try:
        bounds = db.execute("select min(trade_date), max(trade_date), count(distinct trade_date) from daily_scores").fetchone()
        if not bounds or not bounds[0]:
            return {"status": "insufficient", "message": "尚无历史评分快照", "availableDays": 0, "requiredDays": 200}
        latest = bounds[1]
        start = latest - timedelta(days=days)
        rows = db.execute("""select s.trade_date,s.symbol,s.score,s.confidence,s.excluded,s.detail,
                                    coalesce(i.name,s.symbol),coalesce(i.industry,'未分类'),s.created_at
                             from daily_scores s left join instruments i on i.symbol=s.symbol
                             where s.trade_date>=? and s.trade_date<=?
                             order by s.trade_date,s.score desc,s.confidence desc,s.symbol""", [start, latest]).fetchall()
    finally:
        db.close()

    # 模型版本升级后同一 (日期, 股票) 会有多行，只保留最新写入的那条
    latest_rows: dict[tuple[date, str], tuple] = {}
    for row in rows:
        key = (row[0], row[1])
        if key not in latest_rows or str(row[-1] or "") > str(latest_rows[key][-1] or ""):
            latest_rows[key] = row
    rows = list(latest_rows.values())

    score_dates = sorted({row[0] for row in rows})
    required = min(200, max(120, round(days * 0.55)))
    if len(score_dates) < 2:
        return {"status": "insufficient", "message": "真实的一年仿真需要持续积累逐日评分快照，不能用今天的评分倒推过去。",
                "startDate": str(score_dates[0]), "endDate": str(score_dates[-1]),
                "availableDays": len(score_dates), "requiredDays": required, "calendarDays": (score_dates[-1]-score_dates[0]).days + 1}
    sample_sufficient = len(score_dates) >= required

    by_date: dict[date, list[dict]] = {}
    symbols = set()
    for trade_date, symbol, score, confidence, excluded, detail, name, industry, _created in rows:
        parsed = json.loads(detail) if isinstance(detail, str) else (detail or {})
        position = parsed.get("position") or [0, 0]
        item = {"symbol": symbol, "name": name, "industry": industry, "score": int(score or 0),
                "confidence": int(confidence or 0), "excluded": bool(excluded), "positionMax": float(position[1] or 0)}
        by_date.setdefault(trade_date, []).append(item); symbols.add(symbol)

    prices = _price_book(data_root, symbols, score_dates[0], score_dates[-1] + timedelta(days=10))
    market_dates = sorted({d for frame in prices.values() for d in frame.index if score_dates[0] <= d <= score_dates[-1]})
    cash, positions, trades, curve = float(initial_cash), {}, [], []
    closed_returns, total_fees, total_slippage, traded_value = [], 0.0, 0.0, 0.0

    def price_on(symbol: str, day: date, field: str):
        frame = prices.get(symbol)
        if frame is None or day not in frame.index: return None
        value = float(frame.loc[day, field]); return value if math.isfinite(value) and value > 0 else None

    def avg_amount_on(symbol: str, day: date):
        frame = prices.get(symbol)
        if frame is None or "avg_amount_20" not in frame: return None
        earlier = frame.loc[frame.index <= day, "avg_amount_20"].dropna()
        return float(earlier.iloc[-1]) if len(earlier) else None

    for index, signal_date in enumerate(score_dates[:-1]):
        execute_date = score_dates[index + 1]
        candidates, industries = [], Counter()
        for item in by_date[signal_date]:
            if item["excluded"] or item["score"] < min_score or item["confidence"] < min_confidence or item["positionMax"] <= 0: continue
            if industries[item["industry"]] >= max_per_industry: continue
            if price_on(item["symbol"], execute_date, "open") is None: continue
            candidates.append(item); industries[item["industry"]] += 1
            if len(candidates) == holdings: break
        wanted = {item["symbol"]: item for item in candidates}

        for symbol in list(positions):
            if symbol in wanted: continue
            price = price_on(symbol, execute_date, "open")
            if price is None: continue
            pos = positions.pop(symbol); value = pos["shares"] * price
            fee = _commission(value, commission_rate) + value * stamp_tax_rate
            slip = value * _slippage_rate(value, avg_amount_on(symbol, execute_date))
            cash += value - fee - slip; total_fees += fee; total_slippage += slip; traded_value += value
            closed_returns.append((price / pos["entryPrice"]) - 1)
            trades.append({"date": str(execute_date), "action": "卖出", "symbol": symbol, "name": pos["name"],
                           "price": round(price, 2), "shares": pos["shares"], "fee": round(fee, 2),
                           "slippage": round(slip, 2), "reason": "退出评分前列或触发风控"})

        equity = cash + sum(p["shares"] * (price_on(s, execute_date, "open") or p["entryPrice"]) for s, p in positions.items())
        for symbol, item in wanted.items():
            if symbol in positions: continue
            price = price_on(symbol, execute_date, "open")
            target_value = equity * min(item["positionMax"], 20) / 100
            shares = math.floor(min(target_value, max(0, cash - 5)) / price / 100) * 100
            if shares <= 0: continue
            value = shares * price; fee = _commission(value, commission_rate)
            slip = value * _slippage_rate(value, avg_amount_on(symbol, execute_date))
            if value + fee + slip > cash: continue
            cash -= value + fee + slip; total_fees += fee; total_slippage += slip; traded_value += value
            positions[symbol] = {"shares": shares, "entryPrice": price, "name": item["name"], "entryDate": str(execute_date)}
            trades.append({"date": str(execute_date), "action": "买入", "symbol": symbol, "name": item["name"],
                           "price": round(price, 2), "shares": shares, "fee": round(fee, 2),
                           "slippage": round(slip, 2),
                           "reason": f"评分 {item['score']}，置信度 {item['confidence']}%，目标上限 {item['positionMax']:.0f}%"})

        close_value = cash + sum(p["shares"] * (price_on(s, execute_date, "close") or p["entryPrice"]) for s, p in positions.items())
        curve.append({"date": str(execute_date), "value": round(close_value, 2), "return": round(close_value / initial_cash - 1, 6)})

    values = [initial_cash] + [point["value"] for point in curve]
    peak, max_drawdown = values[0], 0.0
    for value in values:
        peak = max(peak, value); max_drawdown = min(max_drawdown, value / peak - 1)
    final_value = values[-1]
    daily_returns = [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1] > 0]
    mean_return = sum(daily_returns) / len(daily_returns) if daily_returns else 0.0
    variance = sum((value - mean_return) ** 2 for value in daily_returns) / max(1, len(daily_returns) - 1)
    annual_volatility = math.sqrt(variance) * math.sqrt(250)
    sharpe = mean_return / math.sqrt(variance) * math.sqrt(250) if variance > 0 else None
    elapsed = max(1, (score_dates[-1] - score_dates[0]).days)
    annualized_return = (final_value / initial_cash) ** (365 / elapsed) - 1 if sample_sufficient and final_value > 0 else None

    # 基准：同期全市场等权指数（本地日线计算，无外部依赖）
    benchmark_curve, benchmark_return, beta = [], None, None
    try:
        benchmark = _equal_weight_benchmark(str(data_root), score_dates[0], score_dates[-1])
        if len(benchmark) >= 2:
            scale = initial_cash
            benchmark_curve = [{"date": str(ts.date()), "value": round(scale * float(value) / float(benchmark.iloc[0]), 2),
                                "return": round(float(value) / float(benchmark.iloc[0]) - 1, 6)}
                               for ts, value in benchmark.items()]
            benchmark_return = float(benchmark.iloc[-1] / benchmark.iloc[0] - 1)
            bench_by_date = {str(ts.date()): float(value) for ts, value in benchmark.items()}
            paired_strategy = [point["return"] for point in curve if point["date"] in bench_by_date]
            paired_bench_daily, previous = [], None
            for point in curve:
                if point["date"] not in bench_by_date: continue
                current = bench_by_date[point["date"]]
                if previous: paired_bench_daily.append(current / previous - 1)
                previous = current
            # paired_strategy[0] 对应基准首日，无日收益；从第二个点开始与基准日收益一一配对
            if len(paired_strategy) - 1 == len(paired_bench_daily) and len(paired_bench_daily) >= 10 and sample_sufficient:
                bench_series = pd.Series(paired_bench_daily, dtype=float)
                strat_daily_returns = [paired_strategy[0]]
                for i in range(1, len(paired_strategy)):
                    strat_daily_returns.append((1 + paired_strategy[i]) / (1 + paired_strategy[i - 1]) - 1)
                cov = pd.Series(strat_daily_returns[1:], dtype=float).cov(bench_series)
                var = bench_series.var()
                if var and var > 0:
                    beta = round(float(cov / var), 4)
    except Exception:
        benchmark_curve, benchmark_return = [], None

    equity_series = [point["value"] for point in curve] or [initial_cash]
    years = elapsed / 365
    turnover_annual = traded_value / (sum(equity_series) / len(equity_series)) / years if years > 0 and sum(equity_series) > 0 else None
    result = {"status": "complete" if sample_sufficient else "provisional",
            "message": None if sample_sufficient else f"当前只有 {len(score_dates)} 个评分交易日，以下为短样本前向模拟；不能据此推断一年收益。",
            "availableDays": len(score_dates), "requiredDays": required,
            "modelVersion": MODEL_VERSION,
            "initialCash": initial_cash, "finalValue": round(final_value, 2),
            "totalReturn": round(final_value / initial_cash - 1, 6), "profit": round(final_value - initial_cash, 2),
            "annualizedReturn": round(annualized_return, 6) if annualized_return is not None else None,
            "annualVolatility": round(annual_volatility, 6) if sample_sufficient else None,
            "sharpe": round(sharpe, 4) if sample_sufficient and sharpe is not None else None,
            "maxDrawdown": round(max_drawdown, 6), "winRate": round(sum(r > 0 for r in closed_returns) / len(closed_returns), 4) if closed_returns else None,
            "benchmarkReturn": round(benchmark_return, 6) if benchmark_return is not None else None,
            "excessReturn": round(final_value / initial_cash - 1 - benchmark_return, 6) if benchmark_return is not None else None,
            "beta": beta,
            "turnoverRateAnnual": round(turnover_annual, 4) if turnover_annual is not None else None,
            "slippage": round(total_slippage, 2),
            "tradeCount": len(trades), "fees": round(total_fees, 2), "startDate": str(score_dates[0]), "endDate": str(score_dates[-1]),
            "scoreDays": len(score_dates), "curve": curve, "benchmarkCurve": benchmark_curve,
            "trades": list(reversed(trades[-100:])),
            "positions": [{"symbol": s, **p} for s, p in positions.items()],
            "rules": ["T 日收盘评分，最早 T+1 开盘成交", f"评分不低于 {min_score}、置信度不低于 {min_confidence}%，最多 {holdings} 只，同一行业最多 {max_per_industry} 只", "按模型仓位上限买入，100 股整手", f"佣金 {commission_rate:.4%} 且最低 5 元，卖出印花税 {stamp_tax_rate:.4%}", "滑点 = 0.1% 基差 + 每占 20 日均成交额 1% 加 0.1%，上限 1%", "基准为同期全市场等权指数（本地日线等权收益累计）"]}
    return result
