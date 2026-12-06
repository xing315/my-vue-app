import json
import pytest

from app import main
from app import pipeline


def test_pipeline_status_reports_publish_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "collect", lambda *_: None)
    monkeypatch.setattr(pipeline, "build", lambda *_: None)

    def fail_publish(*args, **kwargs):
        raise RuntimeError("private error details")

    monkeypatch.setattr(pipeline, "publish_dashboard", fail_publish)
    with pytest.raises(RuntimeError):
        pipeline.run_full_sync(tmp_path, None, 0.9)
    attempt = main.pipeline_status()["latestAttempt"]
    assert attempt["status"] == "failed"
    assert attempt["stage"] == "publish"
    assert "private error details" not in json.dumps(attempt)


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


def test_dashboard_preserves_trading_date_when_generated_on_weekend(tmp_path, monkeypatch):
    snapshot = {
        "updatedAt": "2026-12-06T16:00:00+08:00",
        "asOfDate": "2026-12-04",
        "stocks": [],
    }
    (tmp_path / "latest-dashboard.json").write_text(json.dumps(snapshot), encoding="utf-8")
    monkeypatch.setattr(main, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(main, "_live_quotes", lambda _: [])
    assert main.dashboard()["asOfDate"] == "2026-12-04"
