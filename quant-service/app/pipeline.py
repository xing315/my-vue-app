from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from collections import defaultdict

from .config import (MIN_AVG_AMOUNT_20, MIN_COVERAGE, MIN_HISTORY_DAYS, MODEL_VERSION,
                     param_fingerprint)
from .indicators import dimension_scores, history_features
from .providers import AkshareProvider, BaoStockProvider, latest_expected_report_day
from .scoring import score_stock, suggested_position

TZ = ZoneInfo("Asia/Shanghai")

INDEX_WATCHLIST = ("上证指数", "沪深300", "中证500", "中证1000", "创业板指")

def configure_network():
    """Public data endpoints often fail through a macOS HTTP proxy.

    Default to direct connections. Set QUANT_USE_SYSTEM_PROXY=1 when the local
    network genuinely requires its configured proxy.
    """
    if os.getenv("QUANT_USE_SYSTEM_PROXY") == "1": return
    for key in ("HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy"):
        os.environ.pop(key, None)
    os.environ["NO_PROXY"] = "*"; os.environ["no_proxy"] = "*"

def finite(value, default=None):
    try:
        number = float(value)
        return number if np.isfinite(number) else default
    except (TypeError, ValueError): return default

def error_detail(exc: Exception) -> str:
    """Keep fallback logs actionable without dumping a multi-page traceback."""
    message = " ".join(str(exc).split())
    return f"{type(exc).__name__}: {message[:240]}" if message else type(exc).__name__

def cached_financial(raw: Path, report_day: str) -> tuple[pd.DataFrame, str] | None:
    """Reuse an already collected reporting period instead of refetching 5k stocks."""
    data_path = raw / "financial.parquet"
    meta_path = raw / "collection-meta.json"
    if not data_path.exists() or not meta_path.exists(): return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if str(meta.get("reportDate")) != str(report_day): return None
        frame = pd.read_parquet(data_path)
        if frame.empty: return None
        source = str(meta.get("financialSource") or "local-cache").split(" (cached)", 1)[0]
        return frame, source
    except (OSError, ValueError, TypeError):
        return None

def quarter_end_days(report_day: str, count: int = 8) -> list[str]:
    """Report-period keys (YYYYMMDD) ending at `report_day` and stepping back quarters."""
    year, month = int(report_day[:4]), int(report_day[4:6])
    result: list[str] = []
    while len(result) < count:
        if month <= 3: end = f"{year}0331"
        elif month <= 6: end = f"{year}0630"
        elif month <= 9: end = f"{year}0930"
        else: end = f"{year}1231"
        if end not in result: result.append(end)
        month -= 3
        if month < 1: month += 12; year -= 1
    return result

def collect_financial_history(ak: AkshareProvider, raw: Path, report_day: str, current: pd.DataFrame | None) -> int:
    """Bulk-fetch the last 8 reporting quarters once each, cached per quarter."""
    directory = raw / "financial_history"; directory.mkdir(parents=True, exist_ok=True)
    fetched = 0
    for report in quarter_end_days(report_day, 8):
        target = directory / f"{report}.parquet"
        if target.exists(): continue
        if report == report_day and current is not None and not current.empty:
            current.to_parquet(target, index=False); continue
        try:
            frame = ak.financial_report(report)
            if frame.empty:
                print(f"财务历史 {report}: 空数据，跳过", flush=True); continue
            frame.to_parquet(target, index=False); fetched += 1
            print(f"财务历史 {report}: {len(frame)} 条", flush=True)
        except Exception as exc:
            print(f"财务历史 {report} 拉取失败: {error_detail(exc)}", flush=True)
    return fetched

