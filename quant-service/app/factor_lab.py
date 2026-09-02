"""Factor effectiveness lab: Rank-IC analysis over recorded score snapshots.

Answers "which dimensions actually mattered" using only data the pipeline
already persisted (daily_scores + local bars). No future data: the forward
return starts at the close AFTER the signal date, matching the walk-forward
backtest's T+1 discipline.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .local_db import connect_database

FACTORS = ("quality", "growth", "valuation", "trend", "risk", "liquidity")
MIN_DAYS_FOR_CONCLUSION = 60


def _load_factor_panel(db, horizon: int, start: date | None) -> pd.DataFrame:
    factor_cols = ", ".join(
        f"cast(json_extract(s.detail, '$.{name}') as double) as {name}" for name in FACTORS)
    where = "where s.trade_date >= ?" if start else ""
    params = [start] if start else []
    # horizon 是上层校验过的整数，内联以避免窗口偏移参数绑定问题
    horizon = int(horizon)
    sql = f"""
    with b as (
      select daily_bars.symbol as symbol, daily_bars.date as date, daily_bars.close as close,
             lead(daily_bars.close, 1) over w as close_next,
             lead(daily_bars.close, {horizon}) over w as close_ahead
      from daily_bars
      where daily_bars.tradestatus='1' and daily_bars.close > 0
      window w as (partition by daily_bars.symbol order by daily_bars.date)
    )
    select s.trade_date, s.symbol, {factor_cols},
           cast(json_extract(s.detail, '$.score') as double) as score,
           b.close_ahead / b.close_next - 1 as fwd_return,
           s.created_at as created_at
    from daily_scores s
    join b on b.symbol = s.symbol and b.date = s.trade_date
    {where}
    order by s.trade_date, s.symbol"""
    rows = db.execute(sql, params).fetchall()
    columns = ["trade_date", "symbol", *FACTORS, "score", "fwd_return", "created_at"]
    panel = pd.DataFrame(rows, columns=columns)
    # 模型版本升级后同一 (日期, 股票) 会有多行，只保留最新写入的那条
    if not panel.empty:
        panel = panel.sort_values("created_at").drop_duplicates(["trade_date", "symbol"], keep="last")
    return panel


def run_factor_ic(data_root: Path, horizon: int = 5, max_dates: int = 500,
                  min_cross_section: int = 30) -> dict:
    db = connect_database(data_root)
    try:
        bounds = db.execute("select min(trade_date), max(trade_date) from daily_scores").fetchone()
        if not bounds or not bounds[0]:
            return {"status": "insufficient", "message": "尚无历史评分快照，无法做因子检验"}
        panel = _load_factor_panel(db, horizon, bounds[0])
    finally:
        db.close()
    if panel.empty:
        return {"status": "insufficient", "message": "评分快照尚未匹配到本地日线，无法计算前瞻收益"}
    dates = sorted(panel["trade_date"].unique())[-max_dates:]
    panel = panel[panel["trade_date"].isin(dates)]

    per_day: dict[str, list[float]] = {name: [] for name in (*FACTORS, "score")}
    spreads: dict[str, list[float]] = {name: [] for name in (*FACTORS, "score")}
    for _, day in panel.groupby("trade_date"):
        day = day.dropna(subset=["fwd_return"])
        if len(day) < min_cross_section:
            continue
        for name in (*FACTORS, "score"):
            values = day[[name, "fwd_return"]].dropna()
            if len(values) < min_cross_section or values[name].nunique() < 5:
                continue
            ic = values[name].rank().corr(values["fwd_return"].rank())
            if np.isfinite(ic):
                per_day[name].append(float(ic))
            # Quintile spread: top 20% minus bottom 20% by factor rank
            ranked = values.sort_values(name)
            bucket = max(1, len(ranked) // 5)
            spread = ranked["fwd_return"].tail(bucket).mean() - ranked["fwd_return"].head(bucket).mean()
            if np.isfinite(spread):
                spreads[name].append(float(spread))

    report = {"status": "complete" if len(dates) >= MIN_DAYS_FOR_CONCLUSION else "provisional",
              "horizonDays": horizon,
              "startDate": str(dates[0]), "endDate": str(dates[-1]),
              "sampleDays": len(dates),
              "minDaysForConclusion": MIN_DAYS_FOR_CONCLUSION,
              "message": None if len(dates) >= MIN_DAYS_FOR_CONCLUSION
                  else f"样本仅 {len(dates)} 个交易日，以下数字不足以支撑结论，继续积累快照后重跑。",
              "factors": {}}
    for name in (*FACTORS, "score"):
        ics = pd.Series(per_day[name], dtype=float)
        if ics.empty:
            report["factors"][name] = {"icMean": None, "icStd": None, "icir": None,
                                       "positiveDayRatio": None, "quintileSpreadMean": None,
                                       "sampleDays": 0}
            continue
        mean, std = float(ics.mean()), float(ics.std())
        report["factors"][name] = {
            "icMean": round(mean, 4), "icStd": round(std, 4) if np.isfinite(std) else None,
            "icir": round(mean / std, 4) if std and np.isfinite(std) and std > 0 else None,
            "positiveDayRatio": round(float((ics > 0).mean()), 4),
            "quintileSpreadMean": round(float(np.mean(spreads[name])), 6) if spreads[name] else None,
            "sampleDays": len(ics),
        }
    target = data_root / "factor-ic-report.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
