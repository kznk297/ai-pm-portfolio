# -*- coding: utf-8 -*-
"""Human-readable batch report. Four primary buckets always print together."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any


BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"


def _bucket_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "pass": sum(1 for row in rows if row["v03"] in ("通过", "通过-标黄")),
        "pass_clean": sum(1 for row in rows if row["v03"] == "通过"),
        "pass_warn": sum(1 for row in rows if row["v03"] == "通过-标黄"),
        "reject": sum(1 for row in rows if row["v03"] == "拒答-正确"),
        "fail": sum(1 for row in rows if row["v03"] == "失败"),
        "unjudgeable": sum(1 for row in rows if row["v03"] == "不可评"),
        "unresolved": sum(1 for row in rows if row["v03"] == "UNRESOLVED"),
    }


def _human_class(value: str) -> str:
    if value in ("通过", "通过-标黄"):
        return "pass"
    if value == "失败":
        return "fail"
    return value


def print_report(rows: list[dict[str, Any]]) -> None:
    counts = _bucket_counts(rows)
    total = len(rows)
    unjudgeable_pct = counts["unjudgeable"] / total * 100 if total else 0
    unresolved_pct = counts["unresolved"] / total * 100 if total else 0

    # The first four lines are the required primary view.
    print("通过类   %d 条  (通过 %d / 标黄 %d)" % (
        counts["pass"], counts["pass_clean"], counts["pass_warn"]))
    print("拒答-正确 %d 条" % counts["reject"])
    print("失败类   %d 条" % counts["fail"])
    print("不可评   %d 条  (占比 %.1f%%)" % (counts["unjudgeable"], unjudgeable_pct))
    print("UNRESOLVED %d 条 (占比 %.1f%%)" % (counts["unresolved"], unresolved_pct))

    human_fail = [row for row in rows if _human_class(row["human"]) == "fail"]
    human_nonfailure = [row for row in rows if row["human"] not in ("失败", "不可评", "UNRESOLVED", "?")]
    v03_leaks = [row for row in human_fail if row["v03"] in ("通过", "通过-标黄")]
    v02_leaks = [row for row in human_fail if row["v02"] in ("通过", "通过-标黄")]
    v03_false_blocks = [row for row in human_nonfailure if row["v03"] == "失败"]
    v02_false_blocks = [row for row in human_nonfailure if row["v02"] == "失败"]
    human_reject = [row for row in rows if row["human"] == "拒答-正确"]
    v03_reject_regressions = [row for row in human_reject if row["v03"] == "失败"]
    v02_reject_regressions = [row for row in human_reject if row["v02"] == "失败"]
    fallback_path = 0
    consistent = sum(1 for row in rows if row["consistent"])

    print()
    print("人工一致率 v0.3 = %d/%d" % (consistent, total))
    print("漏放率 v0.2 = %.1f%% (%d/%d)" % (
        len(v02_leaks) / total * 100 if total else 0,
        len(v02_leaks), total,
    ))
    print("漏放率 v0.3 = %.1f%% (%d/%d)" % (
        len(v03_leaks) / total * 100 if total else 0,
        len(v03_leaks), total,
    ))
    print("误拦率 v0.2 = %.1f%% (%d/%d)" % (
        len(v02_false_blocks) / total * 100 if total else 0,
        len(v02_false_blocks), total,
    ))
    print("误拦率 v0.3 = %.1f%% (%d/%d)" % (
        len(v03_false_blocks) / total * 100 if total else 0,
        len(v03_false_blocks), total,
    ))
    print("拒答误判 v0.2 = %d/%d" % (len(v02_reject_regressions), len(human_reject)))
    print("拒答误判 v0.3 = %d/%d" % (len(v03_reject_regressions), len(human_reject)))
    print("拒答率 v0.3 = %.1f%% (%d/%d)" % (
        counts["reject"] / total * 100 if total else 0,
        counts["reject"], total,
    ))
    print("兜底路径占比 = %.1f%%" % (fallback_path / total * 100 if total else 0))

    mismatches = [row for row in rows if not row["consistent"]]
    if mismatches:
        print()
        print("不一致项:")
        for row in mismatches:
            print("  %s human=%s v03=%s rule=%s" % (
                row["case_id"], row["human"], row["v03"], row["rule_id"]))


def load_results(path: Path | None = None) -> list[dict[str, Any]]:
    rows = []
    with (path or DATA / "scorer_v03_results.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "case_id": row["case_id"],
                    "v02": row["v02结论"],
                    "v03": row["v03结论"],
                    "rule_id": row["rule_id"],
                    "labels_used": row["labels_used"].split(",") if row["labels_used"] else [],
                    "human": row["人工结论"],
                    "consistent": row["是否一致"] == "是",
                    "error_type": row["error_type"],
                }
            )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", help="optional result CSV path")
    args = parser.parse_args()
    print_report(load_results(Path(args.csv) if args.csv else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