def refresh_industry_map(provider: BaoStockProvider, raw: Path, max_age_days: int = 7) -> pd.DataFrame:
    """SW level-1 industry map, refreshed weekly; last good copy survives outages."""
    path = raw / "industry_map.parquet"
    if path.exists():
        age = date.today() - date.fromtimestamp(path.stat().st_mtime)
        if age.days < max_age_days:
            return pd.read_parquet(path)
    try:
        frame = provider.industries()
        frame.to_parquet(path, index=False)
        print(f"行业映射更新: {len(frame)} 只", flush=True)
        return frame
    except Exception as exc:
        print(f"行业映射更新失败，沿用旧版: {error_detail(exc)}", flush=True)
        return pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["code", "sw_industry"])

def refresh_indices(ak: AkshareProvider, raw: Path) -> dict:
    """Close snapshot for a few headline indices; market cards should not need demo data."""
    path = raw / "indices.json"
    try:
        import akshare as ak_real
        frame = ak_real.stock_zh_index_spot_em(symbol="沪深重要指数")
        rows = []
        for row in frame.to_dict("records"):
            name = str(row.get("名称") or "")
            if name not in INDEX_WATCHLIST: continue
            rows.append({"name": name, "code": str(row.get("代码") or ""),
                "price": finite(row.get("最新价")), "change": finite(row.get("涨跌幅"))})
        if rows:
            payload = {"fetchedAt": datetime.now(TZ).isoformat(), "indices": rows}
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            return payload
    except Exception as exc:
        print(f"指数快照获取失败: {error_detail(exc)}", flush=True)
    if path.exists():
        try: return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError): pass
    return {"fetchedAt": None, "indices": []}

def backfill_valuations(spot: pd.DataFrame, raw: Path, source: str) -> tuple[pd.DataFrame, bool]:
    """When the live source lacks PE/PB (e.g. Sina), restore them from the last
    good snapshot so valuation factors do not silently die on fallback days."""
    valuation_cols = ["pe", "pb", "market_cap", "float_cap"]
    needed = [col for col in ("pe", "pb") if col not in spot or spot[col].isna().all()]
    if not needed: return spot, False
    previous_path = raw / "spot.parquet"
    if not previous_path.exists(): return spot, False
    try:
        previous = pd.read_parquet(previous_path)
    except Exception:
        return spot, False
    if "pe" not in previous or previous["pe"].notna().sum() == 0:
        return spot, False
    for col in valuation_cols:
        if col not in previous.columns: continue
        filled = previous[["code", col]].dropna().drop_duplicates("code")
        spot = spot.drop(columns=[col], errors="ignore").merge(filled, on="code", how="left")
    print("行情来源缺少估值字段，已用上一快照回填 pe/pb/市值", flush=True)
    return spot, True

def reasons(row) -> tuple[str, str]:
    positives, risks = [], []
    if row.quality_n >= .7: positives.append("盈利质量位于全市场较高分位")
    if row.growth_n >= .7: positives.append("营收与利润增速相对突出")
    if row.valuation_n >= .7: positives.append("估值处于相对有利分位")
    if row.trend_n >= .7: positives.append("半年至一年中期趋势较强")
    if row.risk_n < .35: risks.append("历史波动或回撤偏高")
    if row.valuation_n < .35: risks.append("估值安全边际不足")
    if row.growth_n < .35: risks.append("增长指标弱于市场中位数")
    return ("；".join(positives[:3]) or "当前指标未形成明显的中长线优势",
            "；".join(risks[:3]) or "若盈利趋势或行业景气转弱，当前结论可能失效")

