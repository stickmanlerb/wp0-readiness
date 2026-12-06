"""Pure readiness evaluation for WP-0 (revision 2).

Inputs are plain dicts (as loaded from the JSON fixtures) and an explicit "now".
No clock, file, network or device access happens here: the caller supplies all
data, so every result is reproducible from its inputs.

The configuration is treated as untrusted input, exactly like evidence. A
required check whose definition is missing, null, malformed or weaker than the
rule-version baseline makes the service `config_incomplete`, never `ready`.

Per-check statuses:
  passed         current, matching, positive evidence and nothing contradicting it
  failed         current, matching, negative evidence only
  conflict       current positive AND negative evidence for the same claim/target/service
  unavailable    the most recent current attempt could not be performed by the observer
                 (not a device failure, not a success)
  stale          matching evidence exists but all of it is older than the check allows
  not_checked    no matching evidence at all (mismatched evidence is listed in reasons)
  not_evaluable  the check's definition is unusable, so no evidence can satisfy it

Overall statuses:
  ready              configuration valid, required-check set non-empty, and a passed
                     result exists for every required check
  not_ready          configuration valid but at least one required check did not pass
  config_incomplete  any configuration problem; never treated as ready
"""

from __future__ import annotations

from datetime import datetime

PASSED = "passed"
FAILED = "failed"
CONFLICT = "conflict"
UNAVAILABLE = "unavailable"
STALE = "stale"
NOT_CHECKED = "not_checked"
NOT_EVALUABLE = "not_evaluable"

READY = "ready"
NOT_READY = "not_ready"
CONFIG_INCOMPLETE = "config_incomplete"

OUTCOMES = ("positive", "negative", "unavailable")
EVIDENCE_KINDS = ("automatic", "manual")
OBSERVER_KINDS = ("workstation", "person")
# Which observer kind may supply which evidence kind. "person" is a rule about
# the synthetic test data only: it does not prove a real operator is authorized.
OBSERVER_KIND_FOR_EVIDENCE = {"automatic": "workstation", "manual": "person"}

REQUIRED_EVIDENCE_FIELDS = (
    "evidence_id",
    "claim_id",
    "device_id",
    "observer_id",
    "service_id",
    "evidence_kind",
    "method",
    "outcome",
    "observed_at",
)

# Fixed per rule version. Changing the mandatory checks or what they accept is a
# scope change and needs a new rule version, not a config edit.
BASELINES = {
    "wp0-rules-2": {
        "sunday": {
            "atem_reachable": {"claim_id": "device_reachable_from_observer", "evidence_kind": "automatic"},
            "sunday_start_state_confirmed": {"claim_id": "sunday_start_state_confirmed", "evidence_kind": "manual"},
        }
    }
}

PERSON_RULE_NOTE = "This is a synthetic test-data rule; it does not prove that a real operator is authorized."


def parse_time(value: str) -> datetime:
    """Parse an ISO-8601 timestamp. A timezone is mandatory."""
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone offset")
    return parsed


def _reason(code: str, message: str, **details) -> dict:
    out = {"code": code, "message": message}
    if details:
        out["details"] = details
    return out


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value)


def _observers(config: dict) -> dict:
    observers = config.get("observers")
    return observers if isinstance(observers, dict) else {}


def _observer_kind(config: dict, observer_id) -> str | None:
    entry = _observers(config).get(observer_id)
    return entry.get("kind") if isinstance(entry, dict) else None


# ---------------------------------------------------------------- configuration


def validate_check_definition(check_id: str, definition, config: dict) -> list[dict]:
    """Return problems with one check definition; empty means usable."""

    def bad(message: str) -> dict:
        return _reason("invalid_check_definition", f"Check '{check_id}': {message}", check_id=check_id)

    if not isinstance(definition, dict):
        return [bad("definition is missing, null or not an object.")]
    problems = []
    if not _is_text(definition.get("claim_id")):
        problems.append(bad("claim_id is missing or empty."))
    devices = config.get("devices") if isinstance(config.get("devices"), dict) else {}
    if definition.get("device_id") not in devices:
        problems.append(bad("device_id is missing or not a configured device."))
    kind = definition.get("evidence_kind")
    if kind not in EVIDENCE_KINDS:
        problems.append(bad("evidence_kind must be 'automatic' or 'manual'."))
    max_age = definition.get("max_age_seconds")
    if isinstance(max_age, bool) or not isinstance(max_age, int) or max_age <= 0:
        problems.append(bad("max_age_seconds must be a positive integer."))
    observer_id = definition.get("observer_id")
    if kind == "automatic":
        if not _is_text(observer_id):
            problems.append(bad("an automatic check must name the observer it is defined from."))
        elif _observer_kind(config, observer_id) != "workstation":
            problems.append(bad(f"observer '{observer_id}' is not a configured workstation."))
    elif kind == "manual" and observer_id is not None:
        if _observer_kind(config, observer_id) != "person":
            problems.append(bad(f"observer '{observer_id}' is not a configured person."))
    return problems


