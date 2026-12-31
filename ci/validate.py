"""Offline consistency check for trusted expectations and sanitized CI receipts."""
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "ldw.ci.v1"


class Rejection(ValueError):
    pass


def require(condition, reason="invalid"):
    if not condition:
        raise Rejection(reason)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def read(path):
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    require(len(raw) <= 1_048_576)
    return raw, json.loads(raw.decode("utf8"), object_pairs_hook=unique)


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()))


def names(items):
    require(type(items) is list and all(type(i) is str for i in items))
    require(len(set(items)) == len(items))
    return set(items)


def timestamp(value):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value))
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def same(a, b):
    # JSON true, 1 and 1.0 must remain distinct.
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(b, sort_keys=True, allow_nan=False)


def policy(request):
    _, manifest = read(Path(__file__).with_name("profiles.v1.json"))
    fields(request, "version candidate profiles extra as_of expected approvals")
    require(request["version"] == manifest["version"] == VERSION)
    candidate = request["candidate"]
    fields(candidate, "repo head base tree")
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", candidate["repo"], re.ASCII))
    for key in ("base", "head", "tree"):
        require(re.fullmatch("[0-9a-f]{40}", candidate[key]) and int(candidate[key], 16))
    profiles = names(request["profiles"])
    require("core" in profiles)
    required = names(request["extra"])
    for profile in profiles:
        checks = names(manifest["profiles"][profile])
        require(checks)
        required |= checks
    require(type(request["expected"]) is dict and required == request["expected"].keys())
    require(type(request["approvals"]) is dict and request["approvals"].keys() <= required & {"osv"})
    require(all(type(a) is dict for a in request["approvals"].values()))
    for check in required:
        require(re.fullmatch("[a-z-]+", check) and names(manifest["steps"][check]))
        ref = request["expected"][check]
        fields(ref, "run attempt sha256 parts")
        for key in ("run", "attempt"):
            require(type(ref[key]) is int and ref[key] > 0)
        require(re.fullmatch("[0-9a-f]{64}", ref["sha256"]))
        require(names(ref["parts"]) and all(re.fullmatch(r"[a-z0-9-]+", p) for p in ref["parts"]))
    return manifest


def check_exception(approval, observed, candidate, finished, now):
    require(same(approval, observed), "exception-mismatch")
    if approval is None:
        return
    fields(approval, "candidate check reference approved_at expires_at")
    require(approval["candidate"] == candidate and approval["check"] == "osv", "exception-scope")
    require(re.fullmatch("[0-9a-f]{64}", approval["reference"]) and int(approval["reference"], 16),
            "exception-scope")
    require(timestamp(approval["approved_at"]) <= finished and now < timestamp(approval["expires_at"]),
            "exception-stale")


def verify(check, row, request, manifest, directory, now):
    ref = request["expected"][check]
    fields(row, "candidate run attempt status conclusion executed started finished steps exception")
    require(same(row["candidate"], request["candidate"]), "candidate-mismatch")
    require(all(same(row[k], ref[k]) for k in ("run", "attempt")), "run-mismatch")
    require(row["status"] == "completed", "incomplete")
    result = row["conclusion"]
    if result in ("skipped", "cancelled", "failure", "timed_out"):
        raise Rejection(result)
    require(result == "success" and row["executed"] is True, "unproven")
    started, finished = timestamp(row["started"]), timestamp(row["finished"])
    require(now - timedelta(hours=manifest["max_age_hours"]) <= started <= finished <= now, "stale")
    expected_steps = {part: {step: "success" for step in manifest["steps"][check]}
                      for part in ref["parts"]}
    require(same(row["steps"], expected_steps), "partial-or-failed-steps")
    check_exception(request["approvals"].get(check), row["exception"], row["candidate"], finished, now)
    path = directory / (check + ".json")
    require(path.is_file() and not path.is_symlink(), "missing-artifact")
    raw, artifact = read(path)
    require(hashlib.sha256(raw).hexdigest() == ref["sha256"], "digest-mismatch")
    require(same(artifact, {"version": VERSION, "check": check, "receipt": row}), "artifact-mismatch")


def validate(request, evidence, directory):
    manifest = policy(request)
    now = timestamp(request["as_of"])
    fields(evidence, "version checks")
    require(evidence["version"] == VERSION and type(evidence["checks"]) is dict)
    rows = evidence["checks"]
    require(rows.keys() <= request["expected"].keys())
    errors = {}
    for check in sorted(request["expected"]):
        if check not in rows:
            errors[check] = "missing"
            continue
        try:
            verify(check, rows[check], request, manifest, directory, now)
        except ValueError as error:
            # Never echo exception text from parsers, file paths, logs or input.
            errors[check] = str(error) if type(error) is Rejection else "invalid"
    return errors


def main(args):
    try:
        require(len(args) == 3)
        request, evidence, directory = map(Path, args)
        errors = validate(read(request)[1], read(evidence)[1], directory)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        errors = {"input": "invalid"}
    print(json.dumps({"result": "BLOCK" if errors else "PASS", "errors": errors}, sort_keys=True))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
