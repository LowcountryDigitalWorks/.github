# CI evidence v1 · offline pilot

Use [the manifest](../ci/profiles.v1.json) with a **trusted** request and sanitized observations. This is a consistency check, with no check registration, scanner execution, PR authority or deployment effect. PASS means the supplied evidence covers the selected scope. A fabricated request and receipts can agree. Never let a candidate supply the validator, manifest, expected scope, approved exceptions, clock, run identities or authoritative artifact hashes.

## Adoption matrix

R is required when selected, O is an optional addition before selection, and N/A is outside that profile alone. Combine applicable rows by union, always with Core. A required check in any row wins. Optional additions become mandatory once selected. Each R includes its own receipt. A skipped job is never a way to select N/A.

| Profile | R | O | N/A example for this profile alone |
| --- | --- | --- | --- |
| Core | Betterleaks history and candidate tree, actionlint and offline zizmor | build, format | language suites on docs |
| JS/TS | types, tests, OSV lockfile scan, JS CodeQL | format, build | Python typing |
| Python | typing, tests, Python dependency audit | format, build | npm OSV |
| Blood | compiler check/build, unit and differential per expected module | shadow | CodeQL JS on Blood-only code |
| Website | accessibility, browser, performance budget | build | API authorization on a static site |
| API | contracts, allow/deny authorization, dependency audit | build | browser on a headless service |
| Release | artifact integrity, deployment preflight, recovery test | additional browser evidence | language checks from unrelated stacks |
| High Assurance | fresh isolation and teardown, negative tests, author-excluded acceptance | additional shadow proof | website checks on a headless utility |

V1 targets workflow-bearing repos and JS/TS with supported lockfiles and applicable CodeQL. If those assumptions do not hold, record the applicability decision outside this tool and review a narrower manifest before adoption. Do not silently strip checks. Profile selection is an independent policy decision. This matrix proposes expectations, it does not enumerate enforced branch protections.

## Observed default branches, 2026-12-30

Read-only snapshot of 124 workflow YAML files in 28 visible repositories. Counted direct external `uses` of the central workflows, excluding templates and self-proofs. All 19 references had full SHA pins. Pinning alone says nothing about equivalence to current main, execution, or acceptance. S = security-secrets, D = security-dependencies-npm, Q = security-codeql-js (all .yml). Short revisions below are lookup aids only.

| Public caller at revision | S | D | Q |
| --- | --- | --- | --- |
| owner-console 2bc85ec9 | d8a2f4e | — | d8a2f4e |
| gas-engine a2312d51 | ea28529 | — | ea28529 |
| blood-lab 543e11db | — | — | — |
| infrastructure-tools 47d3c4b7 | 86b5750 | — | ea28529 |
| lowcountrydigitalworks.com 06e7eb25 | ede43e9 | 2f38cc6 | a377e52 |
| ai-workflow-readiness a4df9eb1 | 48aae1b | 2f38cc6 | a377e52 |
| configurator e63451b7 | 48aae1b | — | a377e52 |
| website-quality-toolkit 9566cd2e | ea28529 | ea28529 | ea28529 |
| secure-exchange a0650ec4 | — | ebf64d4 | — |

One additional private caller uses S. Totals are S 8, D 4, Q 7. No direct references in the other 19 repositories, including the central repo. Local controls can still exist. At central main `48aae1b`, workflow validation is local. The three prove workflows exercise secret canary and dependency online/offline paths, with dependency proofs path-filtered. The JavaScript website starter pins S/D/Q to a377e52 and has schedule and draft filters. The other starters run a tracked-text pattern check or repository Python validator. All three starters gate draft jobs. None provides this normalized evidence.

| Pilot | Existing signals | Fictional target and gaps |
| --- | --- | --- |
| Owner Console | checks.yml quality covers types, fixture tests, formatting and build, plus S and separate Q | Core + JS/TS + format/build. Require D, workflow validation and verified step receipts. |
| G.A.S. | contracts.yml aggregates npm check, audit and hygiene, skips drafts. Security baseline calls Q and S | Core + JS/TS + API + build. Separate schema, tests and authorization proof. Native audit cannot substitute for D. |
| Blood Lab | ci.yml blood module suites and bloodpdf-shadow | Core + Blood + shadow. Inventory modules independently, require each applicable differential, preserve shadow comparison. Add JS/TS for applicable JS scope. Pending PRs excluded. |

## Try a fictional pilot

Python 3.11+, standard library only, from the repository root. Use a new output directory. The fixture writer models both sides of the trust boundary for testing only.

```sh
python -B test/ci_evidence.py -v
python -B test/ci_evidence.py gas-engine ../fictional-gas
python -B ci/validate.py ../fictional-gas/request.json ../fictional-gas/evidence.json ../fictional-gas
```

Choose `owner-console`, `gas-engine` or `blood-lab`. The [fictional inventories](../test/fixtures/ci-pilots.json) are deliberately small. The CLI returns 0 for PASS or 1 for BLOCK, printing only fixed codes and manifest check IDs.

## Receipt contract and trust boundary

1. Independent policy selects the repository, full immutable head, base and resulting tree, profiles, extras and complete partition list per check. Bind the latest expected positive run ID and attempt and SHA-256 of each sanitized receipt from a trusted source. Use an independent UTC `as_of` clock. V1 models PR candidates. A synthetic merge SHA cannot replace the head. Reconstruct expectations after a base change or rerun.
2. A future trusted collector must verify the producer, reviewed workflow revision, checkout and run provenance, actual successful step outcomes (including any tolerated failures), artifact ownership, and reviewer independence before normalization. Inspect each matrix partition. Never infer execution from an aggregate conclusion, a label, empty scan or HTTP acceptance. Preserve skipped, missing, cancelled, failed and unfinished states. No collector or attestation service ships here.
3. Each observed check binds the candidate, run, attempt, completed status, success conclusion, boolean execution, ordered UTC times within the proposed 24-hour window and exact successful steps per partition. Times use whole seconds with Z. Unexpected checks, duplicate keys, missing partitions and unknown versions block. Supply only selected checks. Each local `<check>.json` must contain exactly version, check and receipt matching the observation and expected byte digest. Use a clean isolated directory of regular files, no links. Inputs are capped at 1 MiB each.
4. Only OSV can carry a disposition. Require the independent approved record and identical observed record, bound to the candidate, check, digest reference to the exact approved disposition, approval time and exclusive expiry. The collector must verify the existing package/advisory, issue, dates and risk policy and bind the actual disposition used. No waiver of execution, artifact, or failure. Never include scanner output, secret bytes, inventories, free text or customer data. Keep [scanner scope and provenance holds](SECRET_SCANNING_SCOPE.md), offline defaults and all existing controls intact.

First independently review the manifest and negative cases. Then compare read-only shadow receipts to exact pilot jobs and investigate every mismatch. Adoption, protected caller pins, producer trust, rulesets and release each need separate authorization. Until then keep all existing checks and holds. To roll back this pilot, stop invoking the offline CLI and revert the source change.
