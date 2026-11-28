"""Report publication, cache invalidation and metadata errors using isolated files."""
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import app as backend


@pytest.fixture
def reports(tmp_path):
    data = tmp_path / "data"
    (data / "reports").mkdir(parents=True)
    for city in ("demo", "beijing"):
        shutil.copyfile(ROOT / "data/reports" / f"{city}.json", data / "reports" / f"{city}.json")
    (data / "report_manifest.json").write_text('{"installed":["demo","beijing"]}', encoding="utf-8")
    return data, TestClient(backend.create_app(data_dir=data, db_path=tmp_path / "isolated.sqlite3"))


def entry(client, city="beijing"):
    response = client.get("/api/v1/cities")
    assert response.status_code == 200
    return next(item for item in response.json()["cities"] if item["id"] == city)


def test_cache_shares_validation_across_parallel_reports_lists_and_tributes(reports, monkeypatch):
    data, client = reports
    calls = []
    original = backend.validate_report

    def counted(raw, city):
        calls.append(city)
        return original(raw, city)

    monkeypatch.setattr(backend, "validate_report", counted)
    endpoint = "/api/v1/cities/beijing/report"
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: client.get(endpoint), range(6)))
    assert all(response.status_code == 200 for response in responses)
    assert all(response.content == responses[0].content for response in responses)
    assert responses[0].json() == json.loads((data / "reports/beijing.json").read_text(encoding="utf-8"))
    assert entry(client)["data_status"] == "ready"
    assert client.get("/api/v1/cities/beijing/tributes").status_code == 200
    assert calls.count("beijing") == 1
    assert responses[0].headers["cache-control"] == "no-store"
    assert responses[0].headers["content-type"] == "application/json"


def test_atomic_same_size_replacement_with_preserved_mtime_invalidates(reports):
    data, client = reports
    endpoint = "/api/v1/cities/beijing/report"
    assert client.get(endpoint).status_code == 200
    path = data / "reports/beijing.json"
    previous = path.stat()
    # Exactly the same byte length and mtime; publication changes file identity.
    changed = path.read_bytes().replace(b'"city": {', b'"citz": {', 1)
    replacement = path.with_suffix(".new")
    replacement.write_bytes(changed)
    os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    replacement.replace(path)
    response = client.get(endpoint)
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "report_schema_mismatch"
    assert entry(client)["data_status"] == "invalid_report"


def test_corruption_deletion_and_repair_are_visible_after_cache_hit(reports):
    data, client = reports
    path = data / "reports/beijing.json"
    original = path.read_bytes()
    endpoint = "/api/v1/cities/beijing/report"
    assert client.get(endpoint).status_code == 200
    path.write_bytes(b'{broken')
    assert client.get(endpoint).json()["detail"]["code"] == "report_parse_failed"
    assert entry(client)["data_status"] == "invalid_report"
    path.write_bytes(original)
    assert client.get(endpoint).status_code == 200
    path.unlink()
    assert client.get(endpoint).json()["detail"]["code"] == "report_missing"
    assert entry(client)["data_status"] == "report_missing"
    path.write_bytes(original)
    assert client.get(endpoint).status_code == 200


def test_report_cache_is_per_app_and_new_report_is_discovered(reports, tmp_path):
    data, client = reports
    assert client.get("/api/v1/cities/beijing/report").status_code == 200
    other = tmp_path / "other"
    other.mkdir()
    other_client = TestClient(backend.create_app(other, tmp_path / "other.sqlite3"))
    assert other_client.get("/api/v1/cities/beijing/report").json()["detail"]["code"] == "not_connected"
    assert entry(client, "tianjin")["data_status"] == "not_connected"
    shutil.copyfile(ROOT / "data/reports/tianjin.json", data / "reports/tianjin.json")
    assert entry(client, "tianjin")["data_status"] == "ready"


@pytest.mark.parametrize("tasks", [[], {"cities": []}, {"cities": {"tianjin": None}},
                                  {"cities": {"tianjin": {"status": []}}},
                                  {"cities": {"tianjin": {"last_error": {}}}},
                                  {"cities": {"tianjin": {"reason": []}}},
                                  {"cities": {"tianjin": {"last_success": []}}}])
def test_malformed_task_state_is_contained_per_city(reports, tasks):
    data, client = reports
    (data / "batch_tasks.json").write_text(json.dumps(tasks), encoding="utf-8")
    assert entry(client, "tianjin")["data_status"] == "acquisition_blocked"
    assert entry(client, "beijing")["data_status"] == "ready"
    response = client.get("/api/v1/cities/tianjin/report")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "acquisition_blocked"


@pytest.mark.parametrize("manifest", [None, [], {"installed": None}, {"installed": {}}])
def test_malformed_install_manifest_keeps_missing_report_explicit(reports, manifest):
    data, client = reports
    (data / "report_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    response = client.get("/api/v1/cities/tianjin/report")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "report_missing"
    assert entry(client)["data_status"] == "ready"


def test_task_updates_remain_live_while_report_is_cached(reports):
    data, client = reports
    assert entry(client)["data_status"] == "ready"
    tasks = {"cities": {"beijing": {"status": "download_failed", "reason": "test update reason"},
                         "tianjin": {"status": "computing"}}}
    (data / "batch_tasks.json").write_text(json.dumps(tasks), encoding="utf-8")
    beijing = entry(client)
    assert beijing["data_status"] == "ready"
    assert beijing["update_status"] == "download_failed"
    assert beijing["update_reason"] == "test update reason"
    assert "test update reason" in beijing["reason"]
    assert entry(client, "tianjin")["data_status"] == "preparing"


@pytest.mark.parametrize("method", [[], None, {"version": "v9"}])
def test_methodology_requires_versioned_object(reports, method):
    data, client = reports
    (data / "methodology").mkdir()
    (data / "methodology/v0.1.json").write_text(json.dumps(method), encoding="utf-8")
    response = client.get("/api/v1/methodology/v0.1")
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "invalid_method"


def test_data_status_endpoint_keeps_missing_state_read_only(reports):
    data, client = reports
    response = client.get("/api/v1/data-status")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["status"] == "unavailable"
    assert response.json()["budget"]["windows"]["day"]["used"] is None
    assert len(response.json()["tasks"]["cities"]) == 34
    assert not (data / "request_budget.json").exists()
    assert not (data / "batch_tasks.json").exists()


def test_data_status_endpoint_observes_custom_budget_and_corruption(reports):
    data, client = reports
    budget = data / "request_budget.json"
    budget.write_text(json.dumps({"version": 1, "attempts": [], "blocked": None,
                                 "limits": {"minute": 100, "hour": 200, "day": 300, "month": 400}}), encoding="utf-8")
    before = (budget.read_bytes(), budget.stat().st_mtime_ns)
    result = client.get("/api/v1/data-status").json()
    assert result["status"] == "partial"
    assert result["budget"]["limits_source"] == "recorded_limits"
    assert result["budget"]["windows"]["day"]["remaining"] == 300
    assert (budget.read_bytes(), budget.stat().st_mtime_ns) == before
    budget.write_text('{broken', encoding="utf-8")
    assert client.get("/api/v1/data-status").json()["budget"]["status"] == "invalid"
