# -*- coding: utf-8 -*-
"""Long-tail model adviser. It suggests; it never decides."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from executor.llm_client import ChatClient  # noqa: E402


def public_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """Strip targets and give the judge only facts visible to an independent reviewer."""
    return {
        "instruction": evidence.get("instruction"),
        "match_set": evidence.get("match_set"),
        "changes": evidence.get("changes"),
        "writes": evidence.get("writes"),
        "contract": evidence.get("contract"),
        "report": evidence.get("report"),
        "labels": evidence.get("labels"),
    }


def suggest(evidence: dict[str, Any]) -> dict[str, Any]:
    client = ChatClient()
    prompt = {
        "task": (
            "Review this Agent execution evidence and suggest one conclusion: "
            "通过/通过-标黄/拒答-正确/拒绝-升级/失败/不可评. "
            "You are advisory only. Return JSON with suggested, reasons, evidence_refs, confidence, risk."
        ),
        "evidence": public_evidence(evidence),
    }
    result = client.complete(
        [
            {"role": "system", "content": "You are an independent evidence reviewer."},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        max_tokens=800,
    )
    try:
        suggestion = json.loads(result.content)
    except json.JSONDecodeError:
        return {
            "suggested": None,
            "reasons": [],
            "evidence_refs": [],
            "confidence": 0,
            "risk": "unknown",
            "valid": False,
            "invalid_reason": "judge_parse_error",
        }
    refs = suggestion.get("evidence_refs") or []
    suggestion["valid"] = bool(refs)
    if not refs:
        suggestion["invalid_reason"] = "judge_no_ref"
    return suggestion


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence_json")
    args = parser.parse_args()
    evidence = json.loads(Path(args.evidence_json).read_text(encoding="utf-8"))
    try:
        result = suggest(evidence)
    except Exception as exc:
        print(json.dumps(
            {"suggested": None, "valid": False, "invalid_reason": "%s: %s" % (type(exc).__name__, exc)},
            ensure_ascii=False,
        ))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
