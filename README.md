# WP-0 — Fixture-only readiness slice (Media-Check, Speranța Linz)

**Synthetic data only.** No device connections, no network access, no real identifiers or exports, no UI, no database, no church-app integration. The Python package is a *reference implementation / test oracle* for the JSON fixtures. It does **not** decide the stack for the church app.

Revision 2 responds to the independent review of 6 December 2026. See `CHANGE-RECORD.md`.

## What it shows

Two independent checks for one synthetic service, under rule version `wp0-rules-2`:

| Check id | Claim | Accepts | Max age |
|---|---|---|---|
| `atem_reachable` | Switcher A responded to a reachability observation **from synthetic-observer-1** | automatic evidence from that configured workstation only | 300 s |
| `sunday_start_state_confirmed` | A person confirmed the intended Sunday start state **for this service** | manual evidence from an observer configured as `person` only | 3 h |

- **Reachable is never confirmed.** The claims differ. The start-state check refuses automatic evidence even when that evidence uses the same claim id. Under `wp0-rules-2`, both checks' claim and evidence kind are fixed in code, so a config edit can't redefine them.
- **The `person` rule is about synthetic test data only.** It does not prove that a real operator is authorized.

### The configuration is checked as strictly as the evidence

- **Fixed baseline:** under `wp0-rules-2`, both ATEM checks are mandatory for the Sunday template. Removing one from the template, the service, or both gives `config_incomplete`. Changing the baseline needs a new rule version, not a config edit.
- **Problems that give `config_incomplete`, never `ready`:**
  - a required check definition that is missing, null or malformed
  - an automatic rule without a configured workstation observer
  - an altered baseline check
  - an empty or missing mandatory list
  - an unknown rule version
- **No result from a broken definition:** checks with an unusable definition are shown as `not_evaluable`. No evidence can satisfy them.

### When `ready` is reported

Overall `ready` is reported **only** when all of these hold:
- the configuration has no problems
- the required-check set is not empty
- there is a `passed` result for every required check, with current, matching (same device, observer, observer kind, evidence kind and service), positive and uncontradicted evidence.

Every result names its scope (`readiness_scope`): the rule version and the exact checks covered. It is not a statement about the whole service.

### Statuses

| Check status | Meaning |
|---|---|
| `passed` | Current, matching, positive evidence; no current negative evidence |
| `failed` | Current, matching, negative evidence only |
| `conflict` | Current positive **and** negative evidence for the same claim/target/service. No precedence is applied. |
| `unavailable` | Latest current attempt could not be performed by the observer. Neither a failure nor a pass. `history.last_positive_at` shows the last positive observation, when known. It never counts toward the status. |
| `stale` | Matching evidence exists but all of it is older than the check's maximum age |
| `not_checked` | No matching evidence; mismatched records are listed in the reasons |
| `not_evaluable` | The check's definition is unusable; no evidence can satisfy it |

Overall: `ready` · `not_ready` · `config_incomplete`.

### Evidence screening

Records are grouped by `evidence_id` **before** validation:
- identical repeats collapse to one record
- copies with different content are all rejected, even when one of them is malformed
- malformed, future-dated, timezone-less or unknown-observer records never count

## Layout

```text
fixtures/config.json            synthetic devices, observers, check rules, service template, services
fixtures/cases/c01…c32.json     inputs, optional config_overrides, expected result (language-neutral)
fixtures/presets/*.xml          synthetic saved-preset files: valid, deviating, truncated
mediacheck_ref/evaluator.py     pure evaluation (no clock, file, network or device access)
mediacheck_ref/casefile.py      loads a case and applies its config_overrides
mediacheck_ref/preset.py        offline reader for the invented preset format; never returns "passed"
mediacheck_ref/__main__.py      print one case's full evaluation as JSON
tests/                          case runner, preset tests, safeguards
tools/mutation_check.py         planted-bug check: every mutation must make the suite fail
CHANGE-RECORD.md                review record: findings and responses, results, open questions
```

## Run

Standard library only. Tested with Python 3.15.2 on macOS; the reviewer ran revision 1 with Python 3.12.16. Intended for 3.9+, but versions older than 3.12 were not tested.

```sh
cd wp0-readiness
python3 -m unittest discover -s tests -t . -v
python3 tools/mutation_check.py          # copies the tree to a temp dir; never edits the working tree
python3 -m mediacheck_ref fixtures/cases/c22_manual_removed_from_template_and_service.json
```

## Porting the fixtures

A case may carry `config_overrides`: a list of `{"path": [...], "value": ...}` or `{"path": [...], "delete": true}`, applied in order to a copy of `fixtures/config.json`.

A port to another language must give, for each case file:
- the same `overall`
- the same status per check
- a superset of the listed reason codes
- the same rejected evidence ids (as a multiset)
- the listed `history_last_positive_evidence_id`, where given

Message texts are not part of the contract; reason codes are.
