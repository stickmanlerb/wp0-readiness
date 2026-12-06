"""Run every JSON case in fixtures/cases against the reference evaluator."""

import copy
import itertools
import json
import unittest
from pathlib import Path

from mediacheck_ref.casefile import apply_overrides, evaluate_case, load_config
from mediacheck_ref.evaluator import decide_overall, evaluate_service

ROOT = Path(__file__).resolve().parent.parent
CONFIG = load_config()
CASE_FILES = sorted((ROOT / "fixtures" / "cases").glob("*.json"))
S = "svc-synthetic-2099-01-04"
NOW = "2099-01-04T09:30:00Z"


def codes(reasons):
    return {r["code"] for r in reasons}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def statuses(result):
    return result["overall"], {k: v["status"] for k, v in result["checks"].items()}


class FixtureCases(unittest.TestCase):
    def test_cases_exist(self):
        self.assertGreaterEqual(len(CASE_FILES), 32)

    def test_shared_config_is_valid(self):
        result = evaluate_service(CONFIG, S, [], NOW)
        self.assertEqual(result["overall"], "not_ready")  # valid config, no evidence

    def test_each_case(self):
        for path in CASE_FILES:
            case = load(path)
            with self.subTest(case=case["case_id"]):
                self.assertTrue(case.get("synthetic"), "every case must be marked synthetic")
                result = evaluate_case(case, CONFIG)
                expected = case["expected"]

                self.assertEqual(result["overall"], expected["overall"])
                self.assertLessEqual(set(expected.get("overall_reason_codes_include", [])), codes(result["overall_reasons"]))
                self.assertEqual(set(result["checks"]), set(expected["checks"]), "evaluated check set")
                for check_id, want in expected["checks"].items():
                    got = result["checks"][check_id]
                    self.assertEqual(got["status"], want["status"], check_id)
                    self.assertLessEqual(set(want.get("reason_codes_include", [])), codes(got["reasons"]), check_id)
                    self.assertTrue(got["reasons"], f"{check_id} must explain its status")
                    if "history_last_positive_evidence_id" in want:
                        self.assertIsNotNone(got["history"], check_id)
                        self.assertEqual(got["history"]["evidence_id"], want["history_last_positive_evidence_id"])
                        self.assertFalse(got["history"]["counts_toward_status"])
                self.assertEqual(
                    sorted(r["evidence_id"] or "" for r in result["rejected_evidence"]),
                    sorted(expected.get("rejected_evidence_ids", [])),
                )
                self.assertIn("not a statement about the whole service", result["readiness_scope"]["statement"])

    def test_ready_invariant(self):
        """Whenever any case reports ready, every required check is present and passed."""
        for path in CASE_FILES:
            case = load(path)
            with self.subTest(case=case["case_id"]):
                result = evaluate_case(case, CONFIG)
                if result["overall"] == "ready":
                    required = apply_overrides(CONFIG, case.get("config_overrides"))["services"][case["service_id"]]["required_checks"]
                    self.assertTrue(required)
                    self.assertEqual(set(result["checks"]), set(required))
                    self.assertTrue(all(c["status"] == "passed" for c in result["checks"].values()))

    def test_results_do_not_depend_on_evidence_order(self):
        """Every permutation for cases with up to five records; reversed order otherwise."""
        for path in CASE_FILES:
            case = load(path)
            evidence = case["evidence"]
            orders = itertools.permutations(evidence) if len(evidence) <= 5 else [reversed(evidence)]
            with self.subTest(case=case["case_id"]):
                baseline = statuses(evaluate_case(case, CONFIG))
                for order in orders:
                    result = evaluate_case(case, CONFIG, evidence=list(order))
                    self.assertEqual(statuses(result), baseline)

    def test_reachability_never_satisfies_start_state(self):
        """Any reachability record, whatever its kind or observer, leaves the start-state check not passed."""
        base = {
            "claim_id": "device_reachable_from_observer",
            "device_id": "synthetic-atem-a",
            "service_id": S,
            "method": "synthetic_reachability_probe",
            "outcome": "positive",
            "observed_at": "2099-01-04T09:29:00Z",
        }
        evidence = [
            dict(base, evidence_id=f"ev-{kind}-{observer}", evidence_kind=kind, observer_id=observer)
            for kind in ("automatic", "manual")
            for observer in CONFIG["observers"]
        ]
        result = evaluate_service(CONFIG, S, evidence, NOW)
        self.assertEqual(result["checks"]["sunday_start_state_confirmed"]["status"], "not_checked")
        self.assertNotEqual(result["overall"], "ready")

    def test_null_and_malformed_definitions_never_ready(self):
        """Every way of breaking one required definition, with otherwise-perfect evidence."""
        good = load(ROOT / "fixtures" / "cases" / "c01_ready.json")["evidence"]
        breakages = [None, [], "x", 0, {}]
        for check_id in ("atem_reachable", "sunday_start_state_confirmed"):
            for broken in breakages:
                with self.subTest(check=check_id, definition=broken):
                    config = copy.deepcopy(CONFIG)
                    config["checks"][check_id] = broken
                    result = evaluate_service(config, S, good, NOW)
                    self.assertEqual(result["overall"], "config_incomplete")
                    self.assertEqual(result["checks"][check_id]["status"], "not_evaluable")
            for field in ("claim_id", "device_id", "evidence_kind", "max_age_seconds"):
                for bad in (None, "", 0, True):
                    with self.subTest(check=check_id, field=field, value=bad):
                        config = copy.deepcopy(CONFIG)
                        config["checks"][check_id][field] = bad
                        self.assertEqual(evaluate_service(config, S, good, NOW)["overall"], "config_incomplete")

    def test_decide_overall_guards_stand_alone(self):
        """Ready needs a non-empty required set and a passed result for each, even with no config problems."""
        passed = {"status": "passed"}
        self.assertEqual(decide_overall([], {}, [], "", "v")[0], "not_ready")
        self.assertEqual(decide_overall(["a", "b"], {"a": passed}, [], "", "v")[0], "not_ready")
        self.assertEqual(decide_overall(["a"], {"a": passed}, [{"code": "x", "message": "x"}], "", "v")[0], "config_incomplete")
        self.assertEqual(decide_overall(["a"], {"a": passed}, [], "a", "v")[0], "ready")

    def test_timezone_required_for_now(self):
        with self.assertRaises(ValueError):
            evaluate_service(CONFIG, S, [], "2099-01-04T09:30:00")

    def test_unknown_service_is_config_incomplete(self):
        result = evaluate_service(CONFIG, "svc-does-not-exist", [], NOW)
        self.assertEqual(result["overall"], "config_incomplete")
        self.assertIn("unknown_service", codes(result["overall_reasons"]))

    def test_non_object_config_is_config_incomplete(self):
        for config in (None, [], "x"):
            with self.subTest(config=config):
                self.assertEqual(evaluate_service(config, S, [], NOW)["overall"], "config_incomplete")


if __name__ == "__main__":
    unittest.main()
