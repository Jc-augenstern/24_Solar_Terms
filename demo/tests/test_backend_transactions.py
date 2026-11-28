"""Exercise SQLite transactions with isolated files and concurrent API requests."""
from __future__ import annotations

import shutil
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import create_app


@pytest.fixture
def transaction_museum(tmp_path):
    data = tmp_path / "data"
    reports = data / "reports"
    reports.mkdir(parents=True)
    for city_id in ("demo", "beijing", "tianjin"):
        shutil.copyfile(ROOT / "data" / "reports" / f"{city_id}.json", reports / f"{city_id}.json")
    db = tmp_path / "transactions.sqlite3"
    with TestClient(create_app(data_dir=data, db_path=db, dist_dir=tmp_path / "dist")) as client:
        yield db, client


def tribute(*, action="light", experience="transaction-session", key="transaction-request"):
    return {"experience_id": experience, "term_id": "lichun", "action": action, "idempotency_key": key}


def endpoint(city_id="demo"):
    return f"/api/v1/cities/{city_id}/tributes"


def stored_rows(db):
    with sqlite3.connect(db) as conn:
        return tuple(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("tributes", "request_keys"))


def test_cold_database_concurrent_same_request_records_once(transaction_museum):
    db, client = transaction_museum
    ready = Barrier(8)

    def post(_):
        ready.wait(timeout=15)
        return client.post(endpoint(), json=tribute())

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(post, range(8)))
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses]
    assert sum(response.json()["recorded_now"] for response in responses) == 1
    assert all(response.json()["total"] == 1 for response in responses)
    assert stored_rows(db) == (1, 1)


def test_two_apps_initialize_shared_cold_database_and_retry_same_request(transaction_museum, monkeypatch):
    db, first = transaction_museum
    first_initializations = Barrier(2)
    real_connect = sqlite3.connect

    class SynchronizedConnection(sqlite3.Connection):
        synchronized = False

        def execute(self, sql, parameters=(), /):
            if sql == "PRAGMA journal_mode=WAL" and not self.synchronized:
                self.synchronized = True
                first_initializations.wait(timeout=10)
            return super().execute(sql, parameters)

    def connect(*args, **kwargs):
        return real_connect(*args, **kwargs, factory=SynchronizedConnection)

    with TestClient(create_app(data_dir=db.parent / "data", db_path=db, dist_dir=db.parent / "dist")) as second:
        with monkeypatch.context() as patch:
            patch.setattr(sqlite3, "connect", connect)
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(lambda client: client.post(endpoint(), json=tribute()), (first, second)))
        assert all(response.status_code == 200 for response in replies), [response.text for response in replies]
        assert sum(response.json()["recorded_now"] for response in replies) == 1
        assert all(response.json()["total"] == 1 for response in replies)
        for client in (first, second):
            retried = client.post(endpoint(), json=tribute())
            assert retried.status_code == 200
            assert retried.json()["recorded_now"] is False
            assert retried.json()["total"] == 1
        assert stored_rows(db) == (1, 1)
        assert second.post(endpoint(), json=tribute(action="flower", key="shared-second-key")).json()["total"] == 2
        assert first.get(endpoint()).json()["total"] == 2


def test_concurrent_key_reuse_commits_one_operation(transaction_museum):
    db, client = transaction_museum
    ready = Barrier(8)

    def post(index):
        action = "light" if index % 2 else "flower"
        ready.wait(timeout=15)
        return action, client.post(endpoint(), json=tribute(action=action))

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(post, range(8)))
    winners = [(action, response) for action, response in responses if response.status_code == 200]
    conflicts = [response for _, response in responses if response.status_code == 409]
    assert len(winners) == len(conflicts) == 4, [(action, response.text) for action, response in responses]
    assert len({action for action, _ in winners}) == 1
    assert sum(response.json()["recorded_now"] for _, response in winners) == 1
    assert all(response.json()["detail"]["code"] == "idempotency_conflict" for response in conflicts)
    result = client.get(endpoint(), params={"experience_id": "transaction-session"}).json()
    assert result["total"] == 1
    assert result["recorded"] == [{"term_id": "lichun", "action": winners[0][0]}]
    assert stored_rows(db) == (1, 1)