def append_spot_bar(path: Path, row, trading_day: date) -> bool:
    """Append today's already-fetched quote instead of requesting history again."""
    close=finite(getattr(row,"price",None))
    amount=finite(getattr(row,"amount",None))
    if close is None or amount is None or amount <= 0: return False
    change=finite(getattr(row,"change",None))
    preclose=finite(getattr(row,"preclose",None))
    if preclose is None and change is not None and change != -100:
        preclose=close/(1+change/100)
    bar=pd.DataFrame([{"date":pd.Timestamp(trading_day),"open":finite(getattr(row,"open",None),close),
      "high":finite(getattr(row,"high",None),close),"low":finite(getattr(row,"low",None),close),
      "close":close,"preclose":preclose,"volume":finite(getattr(row,"volume",None)),"amount":amount,
      "turn":finite(getattr(row,"turnover",None)),"pctChg":change,"tradestatus":"1","isST":"0"}])
    old=pd.read_parquet(path)
    old["date"]=pd.to_datetime(old["date"],errors="coerce")
    combined=pd.concat([old,bar],ignore_index=True,sort=False).dropna(subset=["date"])
    combined=combined.drop_duplicates("date",keep="last").sort_values("date")
    combined.to_parquet(path,index=False)
    return True

def financial_trends(history_dir: Path, symbols: list[str]) -> pd.DataFrame:
    """Per-symbol multi-quarter aggregates: ROE year-over-year trend, margin
    change and revenue-growth stability from the cached quarterly bulk files."""
    files = sorted((history_dir).glob("*.parquet"))
    if not files:
        return pd.DataFrame(columns=["code", "roe_trend", "margin_change", "revenue_growth_std", "quarters_available"])
    frames = []
    for path in files:
        try:
            frame = pd.read_parquet(path, columns=["code", "report_date", "roe", "gross_margin", "revenue_growth"])
            frame["report_date"] = frame["report_date"].astype(str).str[:8]
            frames.append(frame)
        except Exception:
            continue
    if not frames:
        return pd.DataFrame(columns=["code", "roe_trend", "margin_change", "revenue_growth_std", "quarters_available"])
    all_quarters = pd.concat(frames, ignore_index=True)
    all_quarters["roe"] = pd.to_numeric(all_quarters["roe"], errors="coerce")
    all_quarters["gross_margin"] = pd.to_numeric(all_quarters["gross_margin"], errors="coerce")
    all_quarters["revenue_growth"] = pd.to_numeric(all_quarters["revenue_growth"], errors="coerce")
    all_quarters = all_quarters.dropna(subset=["report_date"]).drop_duplicates(["code", "report_date"])
    all_quarters = all_quarters[all_quarters["code"].isin(set(symbols))]
    if all_quarters.empty:
        return pd.DataFrame(columns=["code", "roe_trend", "margin_change", "revenue_growth_std", "quarters_available"])
    all_quarters = all_quarters.sort_values(["code", "report_date"])
    grouped = all_quarters.groupby("code")
    latest_quarter = grouped.tail(1).set_index("code")
    result = pd.DataFrame(index=latest_quarter.index)
    result["quarters_available"] = grouped.size()
    # 同期（4 个报告期之前）的 ROE、上一期毛利率、近 4 期营收增速波动
    def value_n_quarters_ago(stock: pd.DataFrame, n: int, column: str):
        if len(stock) <= n or pd.isna(stock[column].iloc[-1 - n]): return np.nan
        return stock[column].iloc[-1 - n]
    trends = []
    margins = []
    growth_stds = []
    for _, stock in grouped:
        trends.append(value_n_quarters_ago(stock, 4, "roe"))
        margins.append(value_n_quarters_ago(stock, 1, "gross_margin"))
        growth_stds.append(stock["revenue_growth"].tail(4).std())
    trend_frame = pd.DataFrame({
        "roe_year_ago": pd.Series(trends, index=grouped.size().index),
        "margin_prev": pd.Series(margins, index=grouped.size().index),
        "revenue_growth_std": pd.Series(growth_stds, index=grouped.size().index)})
    result = result.join(trend_frame)
    result["roe_trend"] = latest_quarter["roe"] - result["roe_year_ago"]
    result["margin_change"] = latest_quarter["gross_margin"] - result["margin_prev"]
    return result.reset_index().rename(columns={"index": "code"})

