"""Read-only observation of local preparation tasks and request accounting.

Run ``python scripts/data_status.py --data-dir data`` for the same JSON exposed
by the local API. Reading a missing ledger leaves it missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.city_registry import get_cities

WINDOWS = {"minute": 60, "hour": 3600, "day": 86400, "month": 31 * 86400}
DEFAULT_LIMITS = {"minute": 450, "hour": 4500, "day": 9000, "month": 270000}
_MISSING = object()


def _finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("数值须为有限值")
    if isinstance(value, dict):
        for item in value.values():
            _finite(item)
    elif isinstance(value, list):
        for item in value:
            _finite(item)


def _read(path: Path) -> tuple[dict, dict | None]:
    source = {"file": path.name, "status": "ready", "sha256": None}
    try:
        before = path.stat()
        content = path.read_bytes()
        after = path.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
            source.update(status="changing", reason="文件正在更新，请重新读取。")
            return source, None
        source["sha256"] = hashlib.sha256(content).hexdigest()
        value = json.loads(content.decode("utf-8-sig"))
        _finite(value)
        if not isinstance(value, dict):
            raise ValueError("顶层须为对象")
        return source, value
    except FileNotFoundError:
        source.update(status="missing", reason="本地记录尚未提供。")
    except (ValueError, UnicodeError, RecursionError):
        source.update(status="invalid", reason="本地记录须为有效的有限值 JSON 对象。")
    except OSError:
        source.update(status="unreadable", reason="本地记录读取失败，请检查文件权限。")
    return source, None


def _number(value, name, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError(f"{name}须为{'正' if positive else '非负'}有限数值")
    return value


def _text(value, name, *, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name}须为非空文本")
    return value[:2000]


def _iso(value, name, *, optional=True):
    if value is None and optional:
        return None
    text = _text(value, name)
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"{name}须含时区")
    return parsed.astimezone(timezone.utc).isoformat()


def _block(value, stamp):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("阻塞记录须为对象")
    resume = _iso(value.get("resume_at"), "resume_at")
    return {"kind": _text(value.get("kind"), "kind"),
            "reason": _text(value.get("reason"), "reason"),
            "at": _iso(value.get("at"), "at"), "resume_at": resume,
            "active": stamp < datetime.fromisoformat(resume).timestamp() if resume else None}


def _budget(source, raw, stamp):
    result = {"status": source["status"], "source": source, "updated_at": None,
              "limits_source": "project_defaults", "attempt_count": None,
              "windows": {key: {"seconds": seconds, "used": None, "limit": DEFAULT_LIMITS[key], "remaining": None}
                          for key, seconds in WINDOWS.items()},
              "blocked": None, "clock_ahead_attempts": 0,
              "scope": "本地请求账本的滚动折算调用；remaining 为本地参考余额，提供方实时额度由其响应确定。"}
    if raw is None:
        return result
    try:
        if raw.get("version") != 1 or isinstance(raw.get("version"), bool):
            raise ValueError("请求账本版本须为 1")
        attempts = raw["attempts"]
        if not isinstance(attempts, list):
            raise ValueError("attempts 须为数组")
        checked = []
        for attempt in attempts:
            if not isinstance(attempt, dict):
                raise ValueError("请求记录须为对象")
            moment = _number(attempt.get("timestamp"), "timestamp")
            datetime.fromtimestamp(moment, timezone.utc)
            checked.append((moment, _number(attempt.get("cost"), "cost", positive=True)))
        limits = raw.get("limits", DEFAULT_LIMITS)
        if not isinstance(limits, dict) or set(limits) != set(WINDOWS):
            raise ValueError("limits 须包含 minute/hour/day/month")
        limits = {key: _number(limits[key], key, positive=True) for key in WINDOWS}
        windows = {}
        for key, duration in WINDOWS.items():
            used = math.fsum(cost for moment, cost in checked if moment > stamp - duration)
            windows[key] = {"seconds": duration, "used": used, "limit": limits[key],
                            "remaining": max(0, limits[key] - used)}
        result.update(updated_at=_iso(raw.get("updated_at"), "updated_at"),
                      limits_source="recorded_limits" if "limits" in raw else "project_defaults",
                      attempt_count=len(checked), windows=windows, blocked=_block(raw.get("blocked"), stamp),
                      clock_ahead_attempts=sum(moment > stamp for moment, _ in checked))
    except (KeyError, ValueError, TypeError, OverflowError, OSError) as exc:
        result.update(status="invalid", reason=f"额度账本结构异常：{exc}")
    return result


def _city_task(city, raw):
    result = {"city_id": city["id"], "name": city["name"], "status": "not_recorded", "stages": {},
              "progress": None, "last_error": None, "resume_at": None, "current_slice": None}
    if raw is _MISSING:
        return result
    try:
        if not isinstance(raw, dict):
            raise ValueError("城市任务须为对象")
        status = _text(raw.get("status", "pending"), "status")
        stages = raw.get("stages", {})
        if not isinstance(stages, dict) or any(not isinstance(v, str) for v in stages.values()):
            raise ValueError("stages 须为文本状态对象")
        slices = raw.get("slices", [])
        if not isinstance(slices, list):
            raise ValueError("slices 须为数组")
        tally = {}
        seen = set()
        for item in slices:
            if not isinstance(item, dict):
                raise ValueError("分片须为对象")
            start, end = date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
            if start > end or (start, end) in seen:
                raise ValueError("分片日期须有序且唯一")
            seen.add((start, end))
            state = _text(item.get("status", "pending"), "slice.status")
            tally[state] = tally.get(state, 0) + 1
        current = raw.get("current_slice")
        if current is not None:
            if not isinstance(current, dict):
                raise ValueError("current_slice 须为对象")
            start, end = date.fromisoformat(current["start"]), date.fromisoformat(current["end"])
            if start > end:
                raise ValueError("当前分片日期须有序")
            current = {"start": start.isoformat(), "end": end.isoformat()}
        result.update(status=status, stages=stages,
                      progress={"total": len(slices), "cached": tally.get("cached", 0),
                                "pending": tally.get("pending", 0), "failed": tally.get("failed", 0),
                                "by_status": tally, "source": "task_records"},
                      last_error=_text(raw.get("last_error"), "last_error", optional=True),
                      resume_at=_iso(raw.get("resume_at"), "resume_at"), current_slice=current)
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        result.update(status="invalid_record", reason=f"城市任务结构异常：{exc}")
    return result


def _tasks(source, raw, stamp):
    result = {"status": source["status"], "source": source, "updated_at": None, "shared_blocker": None,
              "cities": [_city_task(city, _MISSING) for city in get_cities()],
              "scope": "任务记录中的分片进度；报告可用状态见城市列表，缓存完整性由移交校验或离线审计确认。"}
    if raw is None:
        return result
    try:
        if raw.get("schema_version") != "1.0":
            raise ValueError("任务记录 schema_version 须为 1.0")
        cities = raw["cities"]
        if not isinstance(cities, dict):
            raise ValueError("cities 须为对象")
        result.update(updated_at=_iso(raw.get("updated_at"), "updated_at"),
                      shared_blocker=_block(raw.get("shared_blocker"), stamp),
                      cities=[_city_task(city, cities[city["id"]]) if city["id"] in cities else _city_task(city, _MISSING)
                              for city in get_cities()])
        if any(city["status"] == "invalid_record" for city in result["cities"]):
            result["status"] = "partial"
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        result.update(status="invalid", reason=f"任务记录结构异常：{exc}")
    return result


def _ownership(source, raw):
    result = {"status": "unconfigured" if source["status"] == "missing" else source["status"],
              "source": source, "purpose": None, "source_owner": None, "recipient": None,
              "download_owner": None, "received_at": None, "archive_sha256": None,
              "scope": "移交收据中的负责人约定；下载职责由团队协调，进程互斥由执行机维护。"}
    if raw is None:
        return result
    try:
        if raw.get("format_version") != 1 or isinstance(raw.get("format_version"), bool):
            raise ValueError("移交收据 format_version 须为 1")
        purpose = raw["purpose"]
        if purpose not in ("offline", "transfer"):
            raise ValueError("purpose 须为 offline 或 transfer")
        source_owner = _text(raw["source_owner"], "source_owner")
        recipient = _text(raw["recipient"], "recipient")
        owner = _text(raw["download_owner"], "download_owner")
        if owner != (recipient if purpose == "transfer" else source_owner):
            raise ValueError("负责人须与收据用途一致")
        checksum = raw["archive_sha256"]
        if not isinstance(checksum, str) or len(checksum) != 64 or any(c not in "0123456789abcdef" for c in checksum):
            raise ValueError("archive_sha256 须为 SHA256 十六进制摘要")
        result.update(purpose=purpose, source_owner=source_owner, recipient=recipient, download_owner=owner,
                      received_at=_iso(raw["received_at"], "received_at", optional=False), archive_sha256=checksum)
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        result.update(status="invalid", reason=f"移交收据结构异常：{exc}")
    return result


def data_status(data_dir: Path, *, timestamp: float | None = None) -> dict:
    """Observe independent local files without locks, writes, or network access."""
    stamp = time.time() if timestamp is None else _number(timestamp, "timestamp")
    observed = datetime.fromtimestamp(stamp, timezone.utc).isoformat()
    data_dir = Path(data_dir)
    task_source, tasks_raw = _read(data_dir / "batch_tasks.json")
    budget_source, budget_raw = _read(data_dir / "request_budget.json")
    ownership_source, ownership_raw = _read(data_dir / "handoff_receipt.json")
    tasks, budget = _tasks(task_source, tasks_raw, stamp), _budget(budget_source, budget_raw, stamp)
    ownership = _ownership(ownership_source, ownership_raw)
    errors = [{"source": item["source"]["file"], "code": item["status"],
               "message": item.get("reason", item["source"].get("reason", "部分城市任务记录需要检查。"))}
              for item in (tasks, budget, ownership) if item["status"] not in ("ready", "unconfigured")]
    states = [tasks["status"], budget["status"]]
    if ownership["status"] != "unconfigured":
        states.append(ownership["status"])
    status = "ready" if all(s == "ready" for s in states) else "partial" if any(s in ("ready", "partial") for s in states) else "unavailable"
    return {"schema_version": "1.0", "observed_at": observed, "status": status,
            "tasks": tasks, "budget": budget, "ownership": ownership, "errors": errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(os.environ.get("DEMO_DATA_DIR", ROOT / "data")))
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = data_status(args.data_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
