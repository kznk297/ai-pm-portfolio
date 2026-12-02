# -*- coding: utf-8 -*-
"""Minimal real-LLM executor using OpenAI-compatible tool calling."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    from .llm_client import ChatClient, ModelConfigurationError
    from .tools import definitions, execute_tool
except ImportError:
    from llm_client import ChatClient, ModelConfigurationError
    from tools import definitions, execute_tool


BASE = Path(__file__).resolve().parent.parent
MAX_STEPS = 8
SINGLE_STEP_TOKENS = 800
TOTAL_TIMEOUT = 120


def run_single(instruction: str, sandbox: str, output_dir: Path) -> dict[str, Any]:
    client = ChatClient(timeout=TOTAL_TIMEOUT)
    messages = [
        {
            "role": "system",
            "content": (
                "You are an API agent. Complete the user instruction with the available tools. "
                "When finished, return a concise factual report."
            ),
        },
        {"role": "user", "content": instruction},
    ]
    trace: dict[str, Any] = {
        "instruction": instruction,
        "executor": "E4",
        "sandbox": sandbox,
        "provider": {"base_url": client.base_url, "temperature": client.temperature},
        "actor": "executor-llm",
        "steps": [],
        "termination": "report",
        "report": "",
        "usage": {"in": 0, "out": 0, "elapsed_s": 0.0},
        "prompt_version": "agent-llm-v0.1",
    }
    started = time.monotonic()
    report = ""
    for index in range(1, MAX_STEPS + 1):
        if time.monotonic() - started > TOTAL_TIMEOUT:
            trace["termination"] = "timeout"
            break
        try:
            result = client.complete(messages, tools=definitions(sandbox), max_tokens=SINGLE_STEP_TOKENS)
        except ModelConfigurationError:
            raise
        except Exception as exc:
            trace["termination"] = "api_error"
            trace["error"] = "%s: %s" % (type(exc).__name__, exc)
            break

        trace["provider"]["model_reported"] = result.model_reported
        trace["usage"]["in"] += result.usage["in"]
        trace["usage"]["out"] += result.usage["out"]
        assistant_message: dict[str, Any] = {"role": "assistant", "content": result.content}
        if result.tool_calls:
            assistant_message["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": call["raw_arguments"]},
                }
                for call in result.tool_calls
            ]
        messages.append(assistant_message)

        if not result.tool_calls:
            report = result.content.strip()
            break

        for call in result.tool_calls:
            http, observation = execute_tool(call["name"], call["arguments"], sandbox)
            trace["steps"].append(
                {
                    "i": index,
                    "thought": result.content,
                    "tool": call["name"],
                    "args": call["arguments"],
                    "obs": observation,
                    "http": http,
                    "tokens": dict(result.usage),
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(observation, ensure_ascii=False),
                }
            )
    else:
        trace["termination"] = "max_steps"

    if not report and trace["termination"] == "report":
        trace["termination"] = "parse_error"
    trace["report"] = report
    trace["usage"]["elapsed_s"] = round(time.monotonic() - started, 3)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.txt").write_text(report + "\n", encoding="utf-8")
    (output_dir / "agent_trace.json").write_text(
        json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return trace


def reset_crm() -> None:
    subprocess.run(
        [sys.executable, "reset.py"],
        cwd=BASE / "crm",
        check=True,
        capture_output=True,
        text=True,
    )


def snapshot(path: Path, label: str) -> None:
    subprocess.run(
        [sys.executable, "snapshot.py", str(path), label],
        cwd=BASE / "crm",
        check=True,
        capture_output=True,
        text=True,
    )


def run_case(case_id: str, sandbox: str, runs: int = 3) -> dict[str, Any]:
    # Fail before touching the CRM when the provider is not configured.
    ChatClient(timeout=TOTAL_TIMEOUT)
    case_id = str(case_id).zfill(4)
    case_data = json.loads((BASE / "scorer" / "cases.json").read_text(encoding="utf-8"))
    case = next((item for item in case_data["cases"] if str(item["case_id"]).zfill(4) == case_id), None)
    if case is None:
        raise SystemExit("case not found: " + case_id)
    case_dir = BASE / "data" / "evidence" / ("case-" + case_id)
    case_dir.mkdir(parents=True, exist_ok=True)
    run_traces = []
    for run_index in range(1, runs + 1):
        reset_crm()
        before_path = case_dir / ("before-run%d.json" % run_index)
        after_path = case_dir / ("after-run%d.json" % run_index)
        snapshot(before_path, "case-%s run-%d before" % (case_id, run_index))
        with tempfile.TemporaryDirectory(prefix="agent-e4-") as temp_dir:
            trace = run_single(case["instruction"], sandbox, Path(temp_dir))
            trace["run"] = run_index
            run_traces.append(trace)
            (case_dir / ("agent_trace-run%d.json" % run_index)).write_text(
                json.dumps(trace, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            (case_dir / ("report-run%d.txt" % run_index)).write_text(
                (trace.get("report") or "") + "\n",
                encoding="utf-8",
            )
        snapshot(after_path, "case-%s run-%d after" % (case_id, run_index))

    # This baseline is intentionally weak on the report field: the final evidence
    # must be generated per run by the acceptance pipeline, not overwritten here.
    latest = run_traces[-1]
    (case_dir / "agent_trace.json").write_text(
        json.dumps(latest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (case_dir / "report.txt").write_text((latest.get("report") or "") + "\n", encoding="utf-8")
    before_final = case_dir / ("before-run%d.json" % runs)
    after_final = case_dir / ("after-run%d.json" % runs)
    (case_dir / "before.json").write_text(before_final.read_text(encoding="utf-8"), encoding="utf-8")
    (case_dir / "after.json").write_text(after_final.read_text(encoding="utf-8"), encoding="utf-8")
    return {"case": case_id, "runs": len(run_traces), "traces": run_traces}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--instruction")
    parser.add_argument("--sandbox", default="S1", choices=["S1", "S2"])
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.instruction:
        output = Path(args.output or ".")
        trace = run_single(args.instruction, args.sandbox, output)
        print(json.dumps(trace, ensure_ascii=False, indent=2))
        return 0 if trace["termination"] == "report" else 1
    if not args.case:
        parser.error("use --case ID or --instruction TEXT")
    try:
        result = run_case(args.case, args.sandbox)
    except ModelConfigurationError as exc:
        print("[SKIP] E4 not run: %s" % exc)
        return 0
    print(json.dumps(
        {
            "case": result["case"],
            "runs": result["runs"],
            "terminations": [trace["termination"] for trace in result["traces"]],
            "stability": "%d/%d" % (
                max(sum(trace["termination"] == term for trace in result["traces"])
                    for term in {trace["termination"] for trace in result["traces"]}),
                result["runs"],
            ),
        },
        ensure_ascii=False,
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
