import json

from app import main


def test_dashboard_unavailable_has_stable_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_ROOT", tmp_path)
    payload = main.dashboard()
    assert payload["mode"] == "unavailable"
    assert payload["dataMode"] == "unavailable"
    assert payload["asOfDate"] is None
    assert payload["liveQuoteTime"] is None


def test_dashboard_official_snapshot_has_as_of_date(tmp_path, monkeypatch):
    snapshot = {"updatedAt":"2026-09-01T16:00:00+08:00", "modelVersion":"test-v1",
                "stocks":[], "market":{}, "validation":{}, "sources":[]}
    (tmp_path / "latest-dashboard.json").write_text(json.dumps(snapshot), encoding="utf-8")
    monkeypatch.setattr(main, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(main, "_live_quotes", lambda _symbols: [])
    payload = main.dashboard()
    assert payload["dataMode"] == "official"
    assert payload["asOfDate"] == "2026-09-01"
    assert payload["modelVersion"] == "test-v1"
