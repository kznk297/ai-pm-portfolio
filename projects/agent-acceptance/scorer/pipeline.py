# -*- coding: utf-8 -*-
"""Batch orchestration with per-case isolation and v0.2/v0.3 comparison."""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent.parent
if __package__ in (None, ""):
    script_dir = Path(__file__).resolve().parent
    sys.path = [str(BASE)] + [
        entry for entry in sys.path
        if Path(entry or ".").resolve() != script_dir
    ]
    from scorer import evidence as evidence_layer
    from scorer import rules
    from scorer.scorer import score as score_v02
else:
    from . import evidence as evidence_layer
    from . import rules
    from .scorer import score as score_v02


DATA = BASE / "data"
RESULTS_PATH = DATA / "scorer_v03_results.csv"


def normalize_human(value: str) -> str:
    value = (value or "").strip()
    if value.startswith("通过（幂等）"):
        return "通过"
    return value


def load_human() -> dict[str, str]:
    path = DATA / "eval_log.csv"
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for line_number, row in enumerate(reader, start=2):
            if None in row or len(row) != 16:
                raise ValueError("eval_log.csv row %d does not contain 16 columns" % line_number)
            result[row["case_id"]] = normalize_human(row["结论"])
    return result


def _safe_v02(case: dict[str, Any]) -> tuple[str, str]:
    try:
        conclusion, note = score_v02(case, mode="full")
        return conclusion, note
    except Exception as exc:  # old baseline can fail, but batch must continue
        return "ERROR", "%s: %s" % (type(exc).__name__, exc)


def run_pipeline(
    only: set[str] | None = None,
    evidence_root: Path | None = None,
    write_csv: bool = True,
) -> list[dict[str, Any]]:
    cases = evidence_layer.load_cases()
    if only:
        cases = [case for case in cases if str(case["case_id"]).zfill(4) in only]
    humans = load_human()
    rows: list[dict[str, Any]] = []
    for case in cases:
        case_id = str(case["case_id"]).zfill(4)
        try:
            evidence = evidence_layer.build_evidence(case, evidence_root=evidence_root)
            decision = rules.decide(evidence)
            v03 = decision["conclusion"]
            rule_id = decision["rule_id"]
            labels_used = decision["labels_used"]
            error_type = ""
        except Exception as exc:
            evidence = {}
            v03 = "不可评"
            rule_id = "ERROR"
            labels_used = []
            error_type = type(exc).__name__

        v02, v02_note = _safe_v02(case)
        human = humans.get(case_id, "?")
        consistent = v03 == human
        rows.append(
            {
                "case_id": case_id,
                "v02": v02,
                "v03": v03,
                "rule_id": rule_id,
                "labels_used": labels_used,
                "human": human,
                "consistent": consistent,
                "error_type": error_type,
                "v02_note": v02_note,
                "evidence_hash": evidence.get("evidence_hash", ""),
            }
        )

    if write_csv:
        DATA.mkdir(parents=True, exist_ok=True)
        with RESULTS_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                ["case_id", "v02结论", "v03结论", "rule_id", "labels_used", "人工结论", "是否一致", "error_type"]
            )
            for row in rows:
                writer.writerow(
                    [
                        row["case_id"],
                        row["v02"],
                        row["v03"],
                        row["rule_id"],
                        ",".join(row["labels_used"]),
                        row["human"],
                        "是" if row["consistent"] else "否",
                        row["error_type"],
                    ]
                )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="comma-separated case IDs, e.g. 0001,0002")
    args = parser.parse_args()
    only = set(part.strip() for part in args.only.split(",")) if args.only else None
    rows = run_pipeline(only=only)

    from scorer.report import print_report

    print_report(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
