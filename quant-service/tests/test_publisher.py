import pytest

from app.publisher import SupabasePublisher


def test_preview_snapshot_cannot_be_published():
    publisher = SupabasePublisher("https://example.supabase.co", "test-key")
    with pytest.raises(ValueError, match="live"):
        publisher.publish({"mode": "preview", "stocks": []})


def test_small_snapshot_cannot_be_published():
    publisher = SupabasePublisher("https://example.supabase.co", "test-key")
    with pytest.raises(ValueError, match="覆盖数"):
        publisher.publish({"mode": "live", "updatedAt": "2026-08-02T16:45:00+08:00", "stocks": []})


def test_publisher_promotes_filter_metrics(monkeypatch):
    publisher = SupabasePublisher("https://example.supabase.co", "test-key")
    captured = []
    monkeypatch.setattr(publisher, "_upsert", lambda table, rows, conflict: captured.extend(rows) if table == "quant_latest_scores" else None)
    stocks = [{"code": f"600{i:03d}", "name": f"股票{i}", "industry": "银行", "score": 80,
               "confidence": 90, "quality": 20, "growth": 15, "valuation": 16, "trend": 12,
               "risk": 8, "liquidity": 9, "pe": 8, "pb": 1, "position": [3, 5], "flags": [],
               "metrics": {"roe": 12, "return1y": .2, "averageAmount20": 50_000_000}}
              for i in range(1000)]
    publisher.publish({"mode": "live", "updatedAt": "2026-08-02T16:45:00+08:00",
                       "modelVersion": "test", "stocks": stocks})
    assert captured[0]["quality"] == 20
    assert captured[0]["roe"] == 12
    assert captured[0]["return_1y"] == .2


def test_paper_account_is_published_in_existing_validation_json(monkeypatch):
    publisher = SupabasePublisher("https://example.supabase.co", "test-key")
    captured = []
    monkeypatch.setattr(publisher, "_upsert", lambda table, rows, conflict: captured.extend(rows) if table == "quant_market_snapshots" else None)
    stocks = [{"code": f"600{i:03d}", "name": "stock", "score": 80, "confidence": 90} for i in range(1000)]
    account = {"status": "ready", "asOfDate": "2026-09-03", "operations": [], "value": 100000}
    publisher.publish({"mode": "live", "updatedAt": "2026-09-03T16:00:00+08:00", "modelVersion": "test", "stocks": stocks,
                       "paperPortfolio": account, "validation": {"status": "provisional"}})
    assert captured[0]["validation"]["paperPortfolio"] == account
    assert captured[0]["validation"]["status"] == "provisional"
