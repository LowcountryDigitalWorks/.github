"""Bounded metadata-only shadow. A native read can never authorize PASS."""
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

from validate import fields, read, require, same, timestamp, unique, validate

ORG = "LowcountryDigitalWorks"
PILOTS = ("owner-console", "gas-engine", "blood-lab")
HERE = Path(__file__).resolve().parent
VERSION = "ldw.shadow.v1"


def get(repo, suffix):
    require(repo in PILOTS)
    data = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "--method", "GET",
         f"repos/{ORG}/{repo}/{suffix}"], timeout=25, stderr=subprocess.DEVNULL)
    require(len(data) <= 4_194_304)
    return json.loads(data, object_pairs_hook=unique)


def indexed(rows, key):
    require(type(rows) is list)
    return unique([(r[key], r) for r in rows])


def page(data, name, maximum):
    rows = data[name]
    require(type(rows) is list and len(rows) == data["total_count"] <= maximum)
    return indexed(rows, "id")


def fresh(start, end, now):
    return now - timedelta(hours=24) <= timestamp(start) <= timestamp(end) <= now


def safe_time(value):
    if value is not None:
        timestamp(value)
    return value


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def expected_jobs(repo, plan):
    result = []
    for file, flow in plan["flows"].items():
        for job in flow["jobs"]:
            result.append(dict(repo=ORG + "/" + repo, pr=plan["pr"], head=plan["head"],
                               base=plan["base"], merge=plan["merge"], tree=plan["tree"],
                               workflow=file, workflow_id=flow["id"], blob=flow["blob"],
                               refs=flow["refs"], run=flow["run"], attempt=flow["attempt"],
                               job=job["id"], name=job["name"], partition=job["partition"]))
    return indexed(result, "job")


def inspect_steps(job, spec, now):
    """Only allowlisted names and enumerated results can leave the collector."""
    steps = job["steps"] if job["steps"] is not None else []
    by_name = indexed(steps, "name")
    indexed(steps, "number")
    report = {}
    for name in [spec["checkout"], *spec["steps"]]:
        step = by_name.get(name)
        status = "missing"
        if step:
            result = step["conclusion"]
            status = result if result in ("success", "failure", "cancelled", "skipped") else "unknown"
            if step["status"] != "completed":
                status = "incomplete"
            elif status == "success" and not fresh(step["started_at"], step["completed_at"], now):
                status = "stale"
        report[name] = status
    return report


