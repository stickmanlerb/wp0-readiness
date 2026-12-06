# WP-0 — Fixture-only readiness slice (Media-Check, Speranța Linz)

**Synthetic data only.** No device connections, no network access, no real identifiers or exports, no UI, no database, no church-app integration. The Python package is a *reference implementation / test oracle* for the JSON fixtures; it does **not** decide the stack for the church app.

## What it shows

Two independent checks for one synthetic service:

| Check id | Claim | Accepts | Max age |
|---|---|---|---|
| `atem_reachable` | Switcher A responded to a reachability observation **from synthetic-observer-1** | automatic evidence from that observer only | 300 s |
| `sunday_start_state_confirmed` | A person confirmed the intended Sunday start state **for this service** | manual evidence only | 3 h |

A reachable mixer can never satisfy the start-state check. The claims differ, and the start-state check refuses automatic evidence even when that evidence uses the same claim id.

Overall `ready` is reported **only** when the service's configuration is complete and every required check has current, matching (same device, observer, kind and service), positive and uncontradicted evidence. Every check result carries reasons; `ready` covers only the configured checks.

### Statuses

| Check status | Meaning |
|---|---|
| `passed` | Current, matching, positive evidence; no current negative evidence |
| `failed` | Current, matching, negative evidence only |
| `conflict` | Current positive **and** negative evidence for the same claim/target/service. No precedence is applied. |
| `unavailable` | Latest current attempt could not be performed by the observer. Neither a failure nor a pass. |
| `stale` | Matching evidence exists but all of it is older than the check's maximum age |
| `not_checked` | No matching evidence; mismatched records are listed in the reasons |

Overall: `ready` · `not_ready` · `config_incomplete` (required-check set empty, missing a template's mandatory check, or referring to an unknown check or service).

## Layout

```text
fixtures/config.json            synthetic devices, observers, check rules, service template, services
fixtures/cases/c01…c18.json     input evidence + "now" + expected result (language-neutral)
fixtures/presets/*.xml          synthetic saved-preset files: valid, deviating, truncated
mediacheck_ref/evaluator.py     pure evaluation (no clock, file, network or device access)
mediacheck_ref/preset.py        offline reader for the invented preset format; never returns "passed"
mediacheck_ref/__main__.py      print one case's full evaluation as JSON
tests/                          case runner, preset tests, safeguards
CHANGE-RECORD.md                review record: decisions, results, open questions, file hashes
```

## Run

Standard library only. Tested with Python 3.15.2 on macOS; intended for 3.9+ but older versions were not tested.

```sh
cd wp0-readiness
python3 -m unittest discover -s tests -t . -v
python3 -m mediacheck_ref fixtures/cases/c14_conflict_manual_same_claim.json
```

## Porting the fixtures

A port to another language must give, for each case file, the same `overall`, the same status per check, a superset of the listed reason codes, and the same rejected evidence ids. Message texts are not part of the contract; reason codes are.
