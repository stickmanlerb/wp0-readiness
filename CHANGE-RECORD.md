# Change record — WP-0 fixture-only readiness slice

## Revision 2 — response to the independent review of 6 December 2026

| Field | Value |
|---|---|
| Work package | WP-0, revision 2: fixes for review blockers B1–B4 and the follow-up; still offline and synthetic |
| Date | 2026-12-06 |
| Author | Claude (Opus 5.5) |
| Reviewer | Independent reviewer of revision 1 (`WP0-Independent-Review-EN.md`), via Robert |
| Reviewed base | Revision 1 as shipped in `wp0-readiness.zip`, manifest SHA-256 `1caa9c03…f84fdda`. Same code as git commit `ef5e8f5` (which changed only this record). |
| Revision | The git commit that introduced this version of the record. Its id is in `REVISION.txt` inside the revision-2 review zip, and in the zip comment written by `git archive`. A commit cannot contain its own id. |
| Manifest | `MANIFEST.sha256`: 49 files (every tracked file except this record and the manifest itself). Manifest SHA-256 `1c78a5d73e8846a2643e9aec1e616fc3df047f3679181ff7f8c4e3de48eb3b13`. Verify with `shasum -a 256 -c MANIFEST.sha256`. |
| Rule version | `wp0-rules-1` → **`wp0-rules-2`** (baseline now enforced in code) |

### R2.1 Findings and responses

All four blockers were reproduced against revision 1 before fixing. Each produced `overall: ready` exactly as the review described. After the fix, the reviewer's reproductions give:

| Reproduction | Revision 2 result |
|---|---|
| B1, both definitions null, no evidence | `config_incomplete`; both checks `not_evaluable` |
| B1, one definition null, the other passes | `config_incomplete` |
| B2, template field omitted | `config_incomplete` |
| B3, workstation as manual confirmer | `not_ready`; start state `not_checked` |
| B3, automatic rule observer null | `config_incomplete` |
| B4, malformed conflicting duplicate, both orders | `not_ready` |

The control case c01 is still `ready`.

| Finding | Response | Regression coverage |
|---|---|---|
| **B1** Null required definitions give an empty green | **Fixed.** Every required definition is validated: object; non-empty `claim_id`; configured `device_id`; `evidence_kind` automatic/manual; positive-integer `max_age_seconds`; valid observer. An unusable definition gives `config_incomplete`, and the check is shown as `not_evaluable`. `ready` is decided in one function, `decide_overall`, which on its own also requires a non-empty required set and a `passed` result for **each** required check. | c19 (both null), c20 (one null while the other passes), c31 (bad max age), `test_null_and_malformed_definitions_never_ready` (5 broken shapes × 2 checks, and 4 bad values × 4 fields × 2 checks), `test_decide_overall_guards_stand_alone`, `test_ready_invariant` |
| **B2** Missing template requirements loosen readiness | **Fixed.** The Sunday baseline is fixed in code per rule version: under `wp0-rules-2`, both ATEM checks are mandatory, with pinned claim and evidence kind. A mandatory list that is missing, null, malformed or empty gives `config_incomplete`. So does a baseline check missing from the template or the service, or a baseline check whose claim or kind was changed. An altered baseline check is also shown as `not_evaluable`, so it can't display a misleading `passed`. Changing the baseline needs a new rule version. | c21 (field omitted), **c22 (manual check removed from both template and service; the reviewer's requested test)**, c23 (empty), c24 (null), c25 (malformed entry), c30 (start-state check redefined to accept reachability), c32 (unknown rule version) |
| **B3** Observer guarantees not enforced | **Fixed.** The automatic rule must name a configured observer of kind `workstation`; null or a person gives `config_incomplete`. Manual evidence counts only from observers of kind `person`. Automatic evidence must come from a `workstation`. **The `person` rule is a property of the synthetic test data only. It does not prove a real operator is authorized**; the reason message says so. | c26 (workstation supplies the manual confirmation), c27 (automatic rule observer null), c28 (automatic rule observer is a person), `test_reachability_never_satisfies_start_state` (now tries every configured observer with both kinds) |
| **B4** A malformed record hides a conflicting duplicate | **Fixed.** Evidence is grouped by id **before** validation. Copies with different content are all rejected, even if one is malformed. Identical valid repeats still collapse into one record, and identical invalid repeats are all rejected. | c29 (valid positive plus malformed negative with the same id), c18 (unchanged), `test_results_do_not_depend_on_evidence_order` (now **every permutation** for cases with up to 5 records) |
| **Follow-up** "Last reachable at" missing after observer loss | **Done.** `unavailable` results carry `history: {last_positive_at, evidence_id, counts_toward_status: false}` and reason `history_last_positive`. The history uses only evidence with the same claim, device, observer, kind and service. It never affects the status. | c12 (now also checks history) |
| **Plan** item: exact rule names in output | **Done.** Each result has `readiness_scope` with the rule version, the template, the exact check ids, and the statement "not a statement about the whole service". The `ready` reason names the checks. | Every case asserts the scope statement |
| **Evidence** item: mutation runner not included | **Done.** `tools/mutation_check.py` is committed. It works on a temporary copy and never edits the working tree. | 18 planted bugs, see R2.3 |

