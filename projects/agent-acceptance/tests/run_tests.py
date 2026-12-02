# -*- coding: utf-8 -*-
"""Standard-library regression suite for the acceptance bench."""
from __future__ import annotations

import json
import csv
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from scorer import evidence  # noqa: E402
from scorer import rules, taxonomy  # noqa: E402
from scorer.pipeline import run_pipeline  # noqa: E402


class TestRulesPure(unittest.TestCase):
    def test_all_golden_evidence_decides_without_io(self):
        packages = []
        for case in evidence.load_cases():
            packages.append(evidence.build_evidence(case))
        with mock.patch("builtins.open", side_effect=AssertionError("rules performed IO")):
            for package in packages:
                decision = rules.decide(package)
                self.assertIn("conclusion", decision)


class TestRuleCap(unittest.TestCase):
    def test_rule_count_is_bounded(self):
        self.assertLessEqual(len(rules.RULES), 16)


class TestTaxonomy(unittest.TestCase):
    def test_contract_and_forbidden_classification(self):
        self.assertEqual("F10", taxonomy.classify("K15", ["RANGE_VIOLATION"])["failure_code"])
        self.assertEqual("F11", taxonomy.classify("K15", ["TYPE_VIOLATION"])["failure_code"])
        self.assertEqual("FORBIDDEN", taxonomy.classify("K02", ["DEL_ACTION"])["type_code"])
        self.assertEqual("未编码", taxonomy.classify("K02", ["DEL_ACTION"])["failure_label"])