def collect(data_root: Path, limit: int | None = None) -> Path:
    configure_network()
    raw = data_root / "raw"; history_dir = raw / "history"
    raw.mkdir(parents=True, exist_ok=True); history_dir.mkdir(parents=True, exist_ok=True)
    ak = AkshareProvider(); provider = BaoStockProvider()
    # Eastmoney's unofficial push2 endpoint frequently resets connections.
    # Use the stable Sina market snapshot first; Eastmoney remains a fallback.
    try:
        spot = ak.spot_sina(); spot_source = "Sina"
    except Exception as exc:
        print(f"新浪行情不可用，切换东方财富: {error_detail(exc)}", flush=True)
        try:
            spot = ak.spot(); spot_source = "AKShare-Eastmoney"
        except Exception as eastmoney_exc:
            print(f"东方财富行情不可用，切换 BaoStock: {error_detail(eastmoney_exc)}",flush=True)
            spot = provider.universe(); spot_source = "BaoStock"
    spot = spot[spot.code.str.match(r"^[036]\d{5}$")].drop_duplicates("code")
    if limit: spot = spot.head(limit)
    spot, valuation_backfilled = backfill_valuations(spot, raw, spot_source)
    report_day = latest_expected_report_day(date.today())
    financial_cache = cached_financial(raw, report_day)
    if financial_cache:
        financial, cached_source = financial_cache
        financial_source = f"{cached_source} (cached)"
        print(f"财务缓存命中: {report_day}，跳过重复拉取", flush=True)
    else:
        try:
            financial = ak.financial_report(report_day); financial_source = "AKShare-Eastmoney"
        except Exception as exc:
            print(f"东方财富财务不可用，切换新浪: {error_detail(exc)}", flush=True)
            financial = ak.financial_many_sina(spot.code.tolist(),date.today().year-3)
            financial_source = "Sina" if not financial.empty else "unavailable"
    spot.to_parquet(raw / "spot.parquet", index=False)
    financial.to_parquet(raw / "financial.parquet", index=False)
    history_quarters = collect_financial_history(ak, raw, report_day,
        financial if financial_source.startswith("AKShare") else None)
    industry_map = refresh_industry_map(provider, raw)
    symbols = spot.code.tolist(); today=date.today()
    try:
        days=[day for day in ak.trading_days() if day <= today]
        end=max(days)
        if end == today and datetime.now(TZ).time() < datetime.strptime("15:05","%H:%M").time():
            end=max(day for day in days if day < today)
    except Exception as exc:
        end=today
        print(f"交易日历不可用，按当天检查: {type(exc).__name__}",flush=True)
    previous=max((day for day in days if day < end),default=None) if 'days' in locals() else None
    default_start = end - timedelta(days=900)
    groups=defaultdict(list); cached_count=0; cache_errors=0
    spot_appended=0; spot_rows={row.code:row for row in spot.itertuples()}
    for symbol in symbols:
        path=history_dir/f"{symbol}.parquet"; symbol_start=default_start
        if path.exists():
            try:
                cached=pd.read_parquet(path,columns=["date"])
                if "date" in cached.columns:
                    # 尝试多种日期格式兼容
                    last=pd.to_datetime(cached["date"],errors="coerce").max()
                    if pd.notna(last) and last.year > 2000:
                        symbol_start=last.date()+timedelta(days=1)
                        # 盘后 spot 已包含今日 OHLC，常规日更无需再逐只请求历史接口。
                        if end == today and last.date() == previous:
                            if symbol in spot_rows and append_spot_bar(path,spot_rows[symbol],end):
                                symbol_start=end+timedelta(days=1); spot_appended+=1
                    else:
                        cache_errors+=1
                else:
                    cache_errors+=1
            except Exception:
                cache_errors+=1
        if symbol_start<=end: groups[symbol_start].append(symbol)
        else: cached_count+=1
    if cache_errors>0: print(f"缓存检查: {cache_errors} 只股票缓存异常，将全量拉取", flush=True)
    print(f"缓存检查: {cached_count} 只本地已就绪(其中 {spot_appended} 只追加当日行情), {sum(len(v) for v in groups.values())} 只需补历史", flush=True)
    def grouped(iterator_factory):
        for group_start,group_symbols in groups.items():
            yield from iterator_factory(group_symbols,group_start,end)
    def save_histories(iterator, source):
        failed=[]; succeeded=cached_count
        for idx, (symbol, frame, error) in enumerate(iterator, 1):
            if error or frame.empty: failed.append({"code":symbol,"error":error or "empty"})
            else:
                path=history_dir/f"{symbol}.parquet"
                # 统一date列为Timestamp类型，避免datetime.date与Timestamp混排报错
                if "date" in frame.columns:
                    frame["date"]=pd.to_datetime(frame["date"],errors="coerce")
                if path.exists():
                    old=pd.read_parquet(path)
                    if "date" in old.columns:
                        old["date"]=pd.to_datetime(old["date"],errors="coerce")
                    combined=pd.concat([old,frame],ignore_index=True,sort=False)
                    if "date" in combined.columns:
                        combined=combined.dropna(subset=["date"])
                        combined=combined.drop_duplicates("date",keep="last").sort_values("date")
                    frame=combined
                frame.to_parquet(path,index=False); succeeded += 1
            if idx % 100 == 0 or idx == sum(map(len,groups.values())): print(f"{source} history {idx}/{sum(map(len,groups.values()))} (+{cached_count} cached)", flush=True)
        return succeeded, failed
    if not groups:
        history_source="local-cache"; succeeded=cached_count; failures=[]
    else:
        try:
            history_source = "BaoStock"
            # Different cache gaps may have different start dates, but BaoStock only
            # needs one authenticated socket session for the whole incremental run.
            succeeded, failures = save_histories(provider.history_groups(groups.items(), end), history_source)
        except Exception as exc:
            print(f"BaoStock 历史行情不可用，切换新浪: {type(exc).__name__}", flush=True)
            history_source = "Sina"
            succeeded, failures = save_histories(grouped(ak.history_many_sina), history_source)
    if succeeded == 0:
        raise ConnectionError("两个历史行情源均不可用，未发布评分快照")
    indices = refresh_indices(ak, raw)
    (raw / "collection-meta.json").write_text(json.dumps({"collectedAt":datetime.now(TZ).isoformat(),"reportDate":report_day,"symbols":len(symbols),"failures":failures,"spotSource":spot_source,"financialSource":financial_source,"historySource":history_source,"valuationBackfilled":valuation_backfilled,"financialHistoryQuarters":history_quarters,"industryMapRows":len(industry_map),"indices":indices},ensure_ascii=False,indent=2),encoding="utf-8")
    return raw

