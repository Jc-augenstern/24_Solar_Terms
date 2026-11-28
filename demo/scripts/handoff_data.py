"""Export, verify and receive a stable, offline raw-data handoff bundle."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_cities import batch_lock

ARCHIVE = "raw-data-handoff.zip"
MANIFEST = "manifest.json"
LEDGERS = ("batch_tasks.json", "request_budget.json")
MAX_FILES = 100_000
MAX_BYTES = 20 * 1024**3
CHUNK = 1024**2


class HandoffError(ValueError):
    pass


def _json(content):
    def reject(value):
        raise HandoffError(f"JSON 数值无效：{value}")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise HandoffError(f"JSON 字段重复：{key}")
            result[key] = value
        return result
    def finite(value):
        result = float(value)
        if not math.isfinite(result):
            reject(value)
        return result
    return json.loads(content, parse_constant=reject, parse_float=finite, object_pairs_hook=unique)


def _encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _hash(stream, output=None):
    digest, size = hashlib.sha256(), 0
    while content := stream.read(CHUNK):
        digest.update(content)
        size += len(content)
        if output is not None:
            output.write(content)
    return size, digest.hexdigest()


def _file_hash(path):
    with path.open("rb") as stream:
        return _hash(stream)


def _safe_path(name):
    if not isinstance(name, str) or not name or "\\" in name:
        raise HandoffError("交接包路径格式无效")
    parts = name.split("/")
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if any(not part or part in (".", "..") or part.endswith((" ", "."))
           or any(ord(c) < 32 or c in '<>:"|?*' for c in part)
           or part.split(".")[0].upper() in reserved for part in parts):
        raise HandoffError(f"交接包路径格式无效：{name}")
    if name not in (f"data/{ledger}" for ledger in LEDGERS) and not name.startswith("data/raw/"):
        raise HandoffError(f"交接包文件范围无效：{name}")
    return PurePosixPath(name)


def _regular(path):
    if path.is_symlink() or path.is_junction() or not stat.S_ISREG(path.lstat().st_mode):
        raise HandoffError(f"快照需要常规文件：{path.name}")


def _source_files(data_dir):
    raw = data_dir / "raw"
    if not raw.is_dir() or raw.is_symlink() or raw.is_junction():
        raise HandoffError("快照需要 data/raw 常规目录")
    files = []
    for parent, directories, names in os.walk(raw, followlinks=False):
        for name in directories:
            child = Path(parent) / name
            if child.is_symlink() or child.is_junction():
                raise HandoffError(f"快照目录包含链接：{name}")
        files.extend(Path(parent) / name for name in names)
    files.extend(data_dir / name for name in LEDGERS)
    result = {}
    for path in sorted(files):
        _regular(path)
        name = "data/" + path.relative_to(data_dir).as_posix()
        _safe_path(name)
        result[name] = path
    if len(result) > MAX_FILES or sum(p.stat().st_size for p in result.values()) > MAX_BYTES:
        raise HandoffError("快照超过交接包容量上限")
    return result


def _owner(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100 or any(ord(c) < 32 for c in value):
        raise HandoffError("负责人标识需为 1—100 个可见字符")
    return value.strip()


def _agreement(purpose, owner, recipient, source_stopped):
    owner, recipient = _owner(owner), _owner(recipient)
    if purpose not in ("offline", "transfer"):
        raise HandoffError("交接用途需为 offline 或 transfer")
    if purpose == "transfer" and (source_stopped is not True or owner == recipient):
        raise HandoffError("职责移交需要原负责人停止续跑声明及另一位接收负责人")
    return {"source_owner": owner, "recipient": recipient,
            "source_stopped": source_stopped is True,
            "download_owner": recipient if purpose == "transfer" else owner}


def _new_destination(path):
    path = Path(path).absolute()
    if path.exists() or path.is_symlink():
        raise HandoffError("目标目录已存在，请选择新的接收目录")
    return path


def _validate_ledgers(read):
    tasks = _json(read("data/batch_tasks.json"))
    budget = _json(read("data/request_budget.json"))
    if (not isinstance(tasks, dict) or tasks.get("schema_version") != "1.0"
            or not isinstance(tasks.get("cities"), dict)
            or any(not isinstance(row, dict) for row in tasks["cities"].values())):
        raise HandoffError("任务账本结构无效")
    if (not isinstance(budget, dict) or type(budget.get("version")) is not int or budget["version"] != 1
            or not isinstance(budget.get("attempts"), list)):
        raise HandoffError("额度账本结构无效")
    for attempt in budget["attempts"]:
        if not isinstance(attempt, dict) or any(type(attempt.get(key)) not in (int, float) or attempt[key] < 0 for key in ("timestamp", "cost")):
            raise HandoffError("额度账本请求记录无效")
    if budget.get("blocked") is not None and not isinstance(budget["blocked"], dict):
        raise HandoffError("额度账本阻塞记录无效")


def _json_entry(archive, name):
    if archive.getinfo(name).file_size > 64 * 1024**2:
        raise HandoffError(f"JSON 元数据超过容量上限：{name}")
    return archive.read(name)


def export_bundle(data_dir, output, *, owner, recipient, purpose="offline", source_stopped=False):
    """Snapshot under the downloader lock; preserve every ledger byte."""
    data_dir = Path(data_dir).resolve(strict=True)
    output = _new_destination(output)
    if output.resolve().is_relative_to(data_dir):
        raise HandoffError("交接包输出目录应位于数据目录之外")
    agreement = _agreement(purpose, owner, recipient, source_stopped)
    output.parent.mkdir(parents=True, exist_ok=True)
    with batch_lock(data_dir), tempfile.TemporaryDirectory(prefix=".handoff-", dir=output.parent) as scratch:
        staged = Path(scratch) / "bundle"
        staged.mkdir()
        sources = _source_files(data_dir)
        _validate_ledgers(lambda name: sources[name].read_bytes())
        records = []
        with zipfile.ZipFile(staged / ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            for name, path in sources.items():
                with path.open("rb") as source, archive.open(name, "w", force_zip64=True) as target:
                    size, sha256 = _hash(source, target)
                records.append({"path": name, "size": size, "sha256": sha256})
            if list(_source_files(data_dir)) != list(sources):
                raise HandoffError("快照源文件清单已变化，请重新导出")
            for record in records:
                if _file_hash(sources[record["path"]]) != (record["size"], record["sha256"]):
                    raise HandoffError("快照源内容已变化，请重新导出")
            manifest = {"format_version": 1, "created_at": datetime.now(timezone.utc).isoformat(),
                        "purpose": purpose, "ownership": agreement, "files": records}
            content = _encoded(manifest)
            archive.writestr(MANIFEST, content)
        (staged / MANIFEST).write_bytes(content)
        (staged / "SHA256SUMS.txt").write_text("".join(
            f"{_file_hash(staged / name)[1]}  {name}\n" for name in (ARCHIVE, MANIFEST)), encoding="ascii")
        verify_bundle(staged)
        staged.rename(output)
    return manifest


def verify_bundle(bundle):
    """Validate checksums, exact file inventory, safe paths and raw sidecars."""
    bundle = Path(bundle)
    sums = {}
    for line in (bundle / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (raw-data-handoff\.zip|manifest\.json)", line)
        if not match or match[2] in sums:
            raise HandoffError("SHA256SUMS 格式无效")
        sums[match[2]] = match[1]
    if set(sums) != {ARCHIVE, MANIFEST}:
        raise HandoffError("SHA256SUMS 文件清单无效")
    for name, expected in sums.items():
        _regular(bundle / name)
        if _file_hash(bundle / name)[1] != expected:
            raise HandoffError(f"交接包 SHA256 校验失败：{name}")
    if (bundle / MANIFEST).stat().st_size > 32 * 1024**2:
        raise HandoffError("交接清单超过容量上限")
    content = (bundle / MANIFEST).read_bytes()
    manifest = _json(content)
    if not isinstance(manifest, dict) or manifest.get("format_version") != 1:
        raise HandoffError("交接清单版本无效")
    ownership = manifest.get("ownership")
    if not isinstance(ownership, dict):
        raise HandoffError("负责人约定缺失")
    agreement = _agreement(manifest.get("purpose"), ownership.get("source_owner"), ownership.get("recipient"), ownership.get("source_stopped"))
    if ownership != agreement:
        raise HandoffError("负责人约定与交接用途不一致")
    records = manifest.get("files")
    if not isinstance(records, list) or not records or len(records) > MAX_FILES:
        raise HandoffError("交接文件清单无效")
    expected, aliases, total = {}, set(), 0
    for record in records:
        if not isinstance(record, dict):
            raise HandoffError("交接文件记录无效")
        path = _safe_path(record.get("path"))
        name = str(path)
        size, sha256 = record.get("size"), record.get("sha256")
        if type(size) is not int or size < 0 or not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise HandoffError(f"交接文件大小或 SHA256 无效：{name}")
        if name.casefold() in aliases:
            raise HandoffError(f"交接路径重复：{name}")
        aliases.add(name.casefold())
        expected[name] = record
        total += size
    if total > MAX_BYTES or any(str(parent).casefold() in aliases for name in expected for parent in PurePosixPath(name).parents):
        raise HandoffError("交接路径冲突或总容量超限")
    if any(f"data/{name}" not in expected for name in LEDGERS):
        raise HandoffError("交接账本缺失")
    with zipfile.ZipFile(bundle / ARCHIVE) as archive:
        entries = archive.infolist()
        if len(entries) != len(expected) + 1 or {info.filename for info in entries} != {*expected, MANIFEST}:
            raise HandoffError("压缩包与交接清单文件不一致")
        for info in entries:
            mode = info.external_attr >> 16
            if info.is_dir() or (stat.S_IFMT(mode) not in (0, stat.S_IFREG)) or info.flag_bits & 1:
                raise HandoffError("压缩包包含非常规文件")
            if info.filename == MANIFEST:
                if info.file_size != len(content) or archive.read(info) != content:
                    raise HandoffError("包内外交接清单不一致")
                continue
            record = expected[info.filename]
            if info.file_size != record["size"]:
                raise HandoffError(f"压缩文件大小不符：{info.filename}")
            with archive.open(info) as stream:
                if _hash(stream) != (record["size"], record["sha256"]):
                    raise HandoffError(f"原始文件 SHA256 校验失败：{info.filename}")
        _validate_ledgers(lambda name: _json_entry(archive, name))
        for name in expected:
            if name.startswith("data/raw/") and name.endswith(".meta.json"):
                meta = _json(_json_entry(archive, name))
                extension = ".bsp" if name == "data/raw/astronomy/de421.meta.json" else ".json"
                payload = name.removesuffix(".meta.json") + extension
                if not isinstance(meta, dict) or payload not in expected or meta.get("sha256") != expected[payload]["sha256"]:
                    raise HandoffError(f"原始缓存与来源 SHA256 不符：{name}")
    return manifest


def extract_bundle(bundle, destination, *, recipient, accept_transfer=False):
    """Receive into a new directory; offline receipts keep ledgers as evidence."""
    bundle = Path(bundle).resolve(strict=True)
    archive_sha256 = _file_hash(bundle / ARCHIVE)[1]
    manifest = verify_bundle(bundle)
    if _owner(recipient) != manifest["ownership"]["recipient"]:
        raise HandoffError("接收负责人应与交接约定一致")
    transfer = manifest["purpose"] == "transfer"
    if transfer != accept_transfer:
        raise HandoffError("职责移交包需使用 --accept-transfer；离线包按离线用途接收")
    destination = _new_destination(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".handoff-", dir=destination.parent) as scratch:
        staged = Path(scratch) / "received"
        staged.mkdir()
        with zipfile.ZipFile(bundle / ARCHIVE) as archive:
            for record in manifest["files"]:
                name = record["path"]
                relative = PurePosixPath(name)
                if not transfer and name in (f"data/{ledger}" for ledger in LEDGERS):
                    relative = PurePosixPath("handoff/source_state") / relative.name
                target = staged.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as source, target.open("xb") as output:
                    if _hash(source, output) != (record["size"], record["sha256"]):
                        raise HandoffError("解包时源包发生变化，请重新校验")
        if _file_hash(bundle / ARCHIVE)[1] != archive_sha256:
            raise HandoffError("解包时源包发生变化，请重新校验")
        receipt = {"format_version": 1, "received_at": datetime.now(timezone.utc).isoformat(),
                   "purpose": manifest["purpose"], "ownership": manifest["ownership"],
                   "source_owner": manifest["ownership"]["source_owner"],
                   "recipient": manifest["ownership"]["recipient"],
                   "download_owner": manifest["ownership"]["download_owner"],
                   "archive_sha256": archive_sha256,
                   "manifest": manifest}
        (staged / "data").mkdir(exist_ok=True)
        (staged / "data/handoff_receipt.json").write_bytes(_encoded(receipt))
        staged.rename(destination)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="在数据任务锁下制作新快照目录")
    export.add_argument("--data-dir", type=Path, default=ROOT / "data")
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--owner", required=True)
    export.add_argument("--recipient", required=True)
    export.add_argument("--purpose", choices=("offline", "transfer"), default="offline")
    export.add_argument("--source-stopped", action="store_true", help="原负责人已停止续跑，由接收人承担后续下载")
    verify = commands.add_parser("verify", help="校验包、文件 SHA256、来源元数据及移交约定")
    verify.add_argument("bundle", type=Path)
    extract = commands.add_parser("extract", help="验证后接收到新的目录")
    extract.add_argument("bundle", type=Path)
    extract.add_argument("--destination", type=Path, required=True)
    extract.add_argument("--recipient", required=True)
    extract.add_argument("--accept-transfer", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export_bundle(args.data_dir, args.output, owner=args.owner, recipient=args.recipient,
                                   purpose=args.purpose, source_stopped=args.source_stopped)
        elif args.command == "verify":
            result = verify_bundle(args.bundle)
        else:
            receipt = extract_bundle(args.bundle, args.destination, recipient=args.recipient, accept_transfer=args.accept_transfer)
            result = receipt["manifest"]
        print(json.dumps({"ok": True, "purpose": result["purpose"], "ownership": result["ownership"],
                          "files": len(result["files"]), "bytes": sum(row["size"] for row in result["files"])}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