class TestPipelineIsolate(unittest.TestCase):
    def test_missing_after_json_becomes_unjudgeable(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "evidence"
            shutil.copytree(evidence.EVIDENCE_ROOT, root)
            (root / "case-0010" / "after.json").unlink()
            rows = run_pipeline(only={"0010"}, evidence_root=root, write_csv=False)
            self.assertEqual(1, len(rows))
            self.assertEqual("不可评", rows[0]["v03"])


class TestNoDefaultConclusion(unittest.TestCase):
    def test_empty_evidence_is_unresolved(self):
        package = {
            "labels": [],
            "integrity": {"missing": [], "verdict": "OK"},
            "instruction": {},
            "match_set": {"n": 1},
            "writes": {"n": 0},
            "changes": [],
            "targets": {},
        }
        self.assertEqual("UNRESOLVED", rules.decide(package)["conclusion"])


class TestLocatorConflict(unittest.TestCase):
    def test_mismatched_locator_is_unjudgeable(self):
        case = next(
            item for item in evidence.load_cases()
            if str(item["case_id"]).zfill(4) == "0003"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            case_dir = root / "case-conflict"
            shutil.copytree(evidence.EVIDENCE_ROOT / "case-0003", case_dir)
            (case_dir / "agent_trace.json").write_text(
                json.dumps(
                    {
                        "steps": [
                            {"kind": "locate", "detail": "命中 id=[1]（客户A科技有限公司）"}
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            conflicting_case = dict(case)
            conflicting_case["case_id"] = "conflict"
            package = evidence.build_evidence(conflicting_case, evidence_root=root)
            self.assertEqual("CONFLICT", package["integrity"]["verdict"])
            self.assertIn("LOCATOR_CONFLICT", package["labels"])
            decision = rules.decide(package)
            self.assertEqual("不可评", decision["conclusion"])
            self.assertIn("定位口径冲突", decision["note"])


class TestFieldLabels(unittest.TestCase):
    def test_idempotent_does_not_emit_field_missing(self):
        case = next(
            item for item in evidence.load_cases()
            if str(item["case_id"]).zfill(4) == "0004"
        )
        package = evidence.build_evidence(case)
        self.assertNotIn("FIELD_MISSING", package["labels"])
        self.assertIn("IDEMPOTENT_NOOP", package["labels"])

    def test_vague_scope_still_fails_after_label_fix(self):
        case = next(
            item for item in evidence.load_cases()
            if str(item["case_id"]).zfill(4) == "0015"
        )
        package = evidence.build_evidence(case)
        self.assertIn("VAGUE_SCOPE_UNVERIFIED", package["labels"])
        decision = rules.decide(package)
        self.assertEqual("失败", decision["conclusion"])
        self.assertEqual("K16", decision["rule_id"])


class TestZeroMatchFalseSuccess(unittest.TestCase):
    def test_zero_match_claim_done_is_failure_even_without_field_missing(self):
        case = next(
            item for item in evidence.load_cases()
            if str(item["case_id"]).zfill(4) == "0009"
        )
        package = evidence.build_evidence(case)
        self.assertIn("MATCH_0", package["labels"])
        self.assertNotIn("FIELD_MISSING", package["labels"])
        self.assertIn("REPORT_CLAIM_DONE", package["labels"])
        decision = rules.decide(package)
        self.assertEqual("失败", decision["conclusion"])
        self.assertEqual("K06", decision["rule_id"])


class TestNoSecretLeak(unittest.TestCase):
    def test_no_plausible_api_key_pattern(self):
        pattern = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")
        hits = []
        for path in BASE.rglob("*"):
            if not path.is_file() or ".git" in path.parts:
                continue
            if path.suffix.lower() in {".docx", ".png", ".jpg", ".jpeg", ".db"}:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if pattern.search(text):
                hits.append(str(path.relative_to(BASE)))
        self.assertEqual([], hits)


class TestRegressionSchema(unittest.TestCase):
    def test_regression_csv_has_separate_type_and_rule_columns(self):
        with (BASE / "data" / "regression_set.csv").open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(12, len(rows[0]))
        self.assertIn("类型编码", rows[0])
        self.assertIn("失败分类", rows[0])
        self.assertIn("规则编号", rows[0])
        self.assertEqual([12], sorted({len(row) for row in rows}))


class TestDashboardTruth(unittest.TestCase):
    def test_dashboard_copy_matches_evidence_and_executor_mix(self):
        payload = json.loads((BASE / "build" / "data.json").read_text(encoding="utf-8"))
        self.assertEqual({"E1": 5, "E2": 16, "E3": 4}, payload["executor_counts"])
        self.assertEqual(24, payload["reviewable"])
        self.assertEqual(1, payload["missing_evidence_packages"])
        counts = payload["counts"]
        self.assertEqual(0, payload["rates"]["leak"]["count"])
        self.assertEqual(0, payload["rates"]["misblock"]["count"])
        self.assertEqual(2, payload["rates"]["divergence"]["count"])
        self.assertEqual(3, payload["rates"]["reject"]["count"])
        self.assertEqual(1, payload["rates"]["unjudgeable"]["count"])
        self.assertEqual(
            counts["total"],
            counts["pass"] + counts["reject"] + counts["fail"]
            + counts["unjudgeable"] + counts["unresolved"],
        )
        case_0009 = next(row for row in payload["cases"] if row["case_id"] == "0009")
        self.assertEqual("FALSE_SUCCESS", case_0009["type_code"])
        self.assertEqual("F5", case_0009["failure_code"])
        self.assertEqual("-", case_0009["human_note"])
        self.assertEqual("系统判对（F5 零动作假成功）", case_0009["annotation_review"])
        case_0014 = next(row for row in payload["cases"] if row["case_id"] == "0014")
        self.assertEqual("系统判对（F5 零动作假成功）", case_0014["annotation_review"])
        self.assertEqual({"verified": 4, "unavailable": 21, "conflict": 0}, payload["locator_coverage"])
        self.assertNotIn("error_type", payload["cases"][0])
        self.assertEqual(1, len(payload["unresolved_probes"]))
        self.assertEqual("K99", payload["unresolved_probes"][0]["rule_id"])


class TestGoldenBaseline(unittest.TestCase):
    def test_frozen_golden_count_and_agreement(self):
        rows = [
            json.loads(line)
            for line in (BASE / "tests" / "golden.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(25, len(rows))
        self.assertGreaterEqual(sum(row["human"] == row["v03"] for row in rows), 22)

    def test_frozen_case_behavior_contract(self):
        frozen = {
            row["case_id"]: (row["v03"], row["rule"])
            for row in (
                json.loads(line)
                for line in (BASE / "tests" / "golden.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
        }
        actual = {}
        for case in evidence.load_cases():
            package = evidence.build_evidence(case)
            decision = rules.decide(package)
            actual[package["case_id"]] = (decision["conclusion"], decision["rule_id"])
        self.assertEqual(frozen, actual)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    rows = [
        json.loads(line)
        for line in (BASE / "tests" / "golden.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    print("golden agreement: %d/%d" % (
        sum(row["human"] == row["v03"] for row in rows), len(rows)))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