def observe(repo, plan, now, fetch=get):
    """Bind API records before projection. Missing context or pagination is a hold."""
    api = lambda path: fetch(repo, path)
    ids = expected_jobs(repo, plan)
    pr = api(f"pulls/{plan['pr']}")
    require(pr["state"] == "open" and pr["number"] == plan["pr"])
    for side in ("base", "head"):
        require(pr[side]["repo"]["full_name"] == ORG + "/" + repo and
                pr[side]["repo"]["id"] == plan["repo_id"] and pr[side]["sha"] == plan[side])
    require(pr["merge_commit_sha"] == plan["merge"])
    trees, blobs = {}, {}
    for side in ("head", "base", "merge"):
        sha = plan[side]
        commit = api("git/commits/" + sha)
        require(commit["sha"] == sha)
        trees[side] = commit["tree"]["sha"]
        require(re.fullmatch("[a-f0-9]{40}", trees[side]))
        if side == "merge":
            require(trees[side] == plan["tree"] and
                    [p["sha"] for p in commit["parents"]] == [plan["base"], plan["head"]])
        files = api("contents/.github/workflows?ref=" + sha)
        blobs[side] = {f["name"]: f["sha"] for f in files if f["type"] == "file"}
        require(set(blobs[side]) == set(plan["flows"]))
    query = "actions/runs?event=pull_request&per_page=20&head_sha=" + plan["head"]
    runs = page(api(query), "workflow_runs", 20)
    require(set(runs) == {f["run"] for f in plan["flows"].values()})
    records = []
    for file, flow in plan["flows"].items():
        require(blobs["base"][file] == flow["base_blob"] and
                blobs["head"][file] == blobs["merge"][file] == flow["blob"])
        url = f"actions/runs/{flow['run']}"
        run = api(url)
        require(run["id"] == flow["run"] and run["workflow_id"] == flow["id"])
        require(run["run_attempt"] == runs[run["id"]]["run_attempt"] == flow["attempt"])
        require(run["event"] == "pull_request" and run["path"] == ".github/workflows/" + file)
        require(run["repository"]["full_name"] == ORG + "/" + repo and
                run["repository"]["id"] == run["head_repository"]["id"] == plan["repo_id"])
        link, = run["pull_requests"]
        require(link["number"] == plan["pr"] and run["head_sha"] == plan["head"])
        require(all(link[k]["sha"] == plan[k] and link[k]["repo"]["id"] == plan["repo_id"]
                    for k in ("head", "base")))
        refs = {f"{ORG}/.github/.github/workflows/{name}@{ref['revision']}": ref["revision"]
                for name, ref in indexed(flow["refs"], "file").items()}
        require({k: v["sha"] for k, v in indexed(run["referenced_workflows"], "path").items()} == refs)
        jobs = page(api(url + f"/attempts/{flow['attempt']}/jobs?per_page=30"), "jobs", 30)
        require(set(jobs) == set(indexed(flow["jobs"], "id")))
        artifacts = page(api(url + "/artifacts?per_page=20"), "artifacts", 20)
        for spec in flow["jobs"]:
            job = jobs[spec["id"]]
            require(job["name"] == spec["name"] and job["run_id"] == run["id"] and
                    job["run_attempt"] == flow["attempt"] and job["head_sha"] == plan["head"])
            require(job["run_url"] == f"https://api.github.com/repos/{ORG}/{repo}/{url}")
            status = job["conclusion"]
            if status not in ("success", "skipped", "cancelled", "failure", "timed_out"):
                status = "unknown"
            if run["status"] != "completed" or job["status"] != "completed":
                status = "incomplete"
            elif run["conclusion"] != "success" and status == "success":
                status = "run-not-successful"
            elif status == "success" and not (
                    fresh(run["run_started_at"], run["updated_at"], now)
                    and fresh(job["started_at"], job["completed_at"], now)):
                status = "stale"
            records.append(dict(identity=ids[job["id"]], conclusion=status,
                                started=safe_time(job["started_at"]), finished=safe_time(job["completed_at"]),
                                steps=inspect_steps(job, spec, now),
                                skipped=sum(s["conclusion"] == "skipped" for s in (job["steps"] or [])),
                                other_failure=any(s["conclusion"] not in ("success", "skipped")
                                                  for s in (job["steps"] or [])),
                                artifact_count=len(artifacts), proof=None))
    require(indexed([r["identity"] for r in records], "job") == ids)
    return dict(version=VERSION, trees=trees, jobs=records)


def assess(repo, plan, snapshot, now, *, anchor=None):
    """The anchor is an independent durable policy digest, never an API field."""
    fields(snapshot, "version trees jobs")
    require(snapshot["version"] == VERSION and snapshot["trees"]["merge"] == plan["tree"])
    fields(snapshot["trees"], "base head merge")
    require(all(re.fullmatch("[0-9a-f]{40}", t) and int(t, 16) for t in snapshot["trees"].values()))
    policy = read(HERE / "profiles.v1.json")[1]
    required = set(plan["extra"])
    require("core" in plan["profiles"])
    for profile in plan["profiles"]:
        required.update(policy["profiles"][profile])
    expected = expected_jobs(repo, plan)
    rows = unique([(r["identity"]["job"], r) for r in snapshot["jobs"]])
    require(rows.keys() == expected.keys() and expected)
    mapped, reasons = set(), set()
    if (not isinstance(anchor, dict) or set(anchor) != {"revision", "sha256"} or
            not re.fullmatch("[0-9a-f]{40}", anchor["revision"]) or not int(anchor["revision"], 16)
            or anchor["sha256"] != digest([VERSION, repo, plan, policy])):
        reasons.add("untrusted-expectation")
    artifact_ids = set()
    for flow in plan["flows"].values():
        for spec in flow["jobs"]:
            ident = expected[spec["id"]]
            row = rows[spec["id"]]
            fields(row, "identity conclusion started finished steps skipped other_failure artifact_count proof")
            require(same(row["identity"], ident))
            require(spec["steps"] and spec["checkout"] not in spec["steps"])
            for names in spec["steps"].values():
                mapped.update(names)
            if row["conclusion"] != "success" or row["other_failure"] is not False:
                reasons.add("job-not-successful")
            elif not fresh(row["started"], row["finished"], now):
                reasons.add("stale-or-future")
            steps = {name: "success" for name in [spec["checkout"], *spec["steps"]]}
            if not same(steps, row["steps"]):
                reasons.add("incomplete-steps")
            proof = row["proof"]
            if type(row["artifact_count"]) is not int or row["artifact_count"] < 1:
                reasons.add("missing-artifact")
            elif row["artifact_count"] != len(flow["jobs"]):
                reasons.add("ambiguous-artifact")
            if proof is None:
                reasons.update(("checkout-unknown", "outcomes-unknown", "workflow-execution-unknown",
                                "artifact-provenance-unknown"))
                continue
            verify_proof(proof, spec, row, steps, artifact_ids, snapshot["trees"])
    require(mapped <= required)
    if required - mapped:
        reasons.add("unmapped-checks")
    return {"result": "HOLD" if reasons else "CONSISTENT", "holds": sorted(reasons),
            "unmapped": sorted(required - mapped)}