def test_request_key_write_failure_rolls_back_tribute_and_allows_retry(transaction_museum):
    db, client = transaction_museum
    assert client.get(endpoint()).status_code == 200
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TRIGGER reject_key BEFORE INSERT ON request_keys BEGIN SELECT RAISE(ABORT,'key write failure'); END")
    response = client.post(endpoint(), json=tribute())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_failed"
    assert stored_rows(db) == (0, 0)
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TRIGGER reject_key")
    retried = client.post(endpoint(), json=tribute())
    assert retried.status_code == 200
    assert retried.json()["recorded_now"] is True
    assert stored_rows(db) == (1, 1)


def test_commit_failure_rolls_back_both_tables_and_allows_retry(transaction_museum):
    db, client = transaction_museum
    assert client.get(endpoint()).status_code == 200
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE deferred_failure (tribute_id INTEGER REFERENCES tributes(id) DEFERRABLE INITIALLY DEFERRED)")
        conn.execute("CREATE TRIGGER fail_commit AFTER INSERT ON request_keys BEGIN INSERT INTO deferred_failure VALUES(-1); END")
    # The inserts and count queries succeed; the deferred foreign key fails at COMMIT.
    response = client.post(endpoint(), json=tribute())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_failed"
    assert stored_rows(db) == (0, 0)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM deferred_failure").fetchone()[0] == 0
        conn.execute("DROP TRIGGER fail_commit")
    retried = client.post(endpoint(), json=tribute())
    assert retried.status_code == 200
    assert retried.json()["recorded_now"] is True
    assert stored_rows(db) == (1, 1)


def test_storage_initialization_recovers_after_path_is_repaired(transaction_museum):
    db, client = transaction_museum
    db.mkdir()  # A temporary directory occupies the expected database filename.
    response = client.get(endpoint())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_failed"
    assert client.get("/api/health").json()["ok"] is True
    db.rmdir()
    retried = client.post(endpoint(), json=tribute())
    assert retried.status_code == 200
    assert retried.json()["recorded_now"] is True
    assert stored_rows(db) == (1, 1)


def test_counts_and_recorded_share_one_read_snapshot(transaction_museum, monkeypatch):
    db, client = transaction_museum
    assert client.post(endpoint(), json=tribute()).status_code == 200
    real_connect = sqlite3.connect
    interleaved = []

    class InterleavedConnection(sqlite3.Connection):
        def execute(self, sql, parameters=(), /):
            if sql.startswith("SELECT term_id,action FROM tributes") and not interleaved:
                with real_connect(db, timeout=5) as writer:
                    writer.execute(
                        "INSERT INTO tributes(city_id,is_demo,experience_id,term_id,action) VALUES(?,?,?,?,?)",
                        ("demo", 1, "transaction-session", "lichun", "flower"),
                    )
                interleaved.append(True)
            return super().execute(sql, parameters)

    def connect(*args, **kwargs):
        return real_connect(*args, **kwargs, factory=InterleavedConnection)

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", connect)
        response = client.get(endpoint(), params={"experience_id": "transaction-session"})
    assert interleaved == [True]
    assert response.status_code == 200
    assert response.json() == {
        "total": 1,
        "light": 1,
        "flower": 0,
        "terms": {"lichun": {"light": 1, "flower": 0}},
        "recorded": [{"term_id": "lichun", "action": "light"}],
    }
    assert client.get(endpoint()).json()["total"] == 2


@pytest.mark.parametrize("target_city,target_experience", [
    ("demo", "another-experience"),
    ("beijing", "transaction-session"),
    ("tianjin", "transaction-session"),
])
def test_conflict_preserves_city_mode_and_experience_isolation(transaction_museum, target_city, target_experience):
    db, client = transaction_museum
    assert client.post(endpoint(), json=tribute()).json()["recorded_now"] is True
    conflict = client.post(endpoint(target_city), json=tribute(experience=target_experience))
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "idempotency_conflict"
    target = client.get(endpoint(target_city), params={"experience_id": target_experience}).json()
    assert target["recorded"] == []
    assert target["total"] == (1 if target_city == "demo" else 0)
    assert stored_rows(db) == (1, 1)
    accepted = client.post(endpoint(target_city), json=tribute(experience=target_experience, key="fresh-operation-key"))
    assert accepted.status_code == 200
    assert accepted.json()["recorded_now"] is True
    original = client.get(endpoint(), params={"experience_id": "transaction-session"}).json()
    assert original["recorded"] == [{"term_id": "lichun", "action": "light"}]
    assert stored_rows(db) == (2, 2)