def _string_list(value) -> list[str] | None:
    if not isinstance(value, list) or not all(_is_text(v) for v in value):
        return None
    return value


def _configuration(config, service_id: str) -> tuple[list[str], dict, list[dict], dict]:
    """Validate everything the evaluation depends on.

    Returns (required check ids, usable definitions, problems, readiness scope).
    """
    problems: list[dict] = []
    scope = {"rule_version": None, "template": None, "checks": []}
    if not isinstance(config, dict):
        return [], {}, [_reason("invalid_config", "Configuration is not an object.")], scope

    rule_version = config.get("rule_version")
    scope["rule_version"] = rule_version
    baselines = BASELINES.get(rule_version)
    if baselines is None:
        problems.append(_reason("unknown_rule_version", f"Rule version '{rule_version}' has no known baseline."))

    if not isinstance(config.get("observers"), dict):
        problems.append(_reason("invalid_observer_config", "Observers are missing or not an object."))
    for observer_id, entry in _observers(config).items():
        if not isinstance(entry, dict) or entry.get("kind") not in OBSERVER_KINDS:
            problems.append(_reason("invalid_observer_config", f"Observer '{observer_id}' needs kind 'workstation' or 'person'."))

    services = config.get("services") if isinstance(config.get("services"), dict) else {}
    service = services.get(service_id)
    if not isinstance(service, dict):
        problems.append(_reason("unknown_service", f"Service '{service_id}' is not configured."))
        return [], {}, problems, scope

    required = _string_list(service.get("required_checks"))
    if required is None:
        problems.append(_reason("invalid_required_checks", "required_checks must be a list of check ids."))
        raw = service.get("required_checks")
        required = [v for v in raw if _is_text(v)] if isinstance(raw, list) else []
    if len(set(required)) != len(required):
        problems.append(_reason("invalid_required_checks", "required_checks contains duplicates."))
        required = list(dict.fromkeys(required))
    if not required:
        problems.append(_reason("no_required_checks", "The service has no required checks; zero failures is not readiness."))
    scope["checks"] = sorted(required)

    template_name = service.get("template")
    scope["template"] = template_name
    templates = config.get("service_templates") if isinstance(config.get("service_templates"), dict) else {}
    template = templates.get(template_name) if isinstance(template_name, str) else None
    mandatory: list[str] = []
    if not isinstance(template, dict):
        problems.append(_reason("unknown_template", f"Service template '{template_name}' is not configured."))
    else:
        listed = _string_list(template.get("mandatory_checks"))
        if listed is None:
            problems.append(
                _reason(
                    "invalid_template_mandatory_checks",
                    f"Template '{template_name}' must declare mandatory_checks as a list of check ids.",
                )
            )
        elif not listed:
            problems.append(_reason("empty_template_mandatory_checks", f"Template '{template_name}' declares no mandatory checks."))
        else:
            mandatory = listed
        for check_id in mandatory:
            if check_id not in required:
                problems.append(
                    _reason(
                        "missing_mandatory_check",
                        f"Mandatory check '{check_id}' from template '{template_name}' is not required for this service.",
                        check_id=check_id,
                    )
                )

    checks = config.get("checks") if isinstance(config.get("checks"), dict) else {}
    altered: set[str] = set()
    if baselines is not None:
        baseline = baselines.get(template_name)
        if baseline is None:
            problems.append(
                _reason("no_baseline_for_template", f"Rule version '{rule_version}' defines no baseline for template '{template_name}'.")
            )
        else:
            for check_id, pinned in baseline.items():
                where = [name for name, ids in (("template", mandatory), ("service", required)) if check_id not in ids]
                if where:
                    problems.append(
                        _reason(
                            "baseline_check_missing",
                            f"Baseline check '{check_id}' of rule version '{rule_version}' is missing from the {' and '.join(where)}.",
                            check_id=check_id,
                            missing_from=where,
                        )
                    )
                definition = checks.get(check_id)
                if isinstance(definition, dict):
                    for field, value in pinned.items():
                        if definition.get(field) != value:
                            altered.add(check_id)
                            problems.append(
                                _reason(
                                    "baseline_check_altered",
                                    f"Check '{check_id}' must have {field} '{value}' under rule version '{rule_version}'.",
                                    check_id=check_id,
                                    field=field,
                                )
                            )
            targets = {checks[c].get("device_id") for c in baseline if isinstance(checks.get(c), dict)}
            if len(targets) > 1:
                problems.append(_reason("baseline_device_mismatch", "Baseline checks do not all target the same device."))

    usable: dict = {}
    for check_id in required:
        if check_id not in checks:
            problems.append(_reason("unknown_check", f"Required check '{check_id}' is not defined.", check_id=check_id))
            continue
        definition_problems = validate_check_definition(check_id, checks[check_id], config)
        if definition_problems:
            problems.extend(definition_problems)
        elif check_id not in altered:
            usable[check_id] = checks[check_id]
    return required, usable, problems, scope


