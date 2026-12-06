"""Pure readiness evaluation for WP-0.

Inputs are plain dicts (as loaded from the JSON fixtures) and an explicit "now".
No clock, file, network or device access happens here: the caller supplies all
data, so every result is reproducible from its inputs.

Per-check statuses:
  passed       current, matching, positive evidence and nothing contradicting it
  failed       current, matching, negative evidence only
  conflict     current positive AND negative evidence for the same claim/target/service
  unavailable  the most recent current attempt could not be performed by the observer
               (not a device failure, not a success)
  stale        matching evidence exists but all of it is older than the check allows
  not_checked  no matching evidence at all (mismatched evidence is listed in reasons)

Overall statuses:
  ready              every required check passed and the service configuration is complete
  not_ready          configuration is complete but at least one required check did not pass
  config_incomplete  the service's required-check set is missing, empty or inconsistent;
                     never treated as ready, whatever the individual checks say
"""

from __future__ import annotations

from datetime import datetime

PASSED = "passed"
FAILED = "failed"
CONFLICT = "conflict"
UNAVAILABLE = "unavailable"
STALE = "stale"
NOT_CHECKED = "not_checked"

READY = "ready"
NOT_READY = "not_ready"
CONFIG_INCOMPLETE = "config_incomplete"

OUTCOMES = ("positive", "negative", "unavailable")
EVIDENCE_KINDS = ("automatic", "manual")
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


def validate_evidence(record, config: dict, now: datetime) -> list[dict]:
    """Return a list of problems; an empty list means the record is usable."""
    if not isinstance(record, dict):
        return [_reason("malformed_evidence", "Evidence record is not an object.")]
    problems = []
    for name in REQUIRED_EVIDENCE_FIELDS:
        if not isinstance(record.get(name), str) or not record.get(name):
            problems.append(_reason("missing_field", f"Required field '{name}' is missing or empty.", field=name))
    if problems:
        return problems
    if record["evidence_kind"] not in EVIDENCE_KINDS:
        problems.append(_reason("invalid_evidence_kind", f"Unknown evidence_kind '{record['evidence_kind']}'."))
    if record["outcome"] not in OUTCOMES:
        problems.append(_reason("invalid_outcome", f"Unknown outcome '{record['outcome']}'."))
    if record["observer_id"] not in config.get("observers", {}):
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


def _mismatches(record: dict, check: dict, service_id: str) -> list[dict]:
    found = []
    if record["device_id"] != check["device_id"]:
        found.append(
            _reason(
                "ignored_device_mismatch",
                f"Evidence {record['evidence_id']} is about '{record['device_id']}', "
                f"not the check's target '{check['device_id']}'.",
                evidence_id=record["evidence_id"],
            )
        )
    if check.get("observer_id") and record["observer_id"] != check["observer_id"]:
        found.append(
            _reason(
                "ignored_observer_mismatch",
                f"Evidence {record['evidence_id']} was observed from '{record['observer_id']}', "
                f"but this check is defined from '{check['observer_id']}'.",
                evidence_id=record["evidence_id"],
            )
        )
    if record["service_id"] != service_id:
        found.append(
            _reason(
                "ignored_service_mismatch",
                f"Evidence {record['evidence_id']} belongs to service '{record['service_id']}', "
                f"not '{service_id}'.",
                evidence_id=record["evidence_id"],
            )
        )
    if record["evidence_kind"] != check["evidence_kind"]:
        found.append(
            _reason(
                "ignored_kind_mismatch",
                f"Evidence {record['evidence_id']} is {record['evidence_kind']}; "
                f"this check only accepts {check['evidence_kind']} evidence.",
                evidence_id=record["evidence_id"],
            )
        )
    return found


# When two current records share a timestamp, "unavailable" sorts last so the
# conservative interpretation wins.
_OUTCOME_ORDER = {"positive": 0, "negative": 1, "unavailable": 2}