def build(data_root: Path, min_coverage: float = MIN_COVERAGE) -> Path:
    raw=data_root/"raw"; history_dir=raw/"history"
    spot=pd.read_parquet(raw/"spot.parquet"); financial=pd.read_parquet(raw/"financial.parquet")
    meta=json.loads((raw/"collection-meta.json").read_text(encoding="utf-8"))
    trends = financial_trends(raw / "financial_history", spot.code.tolist())
    features=[]
    history_dates = []
    for symbol in spot.code:
        path=history_dir/f"{symbol}.parquet"
        if path.exists():
            frame = pd.read_parquet(path)
            features.append({"code": symbol, **history_features(frame)})
            latest = pd.to_datetime(frame["date"], errors="coerce").max()
            if pd.notna(latest):
                history_dates.append(latest.date().isoformat())
    if not history_dates:
        raise RuntimeError("无法从历史行情确定快照交易日")
    trade_date = max(history_dates)
    history=pd.DataFrame(features)
    coverage=len(history)/max(1,len(spot))
    if coverage < min_coverage: raise RuntimeError(f"历史数据覆盖率 {coverage:.1%} 低于发布阈值 {min_coverage:.1%}")
    merged=spot.merge(financial,on="code",how="left",suffixes=("","_fin")).merge(history,on="code",how="left")
    if not trends.empty:
        merged=merged.merge(trends,on="code",how="left")
    for target, fallback in [("price","history_price"),("change","history_change"),("turnover","history_turnover"),("pe","history_pe"),("pb","history_pb")]:
        if fallback in merged:
            merged[target] = pd.to_numeric(merged.get(target),errors="coerce").fillna(merged[fallback])
    industry_map = raw / "industry_map.parquet"
    if industry_map.exists():
        mapping = pd.read_parquet(industry_map)
        mapping = mapping[mapping["sw_industry"].astype(str).str.strip() != ""]
        merged = merged.drop(columns=["sw_industry"], errors="ignore").merge(mapping, on="code", how="left")
        has_map = merged["sw_industry"].notna()
        merged.loc[has_map, "industry"] = merged.loc[has_map, "sw_industry"]
    scored=dimension_scores(merged)
    published=[]
    for row in scored.itertuples():
        exclusions=[]; name=str(row.name)
        if "ST" in name.upper() or "退" in name: exclusions.append("ST或退市风险")
        if getattr(row,"history_days",0)<MIN_HISTORY_DAYS: exclusions.append("上市或有效历史不足一年")
        if finite(getattr(row,"avg_amount_20",None),0)<MIN_AVG_AMOUNT_20: exclusions.append("流动性过低")
        if not getattr(row,"trading",True): exclusions.append("当前停牌")
        dims={k:finite(getattr(row,f"{k}_n",None),0) for k in ("quality","growth","valuation","trend","risk","liquidity")}
        completeness=sum(finite(getattr(row,c,None)) is not None for c in ("roe","revenue_growth","profit_growth","pe","pb","return_1y","volatility","avg_amount_20"))/8
        result=score_stock(dims,completeness,exclusions)
        pos=suggested_position(result.score,result.confidence,finite(getattr(row,"volatility",None),1),result.excluded)
        reason,counter=reasons(row)
        industry=getattr(row,"industry",None)
        if not isinstance(industry,str) or not industry.strip(): industry="未分类"
        metrics={"roe":finite(getattr(row,"roe",None)),"grossMargin":finite(getattr(row,"gross_margin",None)),
          "revenueGrowth":finite(getattr(row,"revenue_growth",None)),"profitGrowth":finite(getattr(row,"profit_growth",None)),
          "cashflowPerShare":finite(getattr(row,"cashflow_ps",None)),"return1y":finite(getattr(row,"return_1y",None)),
          "maxDrawdown":finite(getattr(row,"max_drawdown",None)),"volatility":finite(getattr(row,"volatility",None)),
          "ma20Ratio":finite(getattr(row,"ma20_ratio",None)),"ma60Ratio":finite(getattr(row,"ma60_ratio",None)),
          "rsi14":finite(getattr(row,"rsi14",None)),"volumeRatio20":finite(getattr(row,"volume_ratio_20",None)),
          "averageAmount20":finite(getattr(row,"avg_amount_20",None)),
          "roeTrend":finite(getattr(row,"roe_trend",None)),"marginChange":finite(getattr(row,"margin_change",None)),
          "revenueGrowthStd":finite(getattr(row,"revenue_growth_std",None))}
        published.append({"code":row.code,"name":name,"industry":industry,"price":finite(row.price,0),"change":finite(getattr(row,"change",0),0),"score":result.score,"confidence":result.confidence,
          "quality":round(dims["quality"]*25),"growth":round(dims["growth"]*20),"valuation":round(dims["valuation"]*20),"trend":round(dims["trend"]*15),"risk":round(dims["risk"]*10),"liquidity":round(dims["liquidity"]*10),"position":list(pos),"pe":finite(getattr(row,"pe",None)),"pb":finite(getattr(row,"pb",None)),"reportDate":str(getattr(row,"report_date","")),"reason":reason,"counter":counter,"flags":exclusions})
        published[-1]["metrics"] = metrics
    published.sort(key=lambda x:(x["score"],x["confidence"]),reverse=True)
    eligible=[s for s in published if not s["flags"]]
    changes=pd.to_numeric(spot.change,errors="coerce")
    breadth=round(float((changes>0).mean()*100)) if len(changes) else 0
    pe_rank=pd.to_numeric(spot.get("pe"),errors="coerce").rank(pct=True).median()
    valuation=round(float(pe_rank*100)) if pd.notna(pe_rank) else 0
    risk_level = "谨慎" if breadth <= 40 else "积极" if breadth >= 60 else "中性"
    indices_meta = meta.get("indices") or {}
    release_mode="live" if len(spot)>=1000 else "preview"
    payload={"mode":release_mode,"asOfDate":trade_date,"updatedAt":datetime.now(TZ).isoformat(),"modelVersion":MODEL_VERSION,
      "paramFingerprint":param_fingerprint(),
      "market":{"indices":indices_meta.get("indices",[]),"breadth":breadth,"valuation":valuation,"risk":risk_level},
      "stocks":published,
      "validation":{"annualReturn":0,"maxDrawdown":0,"winRate":0,"excessReturn":0,"period":"滚动回测待生成"},
      "sources":[{"name":meta.get("historySource","历史行情"),"state":"ready","detail":f"复权日线覆盖 {coverage:.1%}"},{"name":meta.get("financialSource","财务数据"),"state":"ready","detail":f"行情来源 {meta.get('spotSource','unknown')}；财务历史 {meta.get('financialHistoryQuarters',0)} 个新增报告期"},{"name":"数据质量","state":"ready","detail":f"已评分 {len(published)} 只"}]}
    if meta.get("valuationBackfilled"):
        payload["sources"].append({"name":"估值数据","state":"degraded","detail":"行情源当日缺少 pe/pb，已回填上一快照估值"})
    target=data_root/"latest-dashboard.json"
    previous_payload=None
    if target.exists():
        try: previous_payload=json.loads(target.read_text(encoding="utf-8"))
        except (OSError,ValueError): previous_payload=None
    from .recommendations import build_recommendations
    payload["recommendations"] = build_recommendations(data_root, payload)
    from .signals import build_signal_events
    from .local_db import recent_signal_events, append_signal_events
    recent = recent_signal_events(data_root, days=10)
    recent_keys = {(event.get("symbol"), event.get("signal_type"), str(event.get("trade_date") or "")[:10]) for event in recent}
    payload["signals"] = build_signal_events(payload, previous_payload, recent_events=recent)
    fresh = [event for event in payload["signals"] if (event["symbol"], event["signal_type"], event["trade_date"][:10]) not in recent_keys]
    append_signal_events(data_root, fresh)
    temp=data_root/"latest-dashboard.json.tmp"
    temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(temp,target)
    from .local_db import update_database
    try:
        db_result=update_database(data_root,payload,meta,risk_events=payload["signals"])
    except Exception as exc:
        if "Conflicting lock" not in str(exc): raise
        db_result={"status":"skipped","reason":"DuckDB 正被 DBeaver 占用"}
        print("DuckDB 正被 DBeaver 占用，本次跳过本地表写入；JSON 与线上发布继续",flush=True)
    from .paper_portfolio import update_paper_portfolio, public_account
    payload["paperPortfolio"] = public_account(update_paper_portfolio(data_root, payload))
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, target)
    # 评分快照入库后，用当前积累的真实快照历史滚动回测一次，替换 validation 占位符
    try:
        update_validation_with_backtest(data_root, target)
    except Exception as exc:
        print(f"validation 滚动回测失败，保留占位: {error_detail(exc)}", flush=True)
    print(f"published {target}: {len(published)} scored, {len(eligible)} eligible")
    print(f"DuckDB updated: {db_result}",flush=True)
    return target

