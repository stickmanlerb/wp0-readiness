"""Run every JSON case in fixtures/cases against the reference evaluator."""

import json
import unittest
from pathlib import Path

from mediacheck_ref.evaluator import evaluate_service

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "fixtures" / "config.json").read_text(encoding="utf-8"))
CASE_FILES = sorted((ROOT / "fixtures" / "cases").glob("*.json"))


def codes(reasons):
    return {r["code"] for r in reasons}


class FixtureCases(unittest.TestCase):
    def test_cases_exist(self):
        self.assertGreaterEqual(len(CASE_FILES), 18)

    def test_each_case(self):
        for path in CASE_FILES:
            case = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(case=case["case_id"]):
                self.assertTrue(case.get("synthetic"), "every case must be marked synthetic")
                result = evaluate_service(CONFIG, case["service_id"], case["evidence"], case["now"])
                expected = case["expected"]

                self.assertEqual(result["overall"], expected["overall"])
                self.assertLessEqual(set(expected.get("overall_reason_codes_include", [])), codes(result["overall_reasons"]))
                self.assertEqual(set(result["checks"]), set(expected["checks"]), "evaluated check set")
                for check_id, want in expected["checks"].items():
                    got = result["checks"][check_id]
                    self.assertEqual(got["status"], want["status"], check_id)
                    self.assertLessEqual(set(want.get("reason_codes_include", [])), codes(got["reasons"]), check_id)
                    self.assertTrue(got["reasons"], f"{check_id} must explain its status")
                self.assertEqual(
                    sorted(r["evidence_id"] or "" for r in result["rejected_evidence"]),
                    sorted(expected.get("rejected_evidence_ids", [])),
                )
                # Overall readiness is only ever reported with every required check passed.
                if result["overall"] == "ready":
                    self.assertTrue(all(c["status"] == "passed" for c in result["checks"].values()))
                    self.assertTrue(result["checks"])

    def test_results_do_not_depend_on_evidence_order(self):
        for path in CASE_FILES:
            case = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(case=case["case_id"]):
                forward = evaluate_service(CONFIG, case["service_id"], case["evidence"], case["now"])
                backward = evaluate_service(CONFIG, case["service_id"], list(reversed(case["evidence"])), case["now"])
                self.assertEqual(forward["overall"], backward["overall"])
                self.assertEqual(
                    {k: v["status"] for k, v in forward["checks"].items()},
                    {k: v["status"] for k, v in backward["checks"].items()},
                )

    def test_reachability_never_satisfies_start_state(self):
        """Any reachability record, whatever its fields, leaves the start-state check not passed."""
        base = {
            "claim_id": "device_reachable_from_observer",
            "device_id": "synthetic-atem-a",
            "observer_id": "synthetic-observer-1",
            "service_id": "svc-synthetic-2099-01-04",
            "method": "synthetic_reachability_probe",
            "outcome": "positive",
            "observed_at": "2099-01-04T09:29:00Z",
        }
        evidence = [dict(base, evidence_id=f"ev-{kind}", evidence_kind=kind) for kind in ("automatic", "manual")]
        result = evaluate_service(CONFIG, "svc-synthetic-2099-01-04", evidence, "2099-01-04T09:30:00Z")
        self.assertEqual(result["checks"]["sunday_start_state_confirmed"]["status"], "not_checked")
        self.assertNotEqual(result["overall"], "ready")

    def test_timezone_required_for_now(self):
        with self.assertRaises(ValueError):
            evaluate_service(CONFIG, "svc-synthetic-2099-01-04", [], "2099-01-04T09:30:00")

    def test_unknown_service_is_config_incomplete(self):
        result = evaluate_service(CONFIG, "svc-does-not-exist", [], "2099-01-04T09:30:00Z")
        self.assertEqual(result["overall"], "config_incomplete")
        self.assertIn("unknown_service", codes(result["overall_reasons"]))


if __name__ == "__main__":
    unittest.main()
