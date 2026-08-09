import pytest

from app.screener import screen_stocks


STOCKS = [
    {"code": "600001", "name": "沪市银行", "industry": "银行", "score": 80, "confidence": 75,
     "quality": 19, "pe": 8, "flags": [], "metrics": {"roe": 12, "return1y": .2}},
    {"code": "000001", "name": "深市银行", "industry": "银行", "score": 72, "confidence": 80,
     "quality": 16, "pe": 11, "flags": [], "metrics": {"roe": 10, "return1y": .1}},
    {"code": "300001", "name": "创业科技", "industry": "科技", "score": 90, "confidence": 88,
     "quality": 20, "pe": None, "flags": [], "metrics": {"roe": None, "return1y": .4}},
    {"code": "600002", "name": "风险股", "industry": "银行", "score": 39, "confidence": 90,
     "quality": 22, "pe": 4, "flags": ["ST或退市风险"], "metrics": {"roe": 20}},
]


def test_multiple_ranges_and_industry_are_and_conditions():
    rows, total = screen_stocks(STOCKS, industries={"银行"}, ranges={"score": (70, None), "pe": (None, 10)})
    assert total == 1 and rows[0]["code"] == "600001"


def test_industries_and_boards_use_or_within_same_group():
    rows, total = screen_stocks(STOCKS, industries={"银行", "科技"}, boards={"sz", "chinext"})
    assert total == 2 and {row["code"] for row in rows} == {"000001", "300001"}


def test_missing_value_does_not_match_active_range_and_excluded_is_optional():
    _, total = screen_stocks(STOCKS, ranges={"roe": (10, None)})
    assert total == 2
    _, included = screen_stocks(STOCKS, ranges={"roe": (10, None)}, include_excluded=True)
    assert included == 3


def test_sort_and_pagination_are_stable():
    rows, total = screen_stocks(STOCKS, sort_field="score", page=2, page_size=1)
    assert total == 3 and rows[0]["code"] == "600001"


def test_invalid_sort_and_range_are_rejected():
    with pytest.raises(ValueError, match="排序字段"):
        screen_stocks(STOCKS, sort_field="name")
    with pytest.raises(ValueError, match="最小值"):
        screen_stocks(STOCKS, ranges={"score": (80, 70)})