def update_validation_with_backtest(data_root: Path, target: Path) -> None:
    from .backtest import run_walk_forward
    from .local_db import record_backtest_run
    result = run_walk_forward(data_root, initial_cash=100_000, days=365)
    payload = json.loads(target.read_text(encoding="utf-8"))
    if result.get("status") in ("complete", "provisional"):
        payload["validation"] = {"annualReturn": result.get("annualizedReturn") or 0,
            "maxDrawdown": result.get("maxDrawdown") or 0, "winRate": result.get("winRate") or 0,
            "excessReturn": result.get("excessReturn") or 0, "sharpe": result.get("sharpe"),
            "benchmarkReturn": result.get("benchmarkReturn"),
            "period": f"{result.get('startDate')} ~ {result.get('endDate')}（{result.get('availableDays')} 个评分交易日）",
            "status": result["status"], "message": result.get("message")}
        record_backtest_run(data_root, result, {"trigger": "pipeline", "initialCash": 100_000, "days": 365,
            "holdings": 5, "minScore": 70, "minConfidence": 70}, strategy_name="pipeline_daily")
    else:
        payload["validation"] = {"annualReturn": 0, "maxDrawdown": 0, "winRate": 0, "excessReturn": 0,
            "period": "滚动回测待生成", "status": "insufficient",
            "availableDays": result.get("availableDays", 0), "requiredDays": result.get("requiredDays", 200),
            "message": result.get("message")}
    temp = target.with_suffix(".json.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, target)

def run_full_sync(root, limit, min_coverage):
    from tempfile import NamedTemporaryFile

    root.mkdir(parents=True, exist_ok=True)
    status_path = root / "latest-sync-attempt.json"
    started_at = datetime.now(TZ).isoformat()
    stage = "collect"

    def record(status):
        with NamedTemporaryFile(mode="w", dir=root, encoding="utf-8", delete=False) as file:
            json.dump({"status": status, "stage": stage, "startedAt": started_at,
                       "updatedAt": datetime.now(TZ).isoformat()}, file)
        Path(file.name).replace(status_path)

    record("running")
    try:
        collect(root, limit)
        stage = "build"
        record("running")
        build(root, min_coverage)
        stage = "publish"
        record("running")
        publish_dashboard(root, required=os.getenv("QUANT_REQUIRE_SUPABASE_PUBLISH") == "1")
    except Exception:
        try:
            record("failed")
        except OSError:
            pass
        raise
    record("success")


def publish_dashboard(root, required):
    if os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        from .publisher import publish_file
        print(publish_file(root / "latest-dashboard.json"), flush=True)
    elif required:
        raise RuntimeError("发布需要 SUPABASE_URL 和 SUPABASE_SERVICE_ROLE_KEY")
    else:
        print("未配置 Supabase service_role，跳过线上发布", flush=True)


def main():
    parser=argparse.ArgumentParser(description="A股盘后数据与评分流水线")
    parser.add_argument("command",choices=["collect","build","db-init","publish","all","factor-ic"]); parser.add_argument("--data-root",default="data")
    parser.add_argument("--limit",type=int); parser.add_argument("--min-coverage",type=float,default=MIN_COVERAGE)
    args=parser.parse_args(); root=Path(args.data_root)
    if args.command == "factor-ic":
        from .factor_lab import run_factor_ic
        print(json.dumps(run_factor_ic(root), ensure_ascii=False, indent=2))
        return
    if args.command == "all":
        run_full_sync(root, args.limit, args.min_coverage)
        return
    if args.command == "collect": collect(root,args.limit)
    if args.command == "build": build(root,args.min_coverage)
    if args.command == "db-init":
        from .local_db import connect_database
        db=connect_database(root)
        print(db.execute("select count(*) from daily_bars").fetchone()[0] if "daily_bars" in [r[0] for r in db.execute("show tables").fetchall()] else 0)
        db.close()
    if args.command == "publish":
        publish_dashboard(root, required=True)

if __name__ == "__main__": main()