def verify_proof(proof, spec, row, steps, seen, trees):
    """Fictional trusted sidecar only. REST never synthesizes these assertions."""
    fields(proof, "identity checkout workflow outcomes artifact")
    ident = row["identity"]
    require(same(proof["identity"], ident))
    require(proof["workflow"] == ident["blob"])
    checkout = spec["expected_checkout"]
    fields(checkout, "kind sha tree")
    require(checkout["kind"] in ("merge", "head") and checkout["sha"] == ident[checkout["kind"]])
    require(checkout["tree"] == trees[checkout["kind"]] == ident["tree"]
            and same(proof["checkout"], checkout))
    require(same(proof["outcomes"], steps))
    artifact = proof["artifact"]
    fields(artifact, "id run attempt job expired sha256")
    require(type(artifact["id"]) is int and artifact["id"] > 0 and artifact["id"] not in seen)
    seen.add(artifact["id"])
    require(artifact["expired"] is False and same(artifact, spec["artifact"]))
    require(all(same(artifact[k], ident[k]) for k in ("run", "attempt", "job")))
    require(re.fullmatch("[a-f0-9]{64}", artifact["sha256"]) and int(artifact["sha256"], 16))
    require(spec["receipt_digest"] == digest(row))


def verify_bundle(repo, plan, snapshot, now, anchor, request, evidence, directory):
    """Offline bridge to v1. No native record supplies the external trust anchor."""
    require(assess(repo, plan, snapshot, now, anchor=anchor)["result"] == "CONSISTENT")
    require(plan["request_digest"] == digest(request) and timestamp(request["as_of"]) == now)
    require(request["candidate"] == dict(repo=ORG + "/" + repo, head=plan["head"],
                                         base=plan["base"], tree=plan["tree"]))
    require(request["profiles"] == plan["profiles"] and request["extra"] == plan["extra"])
    for row in snapshot["jobs"]:
        proof = row["proof"]
        artifact = proof["artifact"]
        path = directory / f"job-{artifact['id']}.json"
        require(path.is_file() and not path.is_symlink())
        raw, payload = read(path)
        require(hashlib.sha256(raw).hexdigest() == artifact["sha256"])
        require(same(payload, {k: v for k, v in proof.items() if k != "artifact"}))
    partitions = {}
    for flow in plan["flows"].values():
        for spec in flow["jobs"]:
            for check in {c for checks in spec["steps"].values() for c in checks}:
                expected = request["expected"][check]
                require((expected["run"], expected["attempt"]) == (flow["run"], flow["attempt"]))
                parts = partitions.setdefault(check, set())
                require(spec["partition"] not in parts)
                parts.add(spec["partition"])
    require(partitions == {k: set(v["parts"]) for k, v in request["expected"].items()})
    require(not validate(request, evidence, directory))


def main():
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    plans = read(HERE / "pilots.v1.json")[1]
    reports = {}
    for repo in PILOTS:
        try:
            snapshot = observe(repo, plans[repo], now)
            assessment = assess(repo, plans[repo], snapshot, now)
            reports[repo] = dict(**assessment, snapshot=snapshot)
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, OverflowError):
            reports[repo] = {"result": "HOLD", "holds": ["unavailable-or-mismatched"]}
    print(json.dumps(dict(as_of=now.isoformat() + "Z", pilots=reports), sort_keys=True, indent=2))
    return 1  # Native metadata alone cannot satisfy the evidence contract.


if __name__ == "__main__":
    sys.exit(main())
