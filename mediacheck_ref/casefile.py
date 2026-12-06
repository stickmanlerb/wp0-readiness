"""Load fixture cases and apply their optional, language-neutral config overrides.

A case may carry "config_overrides": a list of
  {"path": ["checks", "atem_reachable", "observer_id"], "value": null}
  {"path": ["service_templates", "sunday", "mandatory_checks"], "delete": true}
applied in order to a copy of fixtures/config.json.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from .evaluator import evaluate_service

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "fixtures" / "config.json"


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def apply_overrides(config: dict, overrides) -> dict:
    result = copy.deepcopy(config)
    for op in overrides or []:
        *parents, last = op["path"]
        target = result
        for key in parents:
            target = target[key]
        if op.get("delete"):
            del target[last]
        else:
            target[last] = copy.deepcopy(op["value"])
    return result


def evaluate_case(case: dict, base_config: dict | None = None, evidence=None) -> dict:
    config = apply_overrides(base_config if base_config is not None else load_config(), case.get("config_overrides"))
    return evaluate_service(config, case["service_id"], case["evidence"] if evidence is None else evidence, case["now"])
