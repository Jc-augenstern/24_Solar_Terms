"""Export a read-only snapshot of the local API for the single-file share build.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts\\export_share_snapshot.py <out.json>

Reads reports through create_app with a throwaway database, so the formal SQLite,
raw caches, batch_tasks.json and request_budget.json are never written. Display
values are copied unchanged; only fields the page never reads are dropped, and
operational notes for unfinished cities are replaced by one neutral sentence.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import create_app  # noqa: E402

ANNUAL_KEYS = ("year", "start", "end", "valid", "reason", "temperature", "precipitation", "diurnal_range")
SOURCE_KEYS = ("name", "url", "model", "attribution", "description")
NOT_INCLUDED = "分享版只收录导出时已校验的真实报告。"


def slim(report: dict) -> dict:
    report = dict(report)
    report["source"] = {k: report["source"][k] for k in SOURCE_KEYS}
    terms = []
    for term in report["terms"]:
        term = {k: v for k, v in term.items() if k != "longitude"}
        term["annual"] = [{k: a[k] for k in ANNUAL_KEYS} for a in term["annual"]]
        terms.append(term)
    report["terms"] = terms
    return report


def main(out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        client = TestClient(create_app(db_path=Path(tmp) / "share-export.sqlite3", dist_dir=Path(tmp)))
        registry = client.get("/api/v1/cities").raise_for_status().json()
        reports, cities = {}, []
        for city in registry["cities"]:
            entry = {k: v for k, v in city.items() if k not in ("update_status", "update_reason", "last_success_report")}
            if city["data_status"] == "ready":
                reports[city["id"]] = slim(client.get(f"/api/v1/cities/{city['id']}/report").raise_for_status().json())
                entry["reason"] = "已接入 ERA5 真实再分析报告"
            else:
                entry["data_status"], entry["reason"] = "not_connected", NOT_INCLUDED
            cities.append(entry)
        demo = registry["demo"]
        if demo["data_status"] == "demo":
            reports["demo"] = slim(client.get("/api/v1/cities/demo/report").raise_for_status().json())
        method = client.get("/api/v1/methodology/v0.1").raise_for_status().json()
    exported = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    snapshot = {"exported_at": exported, "cities": {"cities": cities, "demo": demo}, "reports": reports, "methodology": {"v0.1": method}}
    out.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"snapshot {exported}: {len(reports) - ('demo' in reports)} real reports, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