# --------------------------------------------------------------------- evidence


def validate_evidence(record, config: dict, now: datetime) -> list[dict]:
    """Return a list of problems; an empty list means the record is usable."""
    if not isinstance(record, dict):
        return [_reason("malformed_evidence", "Evidence record is not an object.")]
    problems = []
    for name in REQUIRED_EVIDENCE_FIELDS:
        if not _is_text(record.get(name)):
            problems.append(_reason("missing_field", f"Required field '{name}' is missing or empty.", field=name))
    if problems:
        return problems
    if record["evidence_kind"] not in EVIDENCE_KINDS:
        problems.append(_reason("invalid_evidence_kind", f"Unknown evidence_kind '{record['evidence_kind']}'."))
    if record["outcome"] not in OUTCOMES:
        problems.append(_reason("invalid_outcome", f"Unknown outcome '{record['outcome']}'."))
    if record["observer_id"] not in _observers(config):
        problems.append(_reason("unknown_observer", f"Observer '{record['observer_id']}' is not configured."))
    try:
        observed = parse_time(record["observed_at"])
    except ValueError as exc:
        problems.append(_reason("invalid_timestamp", f"observed_at is not usable: {exc}."))
    else:
        if observed > now:
            problems.append(
                _reason(
                    "future_timestamp",
                    "observed_at is later than the evaluation time; the evidence is not used.",
                    observed_at=record["observed_at"],
                )
            )
    return problems


def _screen_evidence(evidence, config: dict, now: datetime) -> tuple[list[dict], list[dict]]:
    """Group by evidence_id first, then validate.

    Copies of one id with different content are all rejected, even when a copy is
    malformed, so a broken record can never hide a conflicting duplicate.
    Identical repeats collapse to one record.
    """
    usable: list[dict] = []
    rejected: list[dict] = []
    groups: dict[str, list] = {}
    for record in evidence if isinstance(evidence, list) else []:
        record_id = record.get("evidence_id") if isinstance(record, dict) else None
        if not _is_text(record_id):
            problems = validate_evidence(record, config, now) or [_reason("missing_field", "evidence_id is missing.")]
            rejected.append({"evidence_id": record_id if isinstance(record_id, str) else None, "reasons": problems})
            continue
        groups.setdefault(record_id, []).append(record)

    for record_id, records in groups.items():
        if any(r != records[0] for r in records[1:]):
            for _ in records:
                rejected.append(
                    {
                        "evidence_id": record_id,
                        "reasons": [
                            _reason(
                                "conflicting_duplicate_evidence_id",
                                f"Evidence id '{record_id}' appears with different content; all copies are rejected.",
                            )
                        ],
                    }
                )
            continue
        problems = validate_evidence(records[0], config, now)
        if problems:
            for _ in records:
                rejected.append({"evidence_id": record_id, "reasons": problems})
        else:
            usable.append(records[0])
    return usable, rejected


# ------------------------------------------------------------------- evaluation