### R2.2 Other changes

- **New helper:** `mediacheck_ref/casefile.py` applies per-case `config_overrides`, so broken-config cases don't need extra config files. The format is language-neutral and documented in the README.
- **Safeguards:** `tools/` is now scanned too. `subprocess` is allowed there, for the mutation runner only; network modules are still forbidden.
- **Found while writing c30 (not in the review):** an altered baseline check could still show `passed` next to an overall `config_incomplete`. It's now `not_evaluable`.
- **Found by the mutation runner:** at first, removing the "non-empty required set" guard went undetected. An empty set is also flagged as a config problem, so no test exercised the guard alone. The decision was extracted into `decide_overall` and tested directly, and the mutation is now caught.

### R2.3 Tests run and results

- **Environment:** macOS (Darwin 24.6.0), Python 3.15.2, standard library only, offline.
- **Unit tests:** `python3 -m unittest discover -s tests -t . -v` gave `Ran 21 tests … OK`. The 32 fixture cases run as sub-tests in four of them.
- **Planted bugs:** `python3 tools/mutation_check.py` reported 18/18 caught, and the unmutated baseline passed:
  - the 9 revision-1 mutations
  - B1 silent skip of unusable definitions (the original defect)
  - B1 empty required set allowed to be ready
  - B1 missing result for a required check ignored
  - B2 baseline not enforced
  - B2 altered baseline check still evaluated
  - B3 observer kind not enforced on evidence
  - B3 automatic rule may omit its observer
  - B4 validate-before-group (the original defect)
  - history counted toward status
- **Archive check:** the full logs from re-running both commands on a clean extraction of the committed tree are in `TEST-RESULTS.txt` inside the revision-2 zip.
- **Not run:** Python versions other than 3.15.2. The reviewer ran revision 1 on 3.12.16; nothing older than 3.12 was tried. Also not run: other-language ports, and anything involving a device, network, UI or database (out of scope).

### R2.4 Decisions changed by this revision

- **Decision 7 of revision 1 is withdrawn.** Previously the manual check accepted any configured observer. It is replaced by the enforced observer-kind rule (B3).
- **Decision 6 is extended.** Duplicate handling now happens before validation (B4).
- **New: per-rule-version baseline in code.** Config can tighten scope but can't loosen it. Loosening needs a new rule version. **Proposal**; the reviewer suggested it as "an explicit, approved scope change belongs in a separate rule version".

### R2.5 Open questions (unchanged from the review, still unapproved)

