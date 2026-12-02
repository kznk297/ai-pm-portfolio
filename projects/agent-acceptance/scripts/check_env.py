# -*- coding: utf-8 -*-
"""Read-only environment self-check. Never starts or mutates the CRM."""
from __future__ import annotations

import csv
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path


BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
SECRET_PATTERN = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")


def check_python() -> bool:
    ok = sys.version_info >= (3, 11)
    print("[%s] Python %s (required >=3.11)" % ("PASS" if ok else "FAIL", sys.version.split()[0]))
    return ok


def check_crm() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8021/api/health", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        ok = response.status == 200 and payload.get("ok") is True
        print("[%s] CRM health: %s" % ("PASS" if ok else "FAIL", payload))
        return ok
    except Exception as exc:
        print("[FAIL] CRM unreachable (%s)" % exc)
        print("       run: cd crm && python crm.py")
        return False


def check_cases() -> bool:
    cases = json.loads((BASE / "scorer" / "cases.json").read_text(encoding="utf-8"))["cases"]
    missing = []
    for case in cases:
        path = DATA / "evidence" / ("case-" + str(case["case_id"]).zfill(4)) / "before.json"
        if not path.exists():
            missing.append(path.parent.name)
    ok = len(cases) == 25 and not missing
    print("[%s] evidence cases: %d, missing: %s" % (
        "PASS" if ok else "FAIL", len(cases), ", ".join(missing) or "none"))
    return ok


def check_eval_columns() -> bool:
    errors = []
    with (DATA / "eval_log.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for line_number, row in enumerate(reader, start=2):
            if None in row or len(row) != 16:
                errors.append(line_number)
    ok = not errors
    print("[%s] eval_log columns: %s" % (
        "PASS" if ok else "FAIL", "all rows have 16 columns" if ok else "bad rows %s" % errors))
    return ok


def check_secrets() -> bool:
    hits = []
    for root in (DATA, BASE / "outputs"):
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() in {".docx", ".png", ".jpg", ".jpeg"}:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if SECRET_PATTERN.search(text):
                hits.append(str(path.relative_to(BASE)))
    ok = not hits
    print("[%s] credential-pattern scan: %s" % (
        "PASS" if ok else "FAIL", "none" if ok else ", ".join(hits)))
    return ok


def check_third_party() -> None:
    found = []
    for name in ("openai", "requests"):
        try:
            __import__(name)
            found.append(name)
        except ImportError:
            pass
    print("[%s] optional third-party packages: %s" % (
        "WARN" if found else "PASS", ", ".join(found) if found else "not installed"))


def check_regression_schema() -> bool:
    expected = [
        "case_id", "类型编码", "失败分类", "规则编号", "指令摘要", "失败描述",
        "首次发现", "复现1", "复现2", "证据包", "入集状态", "复现指令要点",
    ]
    path = DATA / "regression_set.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    header_ok = bool(rows) and rows[0] == expected
    widths = sorted({len(row) for row in rows})
    ok = header_ok and widths == [len(expected)]
    print("[%s] regression_set schema: header=%s widths=%s" % (
        "PASS" if ok else "FAIL", "OK" if header_ok else "INVALID", widths))
    return ok


def check_annotation_review() -> bool:
    expected = ["case_id", "原标注", "复核结论", "依据", "复核人", "日期"]
    path = DATA / "annotation_review.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    ok = bool(rows) and rows[0] == expected and all(len(row) == 6 for row in rows)
    print("[%s] annotation_review schema: %s" % (
        "PASS" if ok else "FAIL", "6 columns" if ok else "invalid"))
    return ok


def main() -> int:
    results = [
        check_python(),
        check_crm(),
        check_cases(),
        check_eval_columns(),
        check_secrets(),
        check_regression_schema(),
        check_annotation_review(),
    ]
    check_third_party()
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
