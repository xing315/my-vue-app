from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd


SCHEMA_SQL = """
create table if not exists instruments (
  symbol varchar primary key, name varchar not null, industry varchar,
  status varchar not null default 'active', updated_at timestamptz not null
);
create table if not exists daily_scores (
  trade_date date, symbol varchar, model_version varchar, release_mode varchar,
  score smallint, confidence smallint, rating varchar,
  quality_score smallint, growth_score smallint, valuation_score smallint,
  trend_score smallint, risk_score smallint, liquidity_score smallint,
  excluded boolean, detail json, created_at timestamptz,
  primary key (trade_date, symbol, model_version)
);
create table if not exists sync_runs (
  id varchar primary key, started_at timestamptz, completed_at timestamptz,
  status varchar, trade_date date, expected_count integer, collected_count integer,
  failed_count integer, coverage double, sources json, error_message varchar
);
create table if not exists risk_events (
  symbol varchar, event_date date, event_type varchar, title varchar,
  source varchar, active boolean, detail json,
  primary key (symbol, event_date, event_type)
);
create table if not exists backtest_runs (
  id varchar primary key, strategy_name varchar, model_version varchar,
  started_at timestamptz, completed_at timestamptz, parameters json,
  annual_return double, max_drawdown double, win_rate double, result json
);
create table if not exists daily_recommendations (
  trade_date date, rank smallint, symbol varchar, model_version varchar,
  previous_rank smallint, rank_change smallint, score smallint, confidence smallint,
  industry varchar, explanation json, experimental boolean, created_at timestamptz,
  primary key (trade_date, rank, model_version)
);
"""


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def connect_database(data_root: Path) -> duckdb.DuckDBPyConnection:
    data_root.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(str(data_root / "quant.duckdb"))
    db.execute(SCHEMA_SQL)
    history_glob = _sql_path(data_root / "raw" / "history" / "*.parquet")
    spot_path = _sql_path(data_root / "raw" / "spot.parquet")
    financial_path = _sql_path(data_root / "raw" / "financial.parquet")
    financial_glob = _sql_path(data_root / "raw" / "financial_history" / "*.parquet")
    if list((data_root / "raw" / "history").glob("*.parquet")):
        # 每只股票一个 parquet，symbol 从 filename 列提取，供基准/因子检验按股票分组
        db.execute(f"create or replace view daily_bars as select *, regexp_extract(filename, '(\\d{{6}})\\.parquet$', 1) as symbol from read_parquet('{history_glob}', union_by_name=true, filename=true)")
    if (data_root / "raw" / "spot.parquet").exists():
        db.execute(f"create or replace view latest_spot as select * from read_parquet('{spot_path}', union_by_name=true)")
    if (data_root / "raw" / "financial.parquet").exists():
        db.execute(f"create or replace view latest_financial as select * from read_parquet('{financial_path}', union_by_name=true)")
    if list((data_root / "raw" / "financial_history").glob("*.parquet")):
        db.execute(f"create or replace view financial_history as select * from read_parquet('{financial_glob}', union_by_name=true)")
    db.execute("create or replace view latest_scores as select * exclude(rn) from (select *, row_number() over(partition by symbol order by trade_date desc, created_at desc) rn from daily_scores) where rn=1")
    return db


def _insert_frame(db: duckdb.DuckDBPyConnection, table: str, frame: pd.DataFrame) -> None:
    """One bulk INSERT ... SELECT instead of thousands of single-row statements."""
    if frame.empty:
        return
    db.register(f"_bulk_{table}", frame)
    try:
        db.execute(f"insert or replace into {table} select * from _bulk_{table}")
    finally:
        db.unregister(f"_bulk_{table}")


