# Read-only pilot evidence shadow

This extension of [CI evidence v1](CI_EVIDENCE.md) observes three existing PRs. Run from a trusted copy of this repository with Python 3.11+ and existing read-only GitHub access. Never run a candidate's copy with credentials.

```sh
python -B test/ci_evidence.py -v
python -B test/ci_shadow.py -v
python -B ci/shadow.py
```

The last command intentionally exits 1 with HOLD. It uses authenticated GETs only, to github.com through gh, for a fixed pilot list. It inspects PR and commit metadata, workflow directory entries, the candidate's PR runs, attempt-specific jobs and artifact metadata. No workflow triggers, log reads, artifact downloads, user input paths, writes or fallback hosts. The fixed-size inventory refuses additional pages, duplicate identities, reruns, head/base changes, synthetic merge parent drift and mismatched workflow, reusable pin, job or run references. On failure it prints a fixed hold code. Reinventory after any change. Reads across endpoints are observations at different times, never an atomic authorization.

## Observed 30 December 2026 ET

[Named jobs and step mapping](../ci/pilots.v1.json) records the full head, actual PR base, current synthetic merge SHA and tree, caller blob at base and head/merge, workflow IDs, exact reusable pins, runs, attempts, job IDs, partitions and evidence signals. All five runs were attempt 1, all nine jobs singletons. Zero Actions artifacts were listed for every run. The refs and current workflow blobs are observations, never proof of the revision the runner executed.

| Pilot and profile scope | Native readback | Gaps beyond shared holds |
| --- | --- | --- |
| [Owner Console #20](https://github.com/LowcountryDigitalWorks/owner-console/pull/20) · Core + JS/TS + format/build | [Quality and secrets](https://github.com/LowcountryDigitalWorks/owner-console/actions/runs/52854675757) and [CodeQL](https://github.com/LowcountryDigitalWorks/owner-console/actions/runs/52854675733) reported success. Two optional scanner self-tests skipped. | No mapped workflow lint or OSV scan. |
| [G.A.S. #211](https://github.com/LowcountryDigitalWorks/gas-engine/pull/211) · Core + JS/TS + API + build | Stacked on #210's head. [Contracts](https://github.com/LowcountryDigitalWorks/gas-engine/actions/runs/52763530653) skipped with no steps. [Security](https://github.com/LowcountryDigitalWorks/gas-engine/actions/runs/52763531338) reported two successful jobs and two skipped optional scanner steps. | No types, build, tests, schema or audit execution in contracts. Authorization, workflow lint and OSV unmapped. A composite command is one signal only. |
| [Blood Lab #13](https://github.com/LowcountryDigitalWorks/blood-lab/pull/13) · Core + Blood + shadow | [Three jobs](https://github.com/LowcountryDigitalWorks/blood-lab/actions/runs/52855274974) reported success. Nine optional scanner steps skipped. Caller blob changed from 180aacb to dbe753b. | Workflow lint unmapped. Module steps bundle subcommands. Require separate proof per applicable module before promotion. JS host/oracle use alone does not impose a full JS app suite on a Blood change. |

No Python, website, release or high-assurance suite is inferred here. The mappings scope these examples only. Native test names and combined steps do not establish subtest coverage. A skipped optional canary does not prove it ran, nor is it a substitute for a required scanner step.

## What is known

For all three PRs the current merge and head are distinct commits with equal trees. The Git commit trees and exact base/head pair are available. Checkout **execution identity remains unknown**. Neither a run head SHA, a merge ref resolved later nor a successful checkout step identifies the runner's actual commit. The same applies to executed caller revision and raw outcome before continue-on-error. Missing artifacts mean no durable job binding, authoritative digest or exception approval. Never infer a secret scan's internal tree identity from its checkout. Preserve all existing scanner scope, review and isolation holds.

## Normalized contract

- `ldw.shadow.v1` contains head/base/merge tree IDs and unique job records. Identity binds repository, PR, head/base/merge, resulting tree, workflow file/ID/blob and referenced pins, run, attempt, job ID, exact name and partition. Only allowlisted step names and fixed conclusions are emitted, plus times, skipped count, other failure flag, run artifact count and nullable proof. The clock comes from the observing host. The 24-hour v1 window applies.
- The native collector always sets proof to null. A future trusted producer would have to attest actual head or synthetic merge checkout and tree, executed workflow blob and pre-tolerance outcomes. The fictional adapter requires one unexpired job artifact per job, unique ID and exact run/attempt/job binding. File `job-<id>.json` contains the proof minus its artifact descriptor. Its raw byte digest, whole normalized row digest and independent v1 request digest are pinned separately in the test plan. Unexpected artifact counts hold.
- Only the offline fixture calls `verify_bundle`. The external verifier must supply an independently retrieved durable revision and canonical SHA-256 of [schema, repo, plan, profile manifest]. The plan binds job evidence, coverage and the complete v1 request including candidate, selected profiles, partitions, clock and approved dispositions. The verifier projects the job-to-check mapping, checks complete partition sets and validates v1 artifact bytes. The fixture models those independent inputs. It cannot authenticate an identity, establish trusted storage or verify that a digest was honestly issued. Never accept a candidate-supplied anchor or pass its clock through. A mismatched expectation, ambiguous observation or exception always holds.
- No live trusted producer, release decision, required check, automatic adoption or substitute workflow exists here. Review the producer and provenance design separately before considering trial collection. Revert the source addition to withdraw it.
