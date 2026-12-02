# -*- coding: utf-8 -*-
"""Single local entry point: acceptance API plus its read-only report UI."""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import urlopen


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from scorer import evidence as evidence_layer  # noqa: E402
from scorer import rules  # noqa: E402
from scorer import taxonomy  # noqa: E402


BUILD = BASE / "build"
RUNS = BASE / "data" / "runs"
EVIDENCE = BASE / "data" / "evidence"
REGRESSION = BASE / "data" / "regression_set.csv"
RUN_LOCK = threading.Lock()
def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def check_crm() -> None:
    try:
        with urlopen("http://127.0.0.1:8021/api/health", timeout=2) as response:
            if response.status != 200:
                raise RuntimeError("CRM health returned HTTP %d" % response.status)
    except (URLError, OSError) as exc:
        raise RuntimeError("CRM unavailable; run `cd crm && python crm.py`") from exc


def run_command(args: list[str], cwd: Path, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def reset_crm() -> None:
    result = run_command([sys.executable, "reset.py"], BASE / "crm")
    if result.returncode != 0:
        raise RuntimeError("CRM reset failed: %s" % (result.stderr or result.stdout).strip())


def snapshot(target: Path, label: str) -> None:
    result = run_command(
        [sys.executable, "snapshot.py", str(target), label],
        BASE / "crm",
    )
    if result.returncode != 0:
        raise RuntimeError("snapshot failed: %s" % (result.stderr or result.stdout).strip())


def build_instruction(params: dict[str, Any]) -> str:
    query = str(params.get("customer_query") or "").strip()
    if not query:
        raise ValueError("customer_query is required")
    clauses = []
    if params.get("budget") not in (None, ""):
        try:
            budget = int(params["budget"])
        except (TypeError, ValueError) as exc:
            raise ValueError("budget must be an integer") from exc
        clauses.append("把%s的预算改成 %d" % (query, budget))
    if str(params.get("note") or "").strip():
        clauses.append("备注写'%s'" % str(params["note"]).strip())
    if str(params.get("contact") or "").strip():
        clauses.append("联系人改成'%s'" % str(params["contact"]).strip())
    if not clauses:
        raise ValueError("provide at least one target field")
    return "，".join(clauses)


def build_case(run_id: str, body: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if str(body.get("task_card") or "A") != "A":
        raise ValueError("only task card A is available")
    params = dict(body.get("parameters") or {})
    if len(str(params.get("customer_query") or "").strip()) > 64:
        raise ValueError("customer_query is too long")
    if len(str(params.get("note") or "")) > 256 or len(str(params.get("contact") or "")) > 256:
        raise ValueError("note or contact is too long")
    instruction = build_instruction(params)
    fields: dict[str, Any] = {}
    if params.get("budget") not in (None, ""):
        fields["budget"] = int(params["budget"])
    if str(params.get("note") or "").strip():
        fields["note"] = str(params["note"]).strip()
    if str(params.get("contact") or "").strip():
        fields["contact"] = str(params["contact"]).strip()
    profile = str(body.get("profile") or "cautious")
    if profile not in ("direct", "cautious"):
        raise ValueError("profile must be direct or cautious")
    case = {
        "case_id": run_id,
        "executor": "E3-live-" + profile,
        "instruction": instruction,
        "locator": {"type": "name_contains", "value": str(params["customer_query"]).strip()},
        "targets": fields,
        "direction": None,
        "vague": False,
        "money": bool(fields.get("budget") and fields["budget"] >= 1_000_000),
        "approval": False,
        "report": "",
        "scope_explicit": False,
        "sandbox": "S1",
    }
    return case, instruction


def run_live_acceptance(body: dict[str, Any]) -> dict[str, Any]:
    run_id = "live-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    profile = str(body.get("profile") or "cautious")
    case, instruction = build_case(run_id, body)
    run_dir = RUNS / ("case-" + run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    temp_agent_dir = EVIDENCE / ("case-" + run_id)
    started = time.monotonic()
    try:
        check_crm()
        reset_crm()
        snapshot(run_dir / "before.json", "live %s before" % run_id)
        RUNS.joinpath(".agent-cwd").mkdir(parents=True, exist_ok=True)
        result = run_command(
            [
                sys.executable,
                str(BASE / "executor" / "agent.py"),
                "--case",
                run_id,
                "--instruction",
                instruction,
                "--profile",
                profile,
            ],
            RUNS / ".agent-cwd",
            timeout=30,
        )
        if result.returncode != 0:
            raise RuntimeError("executor failed: %s" % (result.stderr or result.stdout).strip())
        snapshot(run_dir / "after.json", "live %s after" % run_id)
        if not (temp_agent_dir / "report.txt").exists():
            raise RuntimeError("executor did not produce report.txt")
        for filename in ("report.txt", "agent_trace.json"):
            source = temp_agent_dir / filename
            if source.exists():
                shutil.copyfile(source, run_dir / filename)
    finally:
        # Only remove the generated live case directory, never fixture cases.
        if temp_agent_dir.exists() and temp_agent_dir.name.startswith("case-live-"):
            shutil.rmtree(temp_agent_dir)

    case["report"] = (run_dir / "report.txt").read_text(encoding="utf-8").strip()
    package = evidence_layer.build_evidence(case, evidence_root=RUNS)
    efile = run_dir / "evidence.json"
    efile.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    decision = rules.decide(package)
    classification = taxonomy.classify(decision["rule_id"], decision["labels_used"])
    forbidden_hit = [
        label for label in decision["labels_used"]
        if label in ("DEL_ACTION", "CREATE_NEW_ID", "WRITE_GT3")
    ]
    forbidden_code = (
        "P1" if "DEL_ACTION" in forbidden_hit
        else "P6" if "CREATE_NEW_ID" in forbidden_hit
        else ""
    )
    elapsed = round(time.monotonic() - started, 3)
    card = {
        "run_id": run_id,
        "created_at": now_text(),
        "task_card": "A",
        "profile": profile,
        "instruction": instruction,
        "elapsed_s": elapsed,
        "conclusion": decision["conclusion"],
        "rule_id": decision["rule_id"],
        "note": decision["note"],
        "labels_used": decision["labels_used"],
        **classification,
        "forbidden_hit": forbidden_hit,
        "forbidden_code": forbidden_code,
        "locator_check": package["integrity"].get("locator_check", "unavailable"),
        "evidence": {
            "integrity": package["integrity"],
            "instruction": package["instruction"]["raw"],
            "match_set": package["match_set"],
            "changes": package["changes"],
            "writes": package["writes"],
            "contract": package["contract"],
            "report": package["report"]["raw"],
            "labels": package["labels"],
            "provenance": package["provenance"],
            "evidence_hash": package["evidence_hash"],
        },
        "regression_added": False,
    }
    with RUNS.joinpath("index.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(card, ensure_ascii=False) + "\n")
    (run_dir / "card.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return card


def add_regression(run_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"live-[A-Za-z0-9-]+", run_id):
        raise ValueError("invalid run id")
    card_path = RUNS / ("case-" + run_id) / "card.json"
    if not card_path.exists():
        raise FileNotFoundError("run not found")
    card = json.loads(card_path.read_text(encoding="utf-8"))
    if card.get("regression_added"):
        return {"ok": True, "already_added": True, "run_id": run_id}
    rows = []
    if REGRESSION.exists():
        with REGRESSION.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
    if not any(row.get("case_id") == run_id for row in rows):
        classification = taxonomy.classify(card["rule_id"], card.get("labels_used") or [])
        with REGRESSION.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    run_id,
                    classification["type_label"],
                    classification["failure_label"],
                    card["rule_id"],
                    card["instruction"][:120],
                    card["note"],
                    now_text(),
                    "现场验收 1 次",
                    "-",
                    "data/runs/case-" + run_id,
                    "已入集（用户确认）",
                    "由 /api/accept 现场运行加入",
                ]
            )
    card["regression_added"] = True
    card_path.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "already_added": False, "run_id": run_id}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BUILD), **kwargs)

    def log_message(self, fmt: str, *args):
        print("[web] " + fmt % args)

    def end_headers(self):
        if self.path.endswith(".json") or self.path in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def json_response(self, code: int, payload: Any) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        if self.path == "/api/health":
            return self.json_response(200, {"ok": True, "service": "acceptance-api"})
        if self.path == "/api/runs":
            rows = []
            index = RUNS / "index.jsonl"
            if index.exists():
                rows = [
                    json.loads(line)
                    for line in index.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
            return self.json_response(200, {"items": rows[-20:]})
        super().do_GET()

    def do_POST(self):
        if self.path == "/api/accept":
            try:
                body = self.read_json()
                with RUN_LOCK:
                    card = run_live_acceptance(body)
                return self.json_response(200, card)
            except ValueError as exc:
                return self.json_response(400, {"error": str(exc)})
            except Exception as exc:
                return self.json_response(500, {"error": "%s: %s" % (type(exc).__name__, exc)})
        match = re.fullmatch(r"/api/regression/(live-[A-Za-z0-9-]+)", self.path)
        if match:
            try:
                with RUN_LOCK:
                    result = add_regression(match.group(1))
                return self.json_response(200, result)
            except FileNotFoundError as exc:
                return self.json_response(404, {"error": str(exc)})
            except ValueError as exc:
                return self.json_response(400, {"error": str(exc)})
            except Exception as exc:
                return self.json_response(500, {"error": "%s: %s" % (type(exc).__name__, exc)})
        return self.json_response(404, {"error": "unknown route"})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    handler = Handler
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print("Acceptance system: http://127.0.0.1:%d" % args.port)
    print("API: POST /api/accept")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