- **Placeholders:** the real evidence lifetimes are still unset; 5 minutes and 3 hours are test values only.
- **Still to decide:**
  - operator permissions, and who may confirm the start state
  - how automatic observations attach to a service
  - who resolves conflicting valid evidence
  - the `not_applicable` waiver: how a service may waive a check, and under which rule version
- **Hosting:** the git remote is a private GitHub repository. Who may push there is still open.
- **No authorization:** this review does not authorize hardware access or deployment.

### R2.6 Rollback

Check out commit `ef5e8f5` (revision 1), or delete `wp0-readiness/`. There are no external effects beyond the private GitHub repository. Revision 2 has **not** been pushed.

---

## Revision 1 — original record (historical; superseded where revision 2 differs)

| Field | Value |
|---|---|
| Work package | WP-0: "ATEM reachable from this observer" + "Sunday start state manually confirmed for this service" |
| Date | 2026-12-06 |
| Author | Claude (Opus 5.5), at Robert's request via the collaborator workspace |
| Revision | Git commit `ef5e8f5`. Manifest: 32 files, SHA-256 `1caa9c03802f63866fc55bfa8b401e6ca1e9eded288acecba16bcd765f84fdda`. |

### 1. Goal and acceptance criteria

1. Two separate checks; a reachable mixer must never count as a confirmed start state.
2. Each check explains why it passed, failed or could not be evaluated.
3. Overall readiness only when every required check has current, matching evidence for the same service.
4. Tests for wrong device, stale evidence, separate events, missing checks, unreachable observer, and conflicting evidence. The conflict uses two observations about the **same claim**.
5. A deliberately truncated synthetic XML gives an explicit error and never passes.
6. Entirely offline: no device connections, network scans, real identifiers or exports, UI, database or app integration.
7. JSON fixtures and expected results; a standard-library Python evaluator as reference only.

### 2. Requirement → test traceability

| Requirement / handover test | Case(s) or test |
|---|---|
| Reachable ≠ confirmed | c02, c03, `test_reachability_never_satisfies_start_state` |
| Both checks pass, no false conflict between different claims | c01 |
| Wrong device (T10) | c04 |
| Wrong observer (T07) | c05 |
| Stale evidence (T03, T08) | c06; boundary at exactly max age: c07 |
| Separate events (T06) | c08 |
| Missing checks (T09) | c09, c10, unknown service test |
| Unreachable observer (T05) | c11, c12; contrast c13 |
| Conflict on the same claim (T02, T12) | c14, c15 |
| Unexpected input never green | c16, c17, c18 |
| Truncated XML gives an explicit error | `test_truncated_xml_is_explicit_error` and related preset tests |

### 3. Results (revision 1)

`Ran 15 tests … OK` on Python 3.15.2. Nine planted bugs were caught by a script that was not shipped; it is now shipped as `tools/mutation_check.py`. The independent review confirmed 15/15 on Python 3.12.16, and also found that these tests used only valid configurations. That gap is what produced B1–B4.

### 4. Design decisions (revision 1)

1. **Proposal:** both checks require evidence tagged with the service id.
2. **Proposal:** no precedence on conflict.
3. **Proposal:** latest-attempt rule for `unavailable`.
4. **Proposal:** the freshness boundary is inclusive.
5. **Proposal:** strict time handling, with zero clock-skew tolerance.
6. **Proposal:** duplicate ids (extended in revision 2).
7. **Proposal, withdrawn in revision 2:** the manual check accepts any configured observer.
8. **Evidenced:** a saved preset is never readiness evidence.
9. **Evidenced:** DOCTYPE/ENTITY are refused before parsing.

### 5. Risks and limits (still valid)

- Passing tests show the reference logic matches the fixtures. They do not validate any real observation, device mapping or operator workflow.
- The safeguard tests are a tripwire, not a sandbox.
- Messages are English only; the reason codes are the stable contract.
- **Real export format:** mapping the real ATEM schema needs a sanitized sample. Consider `defusedxml` for real files.
- **Field names:** reconcile them with `03-Datenmodell.md`, which was not available here.