def evaluate_check(check_id: str, check: dict, service_id: str, evidence: list[dict], now: datetime) -> dict:
    reasons: list[dict] = []
    current: list[tuple[dict, datetime, float]] = []
    stale: list[tuple[dict, datetime, float]] = []
    max_age = check["max_age_seconds"]

    for record in evidence:
        if record["claim_id"] != check["claim_id"]:
            continue  # a different claim is never evidence for this one
        mismatches = _mismatches(record, check, service_id)
        if mismatches:
            reasons.extend(mismatches)
            continue
        observed = parse_time(record["observed_at"])
        age = (now - observed).total_seconds()
        (current if age <= max_age else stale).append((record, observed, age))

    for record, _, age in stale:
        reasons.append(
            _reason(
                "evidence_stale",
                f"Evidence {record['evidence_id']} is {int(age)} s old; this check allows {max_age} s.",
                evidence_id=record["evidence_id"],
                age_seconds=age,
            )
        )

    def result(status: str, used: list[str]) -> dict:
        return {
            "check_id": check_id,
            "claim_id": check["claim_id"],
            "device_id": check["device_id"],
            "status": status,
            "evidence_used": used,
            "reasons": reasons,
        }

    if not current:
        if stale:
            reasons.append(_reason("all_evidence_stale", "All matching evidence has expired."))
            return result(STALE, [])
        reasons.append(_reason("no_matching_evidence", "No current evidence matches this check's claim, target, observer, kind and service."))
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

    latest, _, latest_age = max(current, key=lambda item: (item[1], _OUTCOME_ORDER[item[0]["outcome"]]))
    if latest["outcome"] == "unavailable":
        reasons.append(
            _reason(
                "observation_unavailable",
                f"The latest attempt ({latest['evidence_id']}) could not be performed by "
                f"'{latest['observer_id']}'. This says nothing about whether the device works.",
                evidence_id=latest["evidence_id"],
            )
        )
        return result(UNAVAILABLE, [latest["evidence_id"]])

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


def _configuration_problems(config: dict, service_id: str) -> tuple[list[str], list[dict]]:
    services = config.get("services", {})
    if service_id not in services:
        return [], [_reason("unknown_service", f"Service '{service_id}' is not configured.")]
    service = services[service_id]
    required = list(service.get("required_checks", []))
    problems = []
    if not required:
        problems.append(_reason("no_required_checks", "The service has no required checks; zero failures is not readiness."))
    template = config.get("service_templates", {}).get(service.get("template"))
    if template is None:
        problems.append(_reason("unknown_template", f"Service template '{service.get('template')}' is not configured."))
    else:
        for check_id in template.get("mandatory_checks", []):
            if check_id not in required:
                problems.append(
                    _reason(
                        "missing_mandatory_check",
                        f"Mandatory check '{check_id}' from template '{service.get('template')}' is not required for this service.",
                        check_id=check_id,
                    )
                )
    for check_id in required:
        if check_id not in config.get("checks", {}):
            problems.append(_reason("unknown_check", f"Required check '{check_id}' is not defined.", check_id=check_id))
    return required, problems


def evaluate_service(config: dict, service_id: str, evidence: list, now) -> dict:
    """Evaluate all required checks for one service at time `now`."""
    now_dt = parse_time(now) if isinstance(now, str) else now
    if now_dt.tzinfo is None:
        raise ValueError("now must include a timezone")

    required, config_problems = _configuration_problems(config, service_id)

    usable: list[dict] = []
    rejected: list[dict] = []
    by_id: dict[str, list[dict]] = {}
    for record in evidence:
        problems = validate_evidence(record, config, now_dt)
        record_id = record.get("evidence_id") if isinstance(record, dict) else None
        if problems:
            rejected.append({"evidence_id": record_id, "reasons": problems})
            continue
        by_id.setdefault(record_id, []).append(record)
    for record_id, records in by_id.items():
        if all(r == records[0] for r in records):
            usable.append(records[0])  # exact repeats collapse to one record
            continue
        # Same id, different content: no record is trusted over another.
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

    checks = {}
    for check_id in required:
        definition = config.get("checks", {}).get(check_id)
        if definition is not None:
            checks[check_id] = evaluate_check(check_id, definition, service_id, usable, now_dt)

    if config_problems:
        overall, overall_reasons = CONFIG_INCOMPLETE, config_problems
    elif all(c["status"] == PASSED for c in checks.values()):
        overall = READY
        overall_reasons = [
            _reason("all_required_checks_passed", "Every required check has current, matching, positive evidence for this service. "
                    "Readiness covers only these configured checks.")
        ]
    else:
        overall = NOT_READY
        overall_reasons = [
            _reason("check_not_passed", f"Check '{cid}' is {c['status']}.", check_id=cid, status=c["status"])
            for cid, c in checks.items()
            if c["status"] != PASSED
        ]

    return {
        "service_id": service_id,
        "evaluated_at": now_dt.isoformat(),
        "rule_version": config.get("rule_version"),
        "overall": overall,
        "overall_reasons": overall_reasons,
        "checks": checks,
        "rejected_evidence": rejected,
    }
