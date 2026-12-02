# -*- coding: utf-8 -*-
"""Regenerate the 25-case golden baseline from current evidence packages."""
from __future__ import annotations

import json
import sys
from pathlib import Path


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from scorer import evidence  # noqa: E402
from scorer import rules  # noqa: E402
from scorer.pipeline import load_human  # noqa: E402


def main() -> int:
    if "--update-golden" not in sys.argv:
        print("refusing to overwrite golden; rerun with --update-golden after reviewing intended behavior changes")
        return 1
    humans = load_human()
    output = BASE / "tests" / "golden.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for case in evidence.load_cases():
        item = evidence.build_evidence(case)
        decision = rules.decide(item)
        rows.append(
            {
                "case_id": item["case_id"],
                "human": humans.get(item["case_id"], "?"),
                "v03": decision["conclusion"],
                "rule": decision["rule_id"],
                "labels_used": decision["labels_used"],
                "evidence_hash": item["evidence_hash"],
            }
        )
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    agreed = sum(1 for row in rows if row["human"] == row["v03"])
    print("golden=%d agree=%d" % (len(rows), agreed))
    print("saved:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
