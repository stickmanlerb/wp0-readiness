# Change record — WP-0 fixture-only readiness slice

| Field | Value |
|---|---|
| Work package | WP-0: "ATEM reachable from this observer" + "Sunday start state manually confirmed for this service" |
| Date | 2026-12-06 |
| Author | Claude (Opus 5.5), at Robert's request via the collaborator workspace |
| Reviewer | **Unassigned.** Needs a different reviewer (collaborator, Codex or Copilot) per handover §3 |
| Revision | Git repository in this folder; the reviewed revision is the commit that introduced this record (`git log --follow CHANGE-RECORD.md`). Content hashes are also kept in `MANIFEST.sha256` (32 files; manifest SHA-256 `1caa9c03802f63866fc55bfa8b401e6ca1e9eded288acecba16bcd765f84fdda`; verify with `shasum -a 256 -c MANIFEST.sha256`). This record and `.gitignore` are not in the manifest. |
| Status labels | Handover vocabulary: everything below is **Evidenced** (by the tests listed) unless marked **Proposal** or **Open question** |

## 1. Goal and acceptance criteria

From Robert's request:

1. Two separate checks; a reachable mixer must never count as a confirmed start state.
2. Each check explains why it passed, failed or could not be evaluated.
3. Overall readiness only when every required check has current, matching evidence for the same service.
4. Tests for wrong device, stale evidence, separate events, missing checks, unreachable observer, and conflicting evidence. The conflict uses two observations about the **same claim**.
5. A deliberately truncated synthetic XML gives an explicit error and never passes.
6. Entirely offline: no device connections, network scans, real identifiers or exports, UI, database or app integration.
7. JSON fixtures and expected results; a standard-library Python evaluator as reference only.

## 2. What was built