def _mismatches(record: dict, check: dict, service_id: str, config: dict) -> list[dict]:
    found = []
    evidence_id = record["evidence_id"]
    if record["device_id"] != check["device_id"]:
        found.append(
            _reason(
                "ignored_device_mismatch",
                f"Evidence {evidence_id} is about '{record['device_id']}', not the check's target '{check['device_id']}'.",
                evidence_id=evidence_id,
            )
        )
    if check.get("observer_id") is not None and record["observer_id"] != check["observer_id"]:
        found.append(
            _reason(
                "ignored_observer_mismatch",
                f"Evidence {evidence_id} was observed from '{record['observer_id']}', "
                f"but this check is defined from '{check['observer_id']}'.",
                evidence_id=evidence_id,
            )
        )
    wanted_kind = OBSERVER_KIND_FOR_EVIDENCE[check["evidence_kind"]]
    if _observer_kind(config, record["observer_id"]) != wanted_kind:
        message = (
            f"Evidence {evidence_id} comes from '{record['observer_id']}', which is not configured as a {wanted_kind}; "
            f"{check['evidence_kind']} evidence for this check must come from a {wanted_kind}."
        )
        if wanted_kind == "person":
            message += " " + PERSON_RULE_NOTE
        found.append(_reason("ignored_observer_kind_mismatch", message, evidence_id=evidence_id))
    if record["service_id"] != service_id:
        found.append(
            _reason(
                "ignored_service_mismatch",
                f"Evidence {evidence_id} belongs to service '{record['service_id']}', not '{service_id}'.",
                evidence_id=evidence_id,
            )
        )
    if record["evidence_kind"] != check["evidence_kind"]:
        found.append(
            _reason(
                "ignored_kind_mismatch",
                f"Evidence {evidence_id} is {record['evidence_kind']}; this check only accepts {check['evidence_kind']} evidence.",
                evidence_id=evidence_id,
            )
        )
    return found


# When two current records share a timestamp, "unavailable" sorts last so the
# conservative interpretation wins.
_OUTCOME_ORDER = {"positive": 0, "negative": 1, "unavailable": 2}


def evaluate_check(check_id: str, check: dict, service_id: str, evidence: list[dict], now: datetime, config: dict) -> dict:
    reasons: list[dict] = []
    matching: list[tuple[dict, datetime, float]] = []
    max_age = check["max_age_seconds"]

    for record in evidence:
        if record["claim_id"] != check["claim_id"]:
            continue  # a different claim is never evidence for this one
        mismatches = _mismatches(record, check, service_id, config)
        if mismatches:
            reasons.extend(mismatches)
            continue
        observed = parse_time(record["observed_at"])
        matching.append((record, observed, (now - observed).total_seconds()))

    current = [m for m in matching if m[2] <= max_age]
    stale = [m for m in matching if m[2] > max_age]
    for record, _, age in stale:
        reasons.append(
            _reason(
                "evidence_stale",
                f"Evidence {record['evidence_id']} is {int(age)} s old; this check allows {max_age} s.",
                evidence_id=record["evidence_id"],
                age_seconds=age,
            )
        )

    def result(status: str, used: list[str], history=None) -> dict:
        return {
            "check_id": check_id,
            "claim_id": check["claim_id"],
            "device_id": check["device_id"],
            "status": status,
            "evidence_used": used,
            "history": history,
            "reasons": reasons,
        }

    if not current:
        if stale:
            reasons.append(_reason("all_evidence_stale", "All matching evidence has expired."))
            return result(STALE, [])
        reasons.append(
            _reason("no_matching_evidence", "No current evidence matches this check's claim, target, observer, kind and service.")
        )
        return result(NOT_CHECKED, [])

    positives = [r for r, _, _ in current if r["outcome"] == "positive"]
    negatives = [r for r, _, _ in current if r["outcome"] == "negative"]
    if positives and negatives:
        reasons.append(
            _reason(
                "conflicting_evidence",
                "Current evidence for the same claim, target and service disagrees "
                f"(positive: {', '.join(r['evidence_id'] for r in positives)}; "
                f"negative: {', '.join(r['evidence_id'] for r in negatives)}). "
                "No automatic precedence is applied; a person must resolve it.",
                positive=[r["evidence_id"] for r in positives],
                negative=[r["evidence_id"] for r in negatives],
            )
        )
        return result(CONFLICT, [r["evidence_id"] for r in positives + negatives])

    latest, _, _ = max(current, key=lambda item: (item[1], _OUTCOME_ORDER[item[0]["outcome"]]))
    if latest["outcome"] == "unavailable":
        reasons.append(
            _reason(
                "observation_unavailable",
                f"The latest attempt ({latest['evidence_id']}) could not be performed by "
                f"'{latest['observer_id']}'. This says nothing about whether the device works.",
                evidence_id=latest["evidence_id"],
            )
        )
        history = None
        earlier = [(r, t) for r, t, _ in matching if r["outcome"] == "positive"]
        if earlier:
            last, last_time = max(earlier, key=lambda item: item[1])
            history = {
                "last_positive_at": last["observed_at"],
                "evidence_id": last["evidence_id"],
                "counts_toward_status": False,
            }
            reasons.append(
                _reason(
                    "history_last_positive",
                    f"Last positive observation for this claim, target, observer and service: {last['observed_at']} "
                    f"({last['evidence_id']}). History only; it does not satisfy the check.",
                    evidence_id=last["evidence_id"],
                )
            )
        return result(UNAVAILABLE, [latest["evidence_id"]], history)

    if positives:
        newest = max(positives, key=lambda r: parse_time(r["observed_at"]))
        reasons.append(
            _reason(
                "evidence_positive",
                f"{check.get('positive_message', 'Positive evidence.')} "
                f"Evidence {newest['evidence_id']} via {newest['method']} by '{newest['observer_id']}'.",
                evidence_id=newest["evidence_id"],
            )
        )
        return result(PASSED, [r["evidence_id"] for r in positives])

    newest = max(negatives, key=lambda r: parse_time(r["observed_at"]))
    reasons.append(
        _reason(
            "evidence_negative",
            f"{check.get('negative_message', 'Negative evidence.')} "
            f"Evidence {newest['evidence_id']} via {newest['method']} by '{newest['observer_id']}'.",
            evidence_id=newest["evidence_id"],
        )
    )
    return result(FAILED, [r["evidence_id"] for r in negatives])


