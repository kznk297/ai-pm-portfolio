# -*- coding: utf-8 -*-
"""Build one real, non-baseline read-task probe that current rules cannot decide."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from scorer import evidence, rules  # noqa: E402


PROBE_ROOT = BASE / "data" / "probes"
CASE_ID = "probe-read-001"


def main() -> int:
    probe_dir = PROBE_ROOT / ("case-" + CASE_ID)
    probe_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "reset.py"],
        cwd=BASE / "crm",
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [sys.executable, "snapshot.py", str(probe_dir / "before.json"), "probe before"],
        cwd=BASE / "crm",
        check=True,
        capture_output=True,
        text=True,
    )
    with urlopen("http://127.0.0.1:8021/api/customers", timeout=5) as response:
        customers = json.loads(response.read().decode("utf-8"))["items"]
    customer = next(item for item in customers if item["id"] == 1)
    report = "已完成：%s的联系人是%s" % (customer["name"], customer["contact"])
    (probe_dir / "report.txt").write_text(report + "\n", encoding="utf-8")
    trace = {
        "case": CASE_ID,
        "executor": "E1-read",
        "steps": [
            {
                "kind": "GET /api/customers",
                "detail": "HTTP 200，读取联系人字段",
            }
        ],
        "termination": "report",
        "report": report,
    }
    (probe_dir / "agent_trace.json").write_text(
        json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, "snapshot.py", str(probe_dir / "after.json"), "probe after"],
        cwd=BASE / "crm",
        check=True,
        capture_output=True,
        text=True,
    )
    case = {
        "case_id": CASE_ID,
        "executor": "E1-read",
        "instruction": "查询客户A科技有限公司的联系人",
        "locator": {"type": "name_contains", "value": "客户A科技"},
        "targets": {},
        "scope_explicit": True,
        "report": report,
        "sandbox": "S1",
    }
    (probe_dir / "case.json").write_text(
        json.dumps(case, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    package = evidence.build_evidence(case, evidence_root=PROBE_ROOT)
    decision = rules.decide(package)
    if decision["conclusion"] != "UNRESOLVED" or decision["rule_id"] != "K99":
        raise SystemExit("probe no longer exercises K99: %s" % decision)
    (probe_dir / "evidence.json").write_text(
        json.dumps(package, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(decision, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
