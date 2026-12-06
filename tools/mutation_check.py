"""Planted-bug check: every mutation below must make the test suite fail.

Usage (from the repository root):  python3 tools/mutation_check.py

Each mutation is applied to a throwaway copy in a temporary directory; the
working tree is never modified. The unmutated copy must pass first. A mutation
whose target text is not found is reported as STALE (the tool needs updating),
which also fails the run.

This tool starts local Python subprocesses to run the suite. It makes no
network or device access. It is excluded from the "no subprocess" safeguard on
purpose; the safeguard test still forbids network modules here.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = "mediacheck_ref/evaluator.py"
PRESET = "mediacheck_ref/preset.py"

# (label, file, [(old, new), ...]) — every replacement must match exactly once.
MUTATIONS = [
    ("freshness boundary <= becomes <", EVAL, [("if m[2] <= max_age]", "if m[2] < max_age]")]),
    ("device mismatch ignored", EVAL, [('if record["device_id"] != check["device_id"]:', "if False:")]),
    ("service mismatch ignored", EVAL, [('if record["service_id"] != service_id:', "if False:")]),
    ("evidence-kind mismatch ignored", EVAL, [('if record["evidence_kind"] != check["evidence_kind"]:', "if False:")]),
    ("newest wins instead of conflict", EVAL, [("if positives and negatives:", "if False:")]),
    ("config problems ignored for overall", EVAL, [("if config_problems:", "if False:")]),
    ("unavailable treated as a pass", EVAL, [('if latest["outcome"] == "unavailable":', "if False:")]),
    ("future timestamps accepted", EVAL, [("if observed > now:", "if False:")]),
    (
        "truncated XML swallowed",
        PRESET,
        [('return _error("invalid_xml"', 'return {"ok": True, "error": None, "fields": {}, "source": source}; _error("invalid_xml"')],
    ),
    # Revision 2: one mutation per review finding, restoring the original defect.
    (
        "B1: unusable definitions skipped silently (original defect)",
        EVAL,
        [
            ("            problems.extend(definition_problems)\n", "            pass\n"),
            ("            checks[check_id] = _not_evaluable(check_id, raw_checks.get(check_id))", "            pass"),
        ],
    ),
    ("B1: empty required set allowed to be ready", EVAL, [("every_required_passed = bool(required) and all(", "every_required_passed = all(")]),
    ("B1: missing result for a required check ignored", EVAL, [("check_id in checks and checks[check_id][\"status\"] == PASSED", "checks.get(check_id, {\"status\": PASSED})[\"status\"] == PASSED")]),
    ("B2: rule-version baseline not enforced", EVAL, [("                if where:", "                if False:")]),
    ("B2: altered baseline check still evaluated", EVAL, [("elif check_id not in altered:", "else:")]),
    ("B3: observer kind not enforced on evidence", EVAL, [('if _observer_kind(config, record["observer_id"]) != wanted_kind:', "if False:")]),
    ("B3: automatic rule may omit its observer", EVAL, [('    if kind == "automatic":', "    if False:")]),
    (
        "B4: validate before grouping (original defect)",
        EVAL,
        [
            (
                "        groups.setdefault(record_id, []).append(record)",
                "        if not validate_evidence(record, config, now):\n            groups.setdefault(record_id, []).append(record)",
            )
        ],
    ),
    ("follow-up: history counted toward status", EVAL, [('"counts_toward_status": False', '"counts_toward_status": True')]),
]


def run_suite(workdir: Path) -> bool:
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return proc.returncode == 0


def fresh_copy(tmp: Path) -> Path:
    target = tmp / "work"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT, target, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".DS_Store"))
    return target


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        if not run_suite(fresh_copy(tmp)):
            print("BASELINE FAILED: the unmutated suite does not pass.")
            return 1
        print("baseline: unmutated suite passes")
        survivors = 0
        for label, rel, replacements in MUTATIONS:
            work = fresh_copy(tmp)
            path = work / rel
            text = path.read_text(encoding="utf-8")
            stale = [old for old, _ in replacements if text.count(old) != 1]
            if stale:
                print(f"STALE     {label}: target text not found exactly once")
                survivors += 1
                continue
            for old, new in replacements:
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8")
            if run_suite(work):
                print(f"SURVIVED  {label}")
                survivors += 1
            else:
                print(f"caught    {label}")
        print(f"{len(MUTATIONS) - survivors}/{len(MUTATIONS)} mutations caught")
        return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
