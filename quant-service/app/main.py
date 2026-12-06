from __future__ import annotations

import json
import os
import re
import html
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from .scoring import rating_for
from .backtest import run_walk_forward

app = FastAPI(title="A股中长线量化研究服务", version="1.0.0")
app.add_middleware(CORSMiddleware,
    allow_origins=os.getenv("QUANT_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["GET"], allow_headers=["*"])
DATA_ROOT = Path(os.getenv("QUANT_DATA_ROOT", "data"))

@app.exception_handler(HTTPException)
async def http_error(_request: Request, exc: HTTPException):
    message = str(exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"detail": message, "error": {
        "code": f"HTTP_{exc.status_code}", "message": message, "retryable": exc.status_code >= 500}})

def _now(): return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()

def _live_quotes(symbols: list[str]) -> list[dict]:
    import akshare as ak
    if not symbols:
        return []
    frame = ak.stock_zh_a_spot_em()
    wanted = frame[frame["代码"].isin(symbols)]
    return [{"code": str(r["代码"]), "price": float(r["最新价"]),
             "change": float(r["涨跌幅"]), "quoteAt": _now()} for _, r in wanted.iterrows()]

@app.get("/health")
def health(): return {"status": "ok", "time": _now()}

def _news_category(text: str) -> str:
    if any(word in text for word in ("央行", "利率", "通胀", "经济", "财政", "汇率", "GDP")): return "宏观"
    if any(word in text for word in ("科技", "芯片", "人工智能", "AI", "半导体", "软件")): return "科技"
    if any(word in text for word in ("公司", "集团", "业绩", "营收", "利润", "收购")): return "公司"
    return "市场"

def _tag_news(items: list[dict], symbols: set[str] | None = None) -> list[dict]:
    snapshot = DATA_ROOT / "latest-dashboard.json"
    instruments = []
    if snapshot.exists():
        try:
            instruments = [{"symbol": row["code"], "name": row["name"], "industry": row.get("industry")}
                           for row in json.loads(snapshot.read_text(encoding="utf-8")).get("stocks", [])
                           if not symbols or row["code"] in symbols]
        except (OSError, ValueError, KeyError): pass
    for item in items:
        text = f"{item.get('title','')} {item.get('summary','')}"
        matches = [row for row in instruments if row["symbol"] in text or (len(row["name"]) >= 3 and row["name"] in text)]
        item["relatedSymbols"] = [row["symbol"] for row in matches]
        item["relevanceScore"] = 100 if matches else 0
        item["matchedBy"] = "股票代码或公司全称" if matches else None
    return items

def _stock_news(symbols: set[str]) -> list[dict]:
    """Fetch company-specific stories so personal watch/holding tabs are not dependent on wire-title matches."""
    import akshare as ak
    items: list[dict] = []
    for symbol in sorted(symbols)[:20]:
        try:
            frame = ak.stock_news_em(symbol=symbol).head(8)
            for index, row in enumerate(frame.to_dict("records")):
                title = str(row.get("新闻标题") or row.get("标题") or "").strip()
                if not title: continue
                published = f"{row.get('发布时间') or row.get('日期') or ''} {row.get('文章来源') or ''}".strip()
                items.append({"id": f"stock-{symbol}-{row.get('新闻链接') or title}-{index}", "title": title,
                    "summary": str(row.get("新闻内容") or row.get("摘要") or "").strip()[:360],
                    "publishedAt": published, "source": str(row.get("文章来源") or "东方财富个股资讯"),
                    "url": str(row.get("新闻链接") or ""), "category": _news_category(title),
                    "relatedSymbols": [symbol], "relevanceScore": 100, "matchedBy": "个股资讯源"})
        except Exception:
            continue
    return items

@app.get("/api/quant/news")
def financial_news(symbols: str = ""):
    """Fetch real financial wires on every request; never return demo stories."""
    import akshare as ak
    items, source = [], ""
    try:
        frame = ak.stock_info_global_em().head(80); source = "东方财富财经快讯"
        for row in frame.to_dict("records"):
            title = str(row.get("标题") or "").strip()
            if title:
                items.append({"id": str(row.get("链接") or title), "title": title,
                    "summary": str(row.get("摘要") or "").strip(), "publishedAt": str(row.get("发布时间") or ""),
                    "source": source, "url": str(row.get("链接") or ""), "category": _news_category(title)})
    except Exception:
        frame = ak.stock_info_global_sina().head(50); source = "新浪财经7×24"
        for row in frame.to_dict("records"):
            text = re.sub(r"<[^>]+>", "", html.unescape(str(row.get("内容") or ""))).strip()
            if text:
                items.append({"id": f"sina-{row.get('时间')}-{len(items)}", "title": text[:100],
                    "summary": text[100:], "publishedAt": str(row.get("时间") or ""), "source": source,
                    "url": "https://finance.sina.com.cn/7x24/", "category": _news_category(text)})
    wanted = {value for value in symbols.split(",") if re.fullmatch(r"[036]\d{5}", value)}
    company_items = _stock_news(wanted) if wanted else []
    tagged = _tag_news(items, wanted or None)
    merged, seen = [], set()
    for item in company_items + tagged:
        key = item.get("url") or item.get("title")
        if key and key not in seen:
            seen.add(key); merged.append(item)
    if not merged: raise HTTPException(status_code=503, detail="实时财经新闻源暂时不可用")
    sources = "+".join(filter(None, ["东方财富个股资讯" if company_items else "", source]))
    return {"mode":"live","fetchedAt":_now(),"source":sources,"items":merged[:180]}

DEFAULT_INTRADAY_SYMBOLS = ["600036", "000333", "600519", "300750", "002594"]

@app.get("/api/quant/dashboard")
def dashboard(symbols: str = ""):
    """Serve an audited daily snapshot, enriching only intraday quote fields.

    `symbols` narrows the intraday refresh to what the current user actually
    holds or watches; without it only the default showcase list is refreshed.
    """
    snapshot = DATA_ROOT / "latest-dashboard.json"
    if not snapshot.exists():
        now = _now()
        return {"mode":"unavailable","dataMode":"unavailable","updatedAt":now,"asOfDate":None,
          "liveQuoteTime":None,"modelVersion":"cn-equity-v1.0",
          "market":{"indices":[],"breadth":0,"valuation":0,"risk":"数据不足"},"stocks":[],
          "validation":{"annualReturn":0,"maxDrawdown":0,"winRate":0,"excessReturn":0,"period":"尚未完成滚动回测"},
          "sources":[{"name":"分析快照","state":"offline","detail":"尚未生成盘后评分"}]}
    payload = json.loads(snapshot.read_text(encoding="utf-8")); payload["mode"] = "live"; payload["dataMode"] = "official"
    payload["asOfDate"] = payload.get("asOfDate") or str(payload.get("updatedAt", ""))[:10] or None
    payload["liveQuoteTime"] = None
    wanted = [value for value in symbols.split(",") if re.fullmatch(r"[036]\d{5}", value or "")][:50]
    try:
        quotes = {q["code"]: q for q in _live_quotes(wanted or DEFAULT_INTRADAY_SYMBOLS)}
        for stock in payload.get("stocks", []):
            if stock["code"] in quotes: stock.update(quotes[stock["code"]])
        payload["liveQuoteSymbols"] = wanted or DEFAULT_INTRADAY_SYMBOLS
        payload["liveQuoteAt"] = _now(); payload["liveQuoteTime"] = payload["liveQuoteAt"]
    except Exception as exc:
        payload.setdefault("sources", []).append({"name":"AKShare盘中行情","state":"offline","detail":type(exc).__name__})
    for stock in payload.get("stocks", []): stock["rating"] = rating_for(int(stock["score"]))
    return payload

@app.get("/api/quant/backtest")
def backtest(initial_cash: float = Query(100_000, ge=10_000, le=10_000_000),
             days: int = Query(365, ge=90, le=1095),
             holdings: int = Query(5, ge=1, le=20),
             min_score: int = Query(70, ge=0, le=100),
             min_confidence: int = Query(70, ge=0, le=100),
             max_per_industry: int = Query(2, ge=1, le=10),
             commission_rate: float = Query(0.0003, ge=0, le=0.01),
             stamp_tax_rate: float = Query(0.0005, ge=0, le=0.01),
             record: bool = Query(False)):
    """Auditable walk-forward simulation based only on persisted score snapshots."""
    result = run_walk_forward(DATA_ROOT, initial_cash=initial_cash, days=days, holdings=holdings,
        min_score=min_score, min_confidence=min_confidence, max_per_industry=max_per_industry,
        commission_rate=commission_rate, stamp_tax_rate=stamp_tax_rate)
    if record and result.get("status") != "insufficient":
        from .local_db import record_backtest_run
        parameters = {"trigger": "api", "initialCash": initial_cash, "days": days, "holdings": holdings,
            "minScore": min_score, "minConfidence": min_confidence, "maxPerIndustry": max_per_industry,
            "commissionRate": commission_rate, "stampTaxRate": stamp_tax_rate}
        result["runId"] = record_backtest_run(DATA_ROOT, result, parameters)
    return result

@app.get("/api/quant/backtest/history")
def backtest_history(limit: int = Query(20, ge=1, le=100)):
    """Past backtest runs so parameter variants can be compared over time."""
    from .local_db import recent_backtest_runs
    return {"items": recent_backtest_runs(DATA_ROOT, limit=limit)}

@app.get("/api/quant/factors/ic")
def factor_ic(horizon: int = Query(5, ge=1, le=20)):
    """Rank-IC effectiveness report for every scoring factor (cached per day+horizon)."""
    global _factor_ic_cache
    from .factor_lab import run_factor_ic
    cache_key = (_now()[:10], horizon)
    if _factor_ic_cache.get("key") != cache_key:
        _factor_ic_cache["key"] = cache_key
        _factor_ic_cache["value"] = run_factor_ic(DATA_ROOT, horizon=horizon)
    return _factor_ic_cache["value"]

_factor_ic_cache: dict = {}

@app.get("/api/quant/pipeline/status")
def pipeline_status():
    """Read-only pipeline health panel: last sync, coverage, failures, validation state."""
    from .local_db import connect_database
    status: dict = {"dataRoot": str(DATA_ROOT)}
    try:
        status["latestAttempt"] = json.loads(
            (DATA_ROOT / "latest-sync-attempt.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        status["latestAttempt"] = None
    snapshot = DATA_ROOT / "latest-dashboard.json"
    if snapshot.exists():
        try:
            payload = json.loads(snapshot.read_text(encoding="utf-8"))
            status["snapshot"] = {"updatedAt": payload.get("updatedAt"), "mode": payload.get("mode"),
                "modelVersion": payload.get("modelVersion"), "paramFingerprint": payload.get("paramFingerprint"),
                "stockCount": len(payload.get("stocks", [])),
                "validation": payload.get("validation"),
                "sources": payload.get("sources", [])}
        except (OSError, ValueError):
            status["snapshot"] = None
    meta_path = DATA_ROOT / "raw" / "collection-meta.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            status["collection"] = {"collectedAt": meta.get("collectedAt"),
                "spotSource": meta.get("spotSource"), "historySource": meta.get("historySource"),
                "financialSource": meta.get("financialSource"), "symbols": meta.get("symbols"),
                "failedCount": len(meta.get("failures", [])),
                "valuationBackfilled": meta.get("valuationBackfilled", False),
                "financialHistoryQuarters": meta.get("financialHistoryQuarters", 0),
                "recentFailures": meta.get("failures", [])[:10]}
        except (OSError, ValueError):
            status["collection"] = None
    try:
        db = connect_database(DATA_ROOT)
        try:
            row = db.execute("""select started_at, completed_at, status, trade_date, expected_count,
                                collected_count, failed_count, coverage, error_message
                                from sync_runs order by started_at desc limit 1""").fetchone()
            if row:
                status["lastSyncRun"] = {"startedAt": str(row[0]), "completedAt": str(row[1]), "status": row[2],
                    "tradeDate": str(row[3]), "expectedCount": row[4], "collectedCount": row[5],
                    "failedCount": row[6], "coverage": row[7], "errorMessage": row[8]}
            status["db"] = {"scoreDays": db.execute("select count(distinct trade_date) from daily_scores").fetchone()[0],
                "backtestRuns": db.execute("select count(*) from backtest_runs").fetchone()[0],
                "riskEvents": db.execute("select count(*) from risk_events").fetchone()[0]}
        finally:
            db.close()
    except Exception as exc:
        status["db"] = {"error": type(exc).__name__}
    return status

@app.get("/api/quant/screener")
def screener(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
             sort_field: str = "score", sort_direction: str = "desc", industries: str = "",
             boards: str = "", symbols: str = "", include_excluded: bool = False, query: str = "",
             ranges: str = "{}"):
    """Filter the audited after-close snapshot with deterministic pagination."""
    from .screener import screen_stocks
    snapshot = DATA_ROOT / "latest-dashboard.json"
    if not snapshot.exists():
        raise HTTPException(status_code=503, detail="尚未生成盘后评分快照")
    payload = json.loads(snapshot.read_text(encoding="utf-8"))
    try:
        parsed = json.loads(ranges)
        if not isinstance(parsed, dict):
            raise ValueError("ranges 必须是对象")
        normalized = {}
        for field, bounds in parsed.items():
            if not isinstance(bounds, list) or len(bounds) != 2:
                raise ValueError(f"{field} 范围格式错误")
            normalized[field] = tuple(None if value in (None, "") else float(value) for value in bounds)
        items, total = screen_stocks(payload.get("stocks", []), ranges=normalized,
            industries={v for v in industries.split(",") if v} or None,
            boards={v for v in boards.split(",") if v} or None,
            symbols={v for v in symbols.split(",") if v} if symbols else None,
            include_excluded=include_excluded, query=query, sort_field=sort_field,
            sort_direction=sort_direction, page=page, page_size=page_size)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"items": items, "total": total, "page": page, "pageSize": page_size,
            "tradeDate": payload.get("asOfDate") or str(payload.get("updatedAt", ""))[:10], "modelVersion": payload.get("modelVersion")}

def _number(value):
    """Return JSON-safe numeric values from pandas/numpy scalars."""
    import pandas as pd
    if value is None or pd.isna(value):
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None

def _compute_stock_detail(symbol: str, cache_day: str):
    """Heavy parquet + indicator computation; cached per symbol per day."""
    import math
    import pandas as pd

    history_path = DATA_ROOT / "raw" / "history" / f"{symbol}.parquet"
    if not history_path.exists():
        raise HTTPException(status_code=404, detail="该股票暂无历史行情")

    history = pd.read_parquet(history_path).copy()
    history["date"] = pd.to_datetime(history["date"], errors="coerce")
    for column in ("open", "high", "low", "close", "volume", "amount", "turnover", "turn"):
        if column in history:
            history[column] = pd.to_numeric(history[column], errors="coerce")
    history = history.dropna(subset=["date", "close"]).sort_values("date")
    if "tradestatus" in history:
        history = history[history["tradestatus"].astype(str) == "1"]
    if history.empty:
        raise HTTPException(status_code=404, detail="该股票暂无有效交易记录")

    close = history["close"]
    for days in (5, 20, 60, 120, 250):
        history[f"ma{days}"] = close.rolling(days).mean()
    returns = close.pct_change().dropna()
    drawdown = close / close.cummax() - 1
    first, last = history.iloc[0], history.iloc[-1]

    bars = []
    for row in history.tail(900).itertuples(index=False):
        bars.append({
            "date": row.date.date().isoformat(), "open": _number(getattr(row, "open", None)),
            "high": _number(getattr(row, "high", None)), "low": _number(getattr(row, "low", None)),
            "close": _number(row.close), "volume": _number(getattr(row, "volume", None)),
            "amount": _number(getattr(row, "amount", None)),
            "turnover": _number(getattr(row, "turn", getattr(row, "turnover", None))),
            **{f"ma{days}": _number(getattr(row, f"ma{days}", None)) for days in (5, 20, 60, 120, 250)},
        })

    financial_rows = []
    financial_path = DATA_ROOT / "raw" / "financial.parquet"
    if financial_path.exists():
        financial = pd.read_parquet(financial_path)
        financial = financial[financial["code"].astype(str).str.zfill(6) == symbol]
        sort_column = "report_date" if "report_date" in financial else "publish_date"
        if sort_column in financial:
            financial = financial.sort_values(sort_column, ascending=False)
        for row in financial.head(12).to_dict("records"):
            financial_rows.append({
                "reportDate": str(row.get("report_date") or ""), "publishDate": str(row.get("publish_date") or ""),
                "revenue": _number(row.get("revenue")), "revenueGrowth": _number(row.get("revenue_growth")),
                "profit": _number(row.get("profit")), "profitGrowth": _number(row.get("profit_growth")),
                "eps": _number(row.get("eps")), "bps": _number(row.get("bps")), "roe": _number(row.get("roe")),
                "grossMargin": _number(row.get("gross_margin")), "cashflowPerShare": _number(row.get("cashflow_ps")),
            })

    stock = None
    snapshot = DATA_ROOT / "latest-dashboard.json"
    if snapshot.exists():
        payload = json.loads(snapshot.read_text(encoding="utf-8"))
        stock = next((item for item in payload.get("stocks", []) if item.get("code") == symbol), None)
    stats = {
        "startDate": first.date.date().isoformat(), "endDate": last.date.date().isoformat(),
        "tradingDays": len(history), "periodReturn": _number(last.close / first.close - 1),
        "return1y": _number(last.close / close.iloc[-min(240, len(close))] - 1),
        "maxDrawdown": _number(drawdown.min()),
        "annualVolatility": _number(returns.tail(250).std() * math.sqrt(250)) if len(returns) else None,
        "high": _number(history["high"].max() if "high" in history else close.max()),
        "low": _number(history["low"].min() if "low" in history else close.min()),
        "averageAmount20": _number(history["amount"].tail(20).mean()) if "amount" in history else None,
    }
    return {"symbol": symbol, "stock": stock, "stats": stats, "bars": bars,
            "financials": financial_rows, "dataScope": "本地已下载行情，最多近 900 个交易日；不代表上市以来"}

_stock_detail_cache: dict = {}

@app.get("/api/quant/stocks/{symbol}")
def stock_detail(symbol: str):
    """Serve one stock's locally-audited price and financial detail (cached per day)."""
    if not re.fullmatch(r"[036]\d{5}", symbol):
        raise HTTPException(status_code=400, detail="股票代码格式错误")
    cache_day = _now()[:10]
    if symbol not in _stock_detail_cache or _stock_detail_cache[symbol][0] != cache_day:
        _stock_detail_cache[symbol] = (cache_day, _compute_stock_detail(symbol, cache_day))
    return _stock_detail_cache[symbol][1]