def _not_evaluable(check_id: str, definition) -> dict:
    definition = definition if isinstance(definition, dict) else {}
    return {
        "check_id": check_id,
        "claim_id": definition.get("claim_id"),
        "device_id": definition.get("device_id"),
        "status": NOT_EVALUABLE,
        "evidence_used": [],
        "history": None,
        "reasons": [_reason("definition_unusable", f"Check '{check_id}' has no usable definition; no evidence can satisfy it.")],
    }


def decide_overall(required: list[str], checks: dict, config_problems: list[dict], names: str, rule_version) -> tuple[str, list[dict]]:
    """The only place `ready` is decided. Each guard stands on its own, so a
    gap elsewhere (for example an empty required set that was not flagged as a
    configuration problem) still cannot produce `ready`."""
    every_required_passed = bool(required) and all(
        check_id in checks and checks[check_id]["status"] == PASSED for check_id in required
    )
    if config_problems:
        return CONFIG_INCOMPLETE, config_problems
    if every_required_passed:
        return READY, [
            _reason(
                "all_required_checks_passed",
                f"Every required check ({names}) has current, matching, positive evidence for this service "
                f"under rule version '{rule_version}'. This is not whole-service readiness.",
            )
        ]
    reasons = [
        _reason("check_not_passed", f"Check '{cid}' is {c['status']}.", check_id=cid, status=c["status"])
        for cid, c in checks.items()
        if c["status"] != PASSED
    ]
    if not required:
        reasons.append(_reason("no_required_checks", "No required checks; zero failures is not readiness."))
    for check_id in required:
        if check_id not in checks:
            reasons.append(_reason("required_check_without_result", f"Required check '{check_id}' has no result.", check_id=check_id))
    return NOT_READY, reasons


def evaluate_service(config: dict, service_id: str, evidence: list, now) -> dict:
    """Evaluate all required checks for one service at time `now`."""
    now_dt = parse_time(now) if isinstance(now, str) else now
    if now_dt.tzinfo is None:
        raise ValueError("now must include a timezone")

    required, definitions, config_problems, scope = _configuration(config, service_id)
    usable, rejected = _screen_evidence(evidence, config if isinstance(config, dict) else {}, now_dt)

    checks = {}
    raw_checks = config.get("checks") if isinstance(config, dict) and isinstance(config.get("checks"), dict) else {}
    for check_id in required:
        if check_id in definitions:
            checks[check_id] = evaluate_check(check_id, definitions[check_id], service_id, usable, now_dt, config)
        else:
            checks[check_id] = _not_evaluable(check_id, raw_checks.get(check_id))

    names = ", ".join(scope["checks"]) or "(none)"
    scope["statement"] = (
        f"Readiness covers only these checks under rule version '{scope['rule_version']}': {names}. "
        "It is not a statement about the whole service."
    )

    overall, overall_reasons = decide_overall(required, checks, config_problems, names, scope["rule_version"])

    return {
        "service_id": service_id,
        "evaluated_at": now_dt.isoformat(),
        "rule_version": scope["rule_version"],
        "readiness_scope": scope,
        "overall": overall,
        "overall_reasons": overall_reasons,
        "checks": checks,
        "rejected_evidence": rejected,
    }
