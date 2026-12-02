# -*- coding: utf-8 -*-
"""Recompute run cards with current rules and rebuild the run index."""
from __future__ import annotations

import json
import sys
from pathlib import Path


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from scorer import rules, taxonomy  # noqa: E402


def main() -> int:
    runs_root = BASE / "data" / "runs"
    cards = []
    for evidence_path in sorted(runs_root.glob("case-*/evidence.json")):
        run_dir = evidence_path.parent
        card_path = run_dir / "card.json"
        if not card_path.exists():
            continue
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        decision = rules.decide(evidence)
        card = json.loads(card_path.read_text(encoding="utf-8"))
        card["conclusion"] = decision["conclusion"]
        card["rule_id"] = decision["rule_id"]
        card["note"] = decision["note"]
        card["labels_used"] = decision["labels_used"]
        classification = taxonomy.classify(decision["rule_id"], decision["labels_used"])
        card.update(classification)
        card.pop("error_type", None)
        if "evidence" in card:
            card["evidence"]["labels"] = evidence.get("labels", [])
        card_path.write_text(
            json.dumps(card, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        cards.append(card)
    cards.sort(key=lambda item: item.get("created_at", ""))
    index = runs_root / "index.jsonl"
    index.write_text(
        "".join(json.dumps(card, ensure_ascii=False) + "\n" for card in cards),
        encoding="utf-8",
    )
    print("migrated cards:", len(cards))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