| Path | Content |
|---|---|
| `fixtures/config.json` | 2 synthetic devices, 4 synthetic observers (2 workstations, 2 people), 2 check rules, a `sunday` template with both checks mandatory, 4 services (two normal, one missing a check, one empty) |
| `fixtures/cases/c01…c18.json` | 18 cases: evidence, evaluation time, service, and expected overall status, per-check status, reason codes and rejected evidence ids |
| `fixtures/presets/` | Invented XML format (not Blackmagic's): valid, deviating, and **truncated**. The truncated file is the first 260 bytes of the valid one, cut inside `<MixEffect`; a test checks this. |
| `mediacheck_ref/evaluator.py` | Pure function `evaluate_service(config, service_id, evidence, now)` |
| `mediacheck_ref/preset.py` | Offline reader for the invented format. Its outcomes are `error`, `differs_from_intended` or `matches_saved_file`; it never returns `passed`. |
| `tests/` | Case runner, order-independence, structural rule tests, preset tests, safeguards (no network or process imports; no IPv4- or MAC-like strings in fixtures; identifiers prefixed `synthetic-`) |

## 3. Requirement → test traceability

| Requirement / handover test | Case(s) or test |
|---|---|
| Reachable ≠ confirmed | c02, c03, `test_reachability_never_satisfies_start_state` |
| Both checks pass, no false conflict between different claims | c01 |
| Wrong device (T10) | c04 |
| Wrong observer (T07, observer perspective) | c05 |
| Stale evidence (T03, T08) | c06; boundary at exactly max age: c07 |
| Separate events (T06) | c08 |
| Missing checks (T09) | c09 (mandatory check omitted), c10 (zero checks), unknown service test |
| Unreachable observer (T05) | c11, c12 (observer loses access after a positive); contrast c13 (target did not respond = `failed`, message says this does not prove device failure) |
| Conflict on the same claim (T02, T12) | c14 (two operators disagree), c15 (two reachability results disagree) |
| Unexpected input never green | c16 (future timestamp), c17 (missing, invalid or timezone-less fields, unknown observer), c18 (duplicate ids) |
| Truncated XML gives an explicit error | `test_truncated_xml_is_explicit_error`, plus empty file, wrong root, missing fields, DOCTYPE/ENTITY |

## 4. Tests run and results

- **Environment:** macOS (Darwin 24.6.0), Python 3.15.2 (`/opt/homebrew/bin/python3`), standard library only, run offline.
- **Command:** `python3 -m unittest discover -s tests -t . -v`
- **Result:** `Ran 15 tests … OK`. Two of the tests loop over all 18 cases as sub-tests.
- **Mutation check (done once, in a scratch copy; the deliverable was not modified):** nine bugs were planted one at a time, and each one made the suite fail:
  1. boundary `<=` changed to `<`
  2. device mismatch ignored
  3. service mismatch ignored
  4. kind mismatch ignored
  5. "newest wins" instead of conflict
  6. config problems ignored
  7. `unavailable` treated as a pass
  8. future timestamps allowed
  9. truncated XML swallowed

  The mutation script is not part of the deliverable.

**Not run:** other Python versions (the code is intended for 3.9+, unverified), any other language port, and anything involving a device, network, UI or database (out of scope by design).

## 5. Design decisions made in this package (reviewer: please challenge)

1. **Proposal — Both checks require evidence tagged with the service id.** This follows the request ("same service"). It means an automatic collector must stamp observations with the active service.
2. **Proposal — No precedence on conflict.** Current positive and negative evidence for the same claim, target and service gives `conflict` until a person resolves it. Newer evidence does not silently win (handover §10.3, T12).
3. **Proposal — Latest-attempt rule for `unavailable`.** If the newest current record is `unavailable`, the check is `unavailable` even when an older positive is still within its window (c12). On equal timestamps `unavailable` wins. The trade-off: a negative followed by an `unavailable` also shows `unavailable` (still not ready; the earlier negative isn't surfaced as `failed`).
4. **Proposal — Freshness boundary is inclusive.** An age equal to the maximum still counts as current.
5. **Proposal — Strict time handling.** Timestamps without a timezone are rejected, and any future timestamp is rejected, with zero clock-skew tolerance.
6. **Proposal — Duplicate ids.** Identical repeats collapse into one record; the same id with different content means all copies are rejected (first-wins would be arbitrary precedence).
7. **Proposal — Manual check accepts any configured observer.** For the manual check (`observer_id: null`), any configured observer is accepted, including a workstation id. This is only kept out by `evidence_kind: manual`.
8. **Evidenced — A saved preset is never readiness evidence.** `preset.py` has no `passed` outcome. Its comparison is labelled "saved file, not live state", and automatic evidence claiming the start state is ignored (c03).
9. **Evidenced — DOCTYPE/ENTITY are refused** before parsing, rather than relying on parser limits.

## 6. Open decisions and questions (for Robert, the collaborator and the church)

1. **Reviewer assignment** for this revision.
2. **Maximum ages:** 300 s for reachability and 3 h for the manual confirmation are placeholders. Operators must set them, possibly relative to the service start time rather than to "now".
3. **Who may confirm** the start state: any operator, or a named role? Does it need the person's identity or role in the evidence?
4. **Clock-skew tolerance** for future timestamps, and which clock is authoritative (handover §10.4).
5. **Service tagging** of automatic observations: how a collector knows the active service, or whether some automatic checks should instead be valid across services within a time window.
6. **`not_applicable`:** how a service explicitly waives a mandatory template check. This is not modelled yet; omission is currently always `config_incomplete`.
7. **Negative-then-unavailable display** (decision 3): should an earlier current `failed` be surfaced more prominently?
8. **Real export format:** mapping the real ATEM export schema needs a sanitized sample. The invented format here proves only the error path. Consider `defusedxml` (not stdlib) for real files.
9. **Revision control:** resolved. A local git repository was created at Robert's request; no remote is configured. Where it is hosted, and who may push, is still open.
10. **Data-model field names** (`claim_id`, `observer_id`, `evidence_kind`, …) follow handover §10.1. Reconcile them with `03-Datenmodell.md`, which was not available here.

## 7. Risks and limits

- Passing tests show the reference logic matches the fixtures. They do not validate any real observation, device mapping or operator workflow.
- The safeguard tests scan for forbidden imports and address-like strings. That's a tripwire, not a sandbox.
- Messages are English only; the reason codes are the stable contract.

## 8. Rollback

Self-contained folder with no external effects. To roll back, delete `wp0-readiness/`.
