"""Handoff tests use synthetic data and temporary directories throughout."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import handoff_data as handoff
from scripts.build_cities import batch_lock


@pytest.fixture
def source(tmp_path):
    data = tmp_path / "source"
    raw = data / "raw/beijing"
    raw.mkdir(parents=True)
    payload = b'{"daily":{"time":["1961-01-01"]}}\n'
    (raw / "chunk.json").write_bytes(payload)
    (raw / "chunk.meta.json").write_text(json.dumps({"sha256": hashlib.sha256(payload).hexdigest()}), encoding="utf-8")
    (data / "batch_tasks.json").write_bytes(b'{"schema_version":"1.0","cities":{"beijing":{"status":"acquisition_blocked"}}}\n')
    (data / "request_budget.json").write_bytes(b'{ "version":1, "attempts":[{"timestamp":123,"cost":130}], "blocked":{"reason":"test"} }\n')
    (data / "tributes.sqlite3").write_bytes(b"private tribute data")
    (data / "runtime").mkdir()
    (data / "runtime/state.json").write_text('{"shutdown_token":"private"}', encoding="utf-8")
    return data


def export(source, tmp_path, **kwargs):
    bundle = tmp_path / "bundle"
    manifest = handoff.export_bundle(source, bundle, owner="source-person", recipient="receiver", **kwargs)
    return bundle, manifest


def rewrite_bundle(bundle, transform):
    """Model a damaged or untrusted package, including updated outer checksums."""
    with zipfile.ZipFile(bundle / handoff.ARCHIVE) as archive:
        files = {item.filename: archive.read(item) for item in archive.infolist()}
    manifest = json.loads(files[handoff.MANIFEST])
    transform(manifest, files)
    files[handoff.MANIFEST] = json.dumps(manifest, ensure_ascii=False).encode()
    with zipfile.ZipFile(bundle / handoff.ARCHIVE, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    (bundle / handoff.MANIFEST).write_bytes(files[handoff.MANIFEST])
    (bundle / "SHA256SUMS.txt").write_text("".join(
        f"{hashlib.sha256((bundle / name).read_bytes()).hexdigest()}  {name}\n"
        for name in (handoff.ARCHIVE, handoff.MANIFEST)), encoding="ascii")


def test_offline_round_trip_preserves_bytes_and_separates_ledger_evidence(source, tmp_path):
    budget = (source / "request_budget.json").read_bytes()
    tasks = (source / "batch_tasks.json").read_bytes()
    bundle, manifest = export(source, tmp_path)
    assert handoff.verify_bundle(bundle) == manifest
    assert len(manifest["files"]) == 4
    assert all("private" not in json.dumps(row) for row in manifest["files"])
    received = tmp_path / "received"
    receipt = handoff.extract_bundle(bundle, received, recipient="receiver")
    assert (received / "data/raw/beijing/chunk.json").read_bytes() == (source / "raw/beijing/chunk.json").read_bytes()
    assert (received / "handoff/source_state/request_budget.json").read_bytes() == budget
    assert (received / "handoff/source_state/batch_tasks.json").read_bytes() == tasks
    assert not (received / "data/request_budget.json").exists()
    assert not (received / "data/tributes.sqlite3").exists()
    assert not (received / "data/runtime").exists()
    assert receipt["download_owner"] == "source-person"
    assert receipt == json.loads((received / "data/handoff_receipt.json").read_bytes())
    assert (source / "request_budget.json").read_bytes() == budget
    assert (source / "batch_tasks.json").read_bytes() == tasks


def test_transfer_requires_both_parties_and_preserves_active_budget(source, tmp_path):
    with pytest.raises(handoff.HandoffError, match="停止续跑"):
        export(source, tmp_path, purpose="transfer")
    bundle, manifest = export(source, tmp_path, purpose="transfer", source_stopped=True)
    target = tmp_path / "received"
    with pytest.raises(handoff.HandoffError, match="accept-transfer"):
        handoff.extract_bundle(bundle, target, recipient="receiver")
    with pytest.raises(handoff.HandoffError, match="接收负责人"):
        handoff.extract_bundle(bundle, target, recipient="another-person", accept_transfer=True)
    assert not target.exists()
    receipt = handoff.extract_bundle(bundle, target, recipient="receiver", accept_transfer=True)
    assert receipt["download_owner"] == "receiver"
    assert manifest["ownership"]["source_stopped"] is True
    for ledger in handoff.LEDGERS:
        assert (target / "data" / ledger).read_bytes() == (source / ledger).read_bytes()


def test_existing_destination_and_active_downloader_are_preserved(source, tmp_path):
    with batch_lock(source), pytest.raises(RuntimeError, match="已有"):
        export(source, tmp_path)
    assert not (tmp_path / "bundle").exists()
    bundle, _ = export(source, tmp_path)
    with pytest.raises(handoff.HandoffError, match="目标目录已存在"):
        export(source, tmp_path)
    target = tmp_path / "received"
    target.mkdir()
    (target / "keep.txt").write_text("existing", encoding="utf-8")
    with pytest.raises(handoff.HandoffError, match="目标目录已存在"):
        handoff.extract_bundle(bundle, target, recipient="receiver")
    assert (target / "keep.txt").read_text() == "existing"


def test_export_detects_changed_source_and_does_not_publish(source, tmp_path, monkeypatch):
    original = handoff._file_hash
    mutated = False
    def changing_hash(path):
        nonlocal mutated
        if path == source / "request_budget.json" and not mutated:
            mutated = True
            path.write_bytes(b'{"attempts":[]}')
        return original(path)
    monkeypatch.setattr(handoff, "_file_hash", changing_hash)
    with pytest.raises(handoff.HandoffError, match="快照源内容已变化"):
        export(source, tmp_path)
    assert not (tmp_path / "bundle").exists()
    assert not list(tmp_path.glob(".handoff-*"))


def test_tampered_archive_checksum_and_inner_file_are_rejected(source, tmp_path):
    bundle, _ = export(source, tmp_path)
    original = (bundle / handoff.ARCHIVE).read_bytes()
    with (bundle / handoff.ARCHIVE).open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(handoff.HandoffError, match="SHA256"):
        handoff.verify_bundle(bundle)
    (bundle / handoff.ARCHIVE).write_bytes(original)
    def tamper(_, files):
        files["data/raw/beijing/chunk.json"] = b"x" * len(files["data/raw/beijing/chunk.json"])
    rewrite_bundle(bundle, tamper)
    with pytest.raises(handoff.HandoffError, match="原始文件 SHA256"):
        handoff.verify_bundle(bundle)


@pytest.mark.parametrize("path", ["../outside", "data/raw/../../outside", "/absolute", "C:/outside",
                                  "data/raw/a\\b", "data/raw/a:stream", "data/raw/NUL.json",
                                  "data/raw/a.", "data/runtime/token.json", "data/tributes.sqlite3"])
def test_unsafe_paths_fail_before_extraction(source, tmp_path, path):
    bundle, _ = export(source, tmp_path)
    def unsafe(manifest, files):
        record = manifest["files"][0]
        files[path] = files.pop(record["path"])
        record["path"] = path
    rewrite_bundle(bundle, unsafe)
    with pytest.raises(handoff.HandoffError, match="路径|范围"):
        handoff.extract_bundle(bundle, tmp_path / "received", recipient="receiver")
    assert not (tmp_path / "received").exists()


def test_extra_archive_entry_case_collision_and_source_hash_mismatch(source, tmp_path):
    bundle, _ = export(source, tmp_path)
    def collision(manifest, files):
        entry = dict(manifest["files"][0])
        entry["path"] = entry["path"].upper()
        manifest["files"].append(entry)
        files[entry["path"]] = files[manifest["files"][0]["path"]]
    rewrite_bundle(bundle, collision)
    with pytest.raises(handoff.HandoffError):
        handoff.verify_bundle(bundle)
    other = tmp_path / "other-bundle"
    handoff.export_bundle(source, other, owner="first", recipient="second")
    def extra(_, files):
        files["data/raw/extra.json"] = b"{}"
    rewrite_bundle(other, extra)
    with pytest.raises(handoff.HandoffError, match="文件不一致"):
        handoff.verify_bundle(other)
    (source / "raw/beijing/chunk.meta.json").write_text('{"sha256":"wrong"}', encoding="utf-8")
    with pytest.raises(handoff.HandoffError, match="来源 SHA256"):
        handoff.export_bundle(source, tmp_path / "bad-source", owner="first", recipient="second")
    assert not (tmp_path / "bad-source").exists()


def test_missing_ledger_fails_and_cli_reports_failure(source, tmp_path, capsys):
    (source / "request_budget.json").unlink()
    result = handoff.main(["export", "--data-dir", str(source), "--output", str(tmp_path / "bundle"),
                           "--owner", "first", "--recipient", "second"])
    assert result == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert not (tmp_path / "bundle").exists()


def test_offline_bundle_cannot_be_promoted_to_transfer(source, tmp_path):
    bundle, _ = export(source, tmp_path)
    with pytest.raises(handoff.HandoffError, match="离线用途"):
        handoff.extract_bundle(bundle, tmp_path / "received", recipient="receiver", accept_transfer=True)
    assert not (tmp_path / "received").exists()


def test_ephemeris_sidecar_verifies_binary_payload(source, tmp_path):
    astronomy = source / "raw/astronomy"
    astronomy.mkdir()
    payload = b"synthetic binary ephemeris"
    (astronomy / "de421.bsp").write_bytes(payload)
    (astronomy / "de421.meta.json").write_text(json.dumps({"sha256": hashlib.sha256(payload).hexdigest()}), encoding="utf-8")
    bundle, manifest = export(source, tmp_path)
    assert handoff.verify_bundle(bundle) == manifest
    handoff.extract_bundle(bundle, tmp_path / "received", recipient="receiver")
    assert (tmp_path / "received/data/raw/astronomy/de421.bsp").read_bytes() == payload


@pytest.mark.parametrize("ledger, content", [
    ("batch_tasks.json", '{"schema_version":"1.0","cities":{"beijing":null}}'),
    ("batch_tasks.json", '{"schema_version":"2.0","cities":{}}'),
    ("batch_tasks.json", '{"cities":{}}'),
    ("request_budget.json", '{"version":1,"attempts":[{"timestamp":123,"cost":-1}]}'),
    ("request_budget.json", '{"version":1,"attempts":[{"timestamp":123,"cost":1e999}]}'),
    ("request_budget.json", '{"version":1,"attempts":[{"timestamp":1e999,"cost":130}]}'),
    ("request_budget.json", '{"version":1,"attempts":[],"blocked":[]}'),
    ("request_budget.json", '{"version":1,"attempts":[],"attempts":[]}'),
    ("request_budget.json", '{"version":2,"attempts":[]}'),
    ("request_budget.json", '{"version":true,"attempts":[]}'),
    ("request_budget.json", '{"attempts":[]}'),
])
def test_malformed_ledgers_are_not_published(source, tmp_path, ledger, content):
    (source / ledger).write_text(content, encoding="utf-8")
    with pytest.raises(handoff.HandoffError):
        export(source, tmp_path)
    assert not (tmp_path / "bundle").exists()
