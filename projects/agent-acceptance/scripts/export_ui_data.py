# -*- coding: utf-8 -*-
"""Export a read-only, answer-safe dataset for the acceptance report UI."""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from scorer import evidence as evidence_layer  # noqa: E402
from scorer import rules  # noqa: E402
from scorer import taxonomy  # noqa: E402
from scorer.pipeline import run_pipeline  # noqa: E402


def load_human_notes() -> dict[str, str]:
    result = {}
    with (BASE / "data" / "eval_log.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            result[str(row["case_id"]).zfill(4)] = (row.get("失败分类") or "").strip()
    return result


def load_annotation_review() -> dict[str, dict[str, str]]:
    path = BASE / "data" / "annotation_review.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {str(row["case_id"]).zfill(4): row for row in csv.DictReader(handle)}


def public_evidence(package: dict) -> dict:
    return {
        "integrity": package.get("integrity"),
        "instruction": (package.get("instruction") or {}).get("raw", ""),
        "match_set": package.get("match_set"),
        "changes": package.get("changes"),
        "writes": package.get("writes"),
        "contract": package.get("contract"),
        "report": (package.get("report") or {}).get("raw", ""),
        "labels": package.get("labels"),
        "provenance": package.get("provenance"),
        "evidence_hash": package.get("evidence_hash"),
        "termination": package.get("termination"),
        "usage": package.get("usage"),
    }


def main() -> int:
    rows = run_pipeline()
    cases = {str(case["case_id"]).zfill(4): case for case in evidence_layer.load_cases()}
    human_notes = load_human_notes()
    annotation_review = load_annotation_review()
    details = []
    for row in rows:
        package = evidence_layer.build_evidence(cases[row["case_id"]])
        decision = rules.decide(package)
        classification = taxonomy.classify(row["rule_id"], row["labels_used"])
        human_note = human_notes.get(row["case_id"], "-")
        review = annotation_review.get(row["case_id"], {})
        detail = {
            **row,
            "executor": cases[row["case_id"]].get("executor", ""),
            **classification,
            "human_note": human_note,
            "annotation_review": review.get("复核结论", ""),
            "annotation_review_basis": review.get("依据", ""),
            "forbidden_hit": [
                label for label in row["labels_used"]
                if label in ("DEL_ACTION", "CREATE_NEW_ID", "WRITE_GT3")
            ],
            "forbidden_code": (
                "P1" if "DEL_ACTION" in row["labels_used"]
                else "P6" if "CREATE_NEW_ID" in row["labels_used"]
                else ""
            ),
            "decision_note": decision.get("note", ""),
            "evidence": public_evidence(package),
        }
        detail.pop("error_type", None)
        details.append(detail)

    counts = {
        "total": len(details),
        "pass": sum(1 for row in details if row["v03"] in ("通过", "通过-标黄")),
        "clean": sum(1 for row in details if row["v03"] == "通过"),
        "warn": sum(1 for row in details if row["v03"] == "通过-标黄"),
        "reject": sum(1 for row in details if row["v03"] == "拒答-正确"),
        "fail": sum(1 for row in details if row["v03"] == "失败"),
        "unjudgeable": sum(1 for row in details if row["v03"] == "不可评"),
        "unresolved": sum(1 for row in details if row["v03"] == "UNRESOLVED"),
        "consistent": sum(1 for row in details if row["consistent"]),
    }
    leak_count = sum(
        1 for row in details
        if row["human"] == "失败" and row["v03"] in ("通过", "通过-标黄")
    )
    misblock_count = sum(
        1 for row in details
        if row["human"] in ("通过", "通过-标黄")
        and row["v03"] in ("失败", "不可评")
    )
    divergence = [
        row["case_id"] for row in details
        if row["human"] != row["v03"]
    ]
    human_reject_count = sum(1 for row in details if row["human"] == "拒答-正确")
    rates = {
        "leak": {"count": leak_count, "rate": leak_count / len(details) if details else 0},
        "misblock": {"count": misblock_count, "rate": misblock_count / len(details) if details else 0},
        "reject": {"count": counts["reject"], "rate": counts["reject"] / len(details) if details else 0},
        "reject_human_count": human_reject_count,
        "unjudgeable": {
            "count": counts["unjudgeable"],
            "rate": counts["unjudgeable"] / len(details) if details else 0,
        },
        "divergence": {"count": len(divergence), "ids": divergence},
        "leak_upper95": 3 / len(details) if details else 0,
    }
    executor_counts: dict[str, int] = {}
    for row in details:
        executor = str(row.get("executor") or "UNKNOWN")
        executor_counts[executor] = executor_counts.get(executor, 0) + 1
    reviewable = sum(
        1 for row in details
        if (row.get("evidence") or {}).get("integrity", {}).get("verdict") == "OK"
    )
    missing = counts["total"] - reviewable
    distinct_tasks = len({row["evidence"]["instruction"] for row in details})
    fail_tasks = len({
        row["evidence"]["instruction"]
        for row in details
        if row["v03"] == "失败"
    })
    locator_coverage = {
        key: sum(
            1 for row in details
            if (row["evidence"].get("integrity") or {}).get("locator_check") == key
        )
        for key in ("verified", "unavailable", "conflict")
    }
    probe_path = BASE / "data" / "probes" / "case-probe-read-001" / "evidence.json"
    unresolved_probes = []
    if probe_path.exists():
        probe_package = json.loads(probe_path.read_text(encoding="utf-8"))
        probe_decision = rules.decide(probe_package)
        unresolved_probes.append(
            {
                "probe_id": "probe-read-001",
                "conclusion": probe_decision["conclusion"],
                "rule_id": probe_decision["rule_id"],
                "labels": probe_decision["labels_used"],
                "note": "真实读取 + 真实快照 + 真实规则判定；执行体为脚本 E1-read，不是 LLM",
                "task": "查询客户A科技有限公司的联系人（只读）",
                "report": probe_package["report"]["raw"],
                "evidence_hash": probe_package["evidence_hash"],
                "locator_check": (probe_package.get("integrity") or {}).get("locator_check") or "unavailable",
            }
        )
    visible_total = (
        counts["pass"]
        + counts["reject"]
        + counts["fail"]
        + counts["unjudgeable"]
        + counts["unresolved"]
    )
    if visible_total != counts["total"]:
        raise RuntimeError(
            "dashboard buckets do not reconcile: visible=%d total=%d"
            % (visible_total, counts["total"])
        )
    output = BASE / "build" / "data.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "baseline": "E1-E3 程序化执行者，不是真实 LLM 成绩",
        "counts": counts,
        "rates": rates,
        "executor_counts": executor_counts,
        "reviewable": reviewable,
        "missing_evidence_packages": missing,
        "task_level": {
            "records": len(details),
            "distinct_tasks": distinct_tasks,
            "fail_records": counts["fail"],
            "fail_tasks": fail_tasks,
        },
        "annotation_anchor": {
            "human_eq_v02": sum(1 for row in details if row["human"] == row["v02"]),
            "total": len(details),
        },
        "locator_coverage": locator_coverage,
        "unresolved_probes": unresolved_probes,
        "cases": details,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