def update_database(data_root: Path, payload: dict, collection_meta: dict,
                    risk_events: list[dict] | None = None) -> dict:
    db = connect_database(data_root)
    updated_at = payload["updatedAt"]
    trade_date = payload.get("asOfDate") or updated_at[:10]
    stocks = payload.get("stocks", [])
    run_id = str(uuid.uuid4())
    failures = collection_meta.get("failures", [])
    model_version = payload["modelVersion"]
    try:
        db.execute("begin")
        instruments = pd.DataFrame([{
            "symbol": stock["code"], "name": stock["name"],
            "industry": stock.get("industry") or "未分类",
            "status": "excluded" if stock.get("flags") else "active",
            "updated_at": updated_at} for stock in stocks])
        _insert_frame(db, "instruments", instruments)
        scores = pd.DataFrame([{
            "trade_date": trade_date, "symbol": stock["code"], "model_version": model_version,
            "release_mode": payload.get("mode", "preview"), "score": stock["score"],
            "confidence": stock["confidence"], "rating": _rating(stock["score"]),
            "quality_score": stock.get("quality", 0), "growth_score": stock.get("growth", 0),
            "valuation_score": stock.get("valuation", 0), "trend_score": stock.get("trend", 0),
            "risk_score": stock.get("risk", 0), "liquidity_score": stock.get("liquidity", 0),
            "excluded": bool(stock.get("flags")),
            "detail": json.dumps(stock, ensure_ascii=False), "created_at": updated_at} for stock in stocks])
        # 复合主键用 insert or replace 需要列顺序一致，这里按表定义顺序写入
        scores = scores[["trade_date","symbol","model_version","release_mode","score","confidence","rating",
            "quality_score","growth_score","valuation_score","trend_score","risk_score","liquidity_score",
            "excluded","detail","created_at"]]
        _insert_frame(db, "daily_scores", scores)
        recommendations = pd.DataFrame([{
            "trade_date": trade_date, "rank": item["rank"], "symbol": item["code"],
            "model_version": model_version, "previous_rank": item.get("previousRank"),
            "rank_change": item.get("rankChange"), "score": item["score"],
            "confidence": item["confidence"], "industry": item["industry"],
            "explanation": json.dumps(item.get("explanation", {}), ensure_ascii=False),
            "experimental": True, "created_at": updated_at} for item in payload.get("recommendations", [])])
        _insert_frame(db, "daily_recommendations", recommendations)
        if risk_events:
            risks = pd.DataFrame([{
                "symbol": event["symbol"], "event_date": event["trade_date"],
                "event_type": event["signal_type"], "title": event["title"],
                "source": event.get("source") or "盘后量化流水线", "active": True,
                "detail": json.dumps(event.get("evidence") or {}, ensure_ascii=False)}
                for event in risk_events if event.get("severity") == "risk"])
            _insert_frame(db, "risk_events", risks)
        expected = int(collection_meta.get("symbols", len(stocks)))
        coverage = (expected-len(failures))/expected if expected else 0
        db.execute("""insert into sync_runs values (?,?,?,?,?,?,?,?,?,?,?)""", [run_id,
            collection_meta.get("collectedAt",updated_at),updated_at,"success",trade_date,expected,len(stocks),
            len(failures),coverage,json.dumps(payload.get("sources",[]),ensure_ascii=False),None])
        db.execute("commit")
        counts=db.execute("select (select count(*) from daily_bars),(select count(*) from instruments),(select count(*) from daily_scores)").fetchone()
        return {"daily_bars":counts[0],"instruments":counts[1],"daily_scores":counts[2],"run_id":run_id}
    except Exception:
        db.execute("rollback")
        raise
    finally:
        db.close()


def record_backtest_run(data_root: Path, result: dict, parameters: dict,
                        strategy_name: str = "walk_forward_topn") -> str | None:
    """Persist one completed backtest so parameter variants can be compared later."""
    if result.get("status") == "insufficient":
        return None
    db = connect_database(data_root)
    run_id = str(uuid.uuid4())
    try:
        db.execute("insert into backtest_runs values (?,?,?,?,?,?,?,?,?,?)", [
            run_id, strategy_name, result.get("modelVersion") or parameters.get("modelVersion") or "unknown",
            datetime.now().isoformat(), datetime.now().isoformat(),
            json.dumps(parameters, ensure_ascii=False), result.get("annualizedReturn"),
            result.get("maxDrawdown"), result.get("winRate"),
            json.dumps({key: result.get(key) for key in ("status","totalReturn","annualizedReturn",
                "annualVolatility","sharpe","maxDrawdown","winRate","tradeCount","fees",
                "turnoverRateAnnual","benchmarkReturn","excessReturn","startDate","endDate",
                "availableDays","message")}, ensure_ascii=False)])
        return run_id
    finally:
        db.close()


def recent_backtest_runs(data_root: Path, limit: int = 20) -> list[dict]:
    db = connect_database(data_root)
    try:
        rows = db.execute("""select id, strategy_name, model_version, started_at, parameters, result
                             from backtest_runs order by started_at desc limit ?""", [limit]).fetchall()
        return [{"id": row[0], "strategyName": row[1], "modelVersion": row[2], "startedAt": str(row[3]),
                 "parameters": json.loads(row[4]) if isinstance(row[4], str) else row[4],
                 "summary": json.loads(row[5]) if isinstance(row[5], str) else row[5]} for row in rows]
    finally:
        db.close()


def recent_signal_events(data_root: Path, days: int = 10) -> list[dict]:
    """Load the local signal log used for cooldown suppression."""
    path = data_root / "signal-history.jsonl"
    if not path.exists():
        return []
    cutoff = (datetime.now() - pd.Timedelta(days=days)).date().isoformat()
    events: list[dict] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if str(event.get("trade_date") or "") >= cutoff:
                events.append(event)
    except OSError:
        return []
    return events


def append_signal_events(data_root: Path, events: list[dict]) -> None:
    path = data_root / "signal-history.jsonl"
    if not events and not path.exists():
        return
    cutoff = (datetime.now() - pd.Timedelta(days=30)).date().isoformat()
    kept: list[str] = []
    if path.exists():
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    if str(json.loads(line).get("trade_date") or "") >= cutoff:
                        kept.append(line)
                except ValueError:
                    continue
        except OSError:
            kept = []
    lines = list(dict.fromkeys(kept))  # 按 (symbol,type,date) 已在上游去重，此处兜底整行去重
    lines.extend(json.dumps(event, ensure_ascii=False) for event in events)
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _rating(score: int) -> str:
    if score>=80:return "重点研究"
    if score>=70:return "值得关注"
    if score>=55:return "中性观察"
    if score>=40:return "谨慎"
    return "回避"
