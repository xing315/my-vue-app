from __future__ import annotations

from math import isfinite


SORT_FIELDS = {
    "score", "confidence", "quality", "growth", "valuation", "trend", "risk", "liquidity",
    "pe", "pb", "roe", "revenueGrowth", "profitGrowth", "return1y", "volatility", "averageAmount20",
}

RANGE_FIELDS = {
    "score", "confidence", "quality", "growth", "valuation", "trend", "risk", "liquidity",
    "pe", "pb", "roe", "grossMargin", "revenueGrowth", "profitGrowth", "cashflowPerShare",
    "price", "change", "return1y", "ma20Ratio", "ma60Ratio", "maxDrawdown", "volatility",
    "averageAmount20", "positionMax",
}


def value_for(stock: dict, field: str):
    if field == "price":
        return stock.get("price")
    if field == "change":
        return stock.get("change")
    if field == "positionMax":
        return (stock.get("position") or [0, 0])[1]
    if field in {"score", "confidence", "quality", "growth", "valuation", "trend", "risk", "liquidity", "pe", "pb"}:
        return stock.get(field)
    return (stock.get("metrics") or {}).get(field)


def board_for(code: str) -> str:
    if code.startswith("30"):
        return "chinext"
    if code.startswith("6"):
        return "sh"
    return "sz"


def screen_stocks(stocks: list[dict], *, ranges: dict[str, tuple[float | None, float | None]] | None = None,
                  industries: set[str] | None = None, boards: set[str] | None = None,
                  symbols: set[str] | None = None, include_excluded: bool = False,
                  query: str = "", sort_field: str = "score", sort_direction: str = "desc",
                  page: int = 1, page_size: int = 50) -> tuple[list[dict], int]:
    if sort_field not in SORT_FIELDS:
        raise ValueError("不支持的排序字段")
    if sort_direction not in {"asc", "desc"}:
        raise ValueError("排序方向必须是 asc 或 desc")
    if page < 1 or page_size < 1 or page_size > 100:
        raise ValueError("分页参数超出范围")
    ranges = ranges or {}
    unknown = set(ranges) - RANGE_FIELDS
    if unknown:
        raise ValueError(f"不支持的筛选字段: {','.join(sorted(unknown))}")
    for field, (minimum, maximum) in ranges.items():
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError(f"{field} 最小值不能大于最大值")

    wanted = query.strip().lower()
    result = []
    for stock in stocks:
        code = str(stock.get("code") or "")
        if wanted and wanted not in f"{code}{stock.get('name', '')}".lower():
            continue
        if industries and stock.get("industry") not in industries:
            continue
        if boards and board_for(code) not in boards:
            continue
        if symbols is not None and code not in symbols:
            continue
        if not include_excluded and stock.get("flags"):
            continue
        matched = True
        for field, (minimum, maximum) in ranges.items():
            raw = value_for(stock, field)
            try:
                value = float(raw)
            except (TypeError, ValueError):
                matched = False
                break
            if not isfinite(value) or (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
                matched = False
                break
        if matched:
            result.append(stock)

    reverse = sort_direction == "desc"
    def sort_key(stock):
        raw = value_for(stock, sort_field)
        try:
            value = float(raw)
            missing = not isfinite(value)
        except (TypeError, ValueError):
            value, missing = 0.0, True
        # Missing values are always last; code keeps pagination deterministic.
        return (missing, -value if reverse and not missing else value, str(stock.get("code") or ""))

    result.sort(key=sort_key)
    total = len(result)
    start = (page - 1) * page_size
    return result[start:start + page_size], total
