"""Local accounting observations use fixtures, never the working data ledger."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.data_status import data_status

STAMP = datetime(2026, 11, 9, 12, tzinfo=timezone.utc).timestamp()


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def budget_fixture(tmp_path, **fields):
    value = {"version": 1, "attempts": [], "blocked": None, **fields}
    write(tmp_path / "request_budget.json", value)
    return value


def task_fixture(tmp_path, **fields):
    value = {"schema_version": "1.0", "cities": {}, **fields}
    write(tmp_path / "batch_tasks.json", value)
    return value


def test_missing_records_stay_missing_and_have_unknown_usage(tmp_path):
    absent = tmp_path / "absent"
    result = data_status(absent, timestamp=STAMP)
    assert not absent.exists()
    assert result["status"] == "unavailable"
    assert result["budget"]["status"] == result["tasks"]["status"] == "missing"
    assert result["budget"]["windows"]["day"]["used"] is None
    assert result["budget"]["windows"]["day"]["remaining"] is None
    assert len(result["tasks"]["cities"]) == 34
    assert result["ownership"]["status"] == "unconfigured"


def test_rolling_accounting_matches_boundaries_and_preserves_bytes(tmp_path):
    task_fixture(tmp_path)
    offsets = [(10, 1.5), (60, 2.0), (3600, 3.0), (86400, 4.0), (31 * 86400, 5.0)]
    budget_fixture(tmp_path, attempts=[{"timestamp": STAMP - age, "cost": cost} for age, cost in offsets],
                   limits={"minute": 100, "hour": 200, "day": 300, "month": 400})
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in tmp_path.iterdir()}
    result = data_status(tmp_path, timestamp=STAMP)
    assert result["status"] == "ready"
    assert result["budget"]["limits_source"] == "recorded_limits"
    windows = result["budget"]["windows"]
    assert [windows[key]["used"] for key in ("minute", "hour", "day", "month")] == [1.5, 3.5, 6.5, 10.5]
    assert windows["day"]["remaining"] == 293.5
    after = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in tmp_path.iterdir()}
    assert before == after


def test_expired_block_stays_observable_and_does_not_clear_ledger(tmp_path):
    resume = datetime.fromtimestamp(STAMP + 600, timezone.utc).isoformat()
    blocker = {"kind": "provider_429", "reason": "provider retry window", "resume_at": resume}
    budget_fixture(tmp_path, blocked=blocker)
    task_fixture(tmp_path, shared_blocker=blocker)
    before = (tmp_path / "request_budget.json").read_bytes()
    assert data_status(tmp_path, timestamp=STAMP)["budget"]["blocked"]["active"] is True
    expired = data_status(tmp_path, timestamp=STAMP + 601)
    assert expired["budget"]["blocked"]["active"] is False
    assert expired["budget"]["blocked"]["kind"] == "provider_429"
    assert expired["tasks"]["shared_blocker"]["resume_at"] == resume
    assert (tmp_path / "request_budget.json").read_bytes() == before


@pytest.mark.parametrize("changed", [
    {"attempts": None},
    {"attempts": [{"timestamp": STAMP, "cost": -1}]},
    {"attempts": [{"timestamp": True, "cost": 1}]},
    {"attempts": [{"timestamp": "yesterday", "cost": 1}]},
    {"attempts": [{"timestamp": 1e200, "cost": 1}]},
    {"attempts": [{"timestamp": STAMP, "cost": float("nan")}]},
    {"attempts": [{"timestamp": STAMP, "cost": float("inf")}]},
    {"limits": {"minute": 100}},
    {"blocked": {"kind": "local_budget", "reason": "wait", "resume_at": "2026-11-09T00:00:00"}},
])
def test_invalid_budget_is_unknown_and_tasks_remain_available(tmp_path, changed):
    budget_fixture(tmp_path, **changed)
    task_fixture(tmp_path)
    result = data_status(tmp_path, timestamp=STAMP)
    assert result["status"] == "partial"
    assert result["tasks"]["status"] == "ready"
    assert result["budget"]["status"] == "invalid"
    assert result["budget"]["windows"]["minute"]["used"] is None
    assert result["budget"]["windows"]["minute"]["remaining"] is None
    json.dumps(result, allow_nan=False)


def test_tasks_use_slice_states_and_isolate_bad_city(tmp_path):
    task_fixture(tmp_path, cities={
        "beijing": {"status": "preparing", "cached_slices": 999,
                    "slices": [{"start": "1961-01-01", "end": "1965-12-31", "status": "cached"},
                               {"start": "1966-01-01", "end": "1970-12-31", "status": "fetching"}],
                    "current_slice": {"start": "1966-01-01", "end": "1970-12-31"}},
        "shanghai": None,
        "chongqing": {"status": "preparing", "slices": [{"start": "bad", "end": "1970-12-31"}]},
    })
    budget_fixture(tmp_path)
    result = data_status(tmp_path, timestamp=STAMP)
    cities = {city["city_id"]: city for city in result["tasks"]["cities"]}
    assert result["status"] == result["tasks"]["status"] == "partial"
    assert cities["beijing"]["progress"]["cached"] == 1
    assert cities["beijing"]["progress"]["total"] == 2
    assert cities["beijing"]["progress"]["by_status"]["fetching"] == 1
    assert cities["shanghai"]["status"] == cities["chongqing"]["status"] == "invalid_record"
    assert cities["tianjin"]["status"] == "not_recorded"


def test_changed_file_during_read_has_explicit_status(tmp_path, monkeypatch):
    budget_fixture(tmp_path)
    task_fixture(tmp_path)
    original = Path.read_bytes
    def changing_read(path):
        content = original(path)
        if path.name == "request_budget.json":
            path.write_bytes(content + b" ")
        return content
    monkeypatch.setattr(Path, "read_bytes", changing_read)
    result = data_status(tmp_path, timestamp=STAMP)
    assert result["budget"]["status"] == "changing"
    assert result["budget"]["windows"]["day"]["used"] is None


def test_cli_outputs_json_and_does_not_create_missing_directory(tmp_path):
    absent = tmp_path / "absent"
    completed = subprocess.run([sys.executable, str(ROOT / "scripts/data_status.py"), "--data-dir", str(absent)],
                               capture_output=True, text=True, encoding="utf-8", check=False)
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["budget"]["status"] == "missing"
    assert not absent.exists()


def test_handoff_receipt_observes_agreed_owner_and_validates_purpose(tmp_path):
    task_fixture(tmp_path)
    budget_fixture(tmp_path)
    receipt = {"format_version": 1, "received_at": "2026-11-09T12:00:00+00:00", "purpose": "transfer",
               "source_owner": "owner-a", "recipient": "owner-b", "download_owner": "owner-b",
               "archive_sha256": "a" * 64}
    path = tmp_path / "handoff_receipt.json"
    write(path, receipt)
    result = data_status(tmp_path, timestamp=STAMP)
    assert result["status"] == "ready"
    assert result["ownership"]["download_owner"] == "owner-b"
    receipt["purpose"] = "offline"
    write(path, receipt)
    invalid = data_status(tmp_path, timestamp=STAMP)
    assert invalid["status"] == "partial"
    assert invalid["ownership"]["status"] == "invalid"
    assert invalid["ownership"]["download_owner"] is None
