"""Fictional normalized records. Never fetch CI logs or execute caller code."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "ci" / "validate.py"
PILOTS = json.loads((HERE / "fixtures" / "ci-pilots.json").read_text())
VERSION = "ldw.ci.v1"


def write(path, obj):
    raw = json.dumps(obj, sort_keys=True).encode("utf8")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def seal(folder, request, evidence, check):
    artifact = {"version": VERSION, "check": check, "receipt": evidence["checks"][check]}
    request["expected"][check]["sha256"] = write(folder / (check + ".json"), artifact)


def fixture(folder, pilot):
    spec = PILOTS[pilot]
    candidate = {"repo": "fiction/" + pilot, "head": "a"*40, "base": "b"*40, "tree": "c"*40}
    request = dict(version=VERSION, candidate=candidate, profiles=spec["profiles"].copy(),
                   extra=spec["extra"], as_of="2026-12-30T12:00:00Z", expected={}, approvals={})
    evidence = dict(version=VERSION, checks={})
    for run, (check, steps) in enumerate(spec["checks"].items(), 10):
        parts = spec.get("parts", {}).get(check, ["main"])
        request["expected"][check] = dict(run=run, attempt=2, parts=parts)
        evidence["checks"][check] = dict(
            candidate=candidate.copy(), run=run, attempt=2, status="completed",
            conclusion="success", executed=True, started="2026-12-30T10:00:00Z",
            finished="2026-12-30T10:05:00Z", exception=None,
            steps={p: dict.fromkeys(steps, "success") for p in parts})
        seal(folder, request, evidence, check)
    return request, evidence


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.load("owner-console")

    def load(self, pilot):
        self.request, self.evidence = fixture(self.folder, pilot)
        self.rows = self.evidence["checks"]

    def assert_result(self, reason=None, raw=None):
        write(self.folder / "request", self.request)
        write(self.folder / "evidence", self.evidence)
        if raw is not None:
            (self.folder / "evidence").write_bytes(raw)
        p = subprocess.run([sys.executable, "-B", CLI, "request", "evidence", "."],
                           cwd=self.folder, capture_output=True, text=True, check=False)
        self.assertEqual(p.stderr, "")
        self.assertNotIn("DO_NOT_PRINT", p.stdout)
        self.assertEqual(p.returncode, int(reason is not None), p.stdout)
        report = json.loads(p.stdout)
        self.assertEqual(report["result"], "BLOCK" if reason else "PASS")
        self.assertEqual(list(report["errors"].values()), [reason] if reason else [])

    def test_clean_pilots(self):
        for pilot in PILOTS:
            with self.subTest(pilot=pilot):
                self.load(pilot)
                self.assert_result()

    def test_false_green_and_nonterminal(self):
        for reason, edit in [
            ("unproven", {"executed": False}), ("unproven", {"executed": 1}),
            ("incomplete", {"status": "queued"}), ("incomplete", {"status": "in_progress"}),
            ("stale", {"started": "2026-12-28T10:00:00Z"}),
            ("stale", {"finished": "2026-12-31T00:00:00Z"}),
            ("run-mismatch", {"attempt": 1}), ("run-mismatch", {"run": 999}),
            ("partial-or-failed-steps", {"steps": {"main": {"schema": "skipped", "contract-tests": "success"}}}),
            *((s, {"conclusion": s}) for s in ("skipped", "failure", "cancelled", "timed_out"))
        ]:
            with self.subTest(edit=edit):
                self.load("gas-engine")
                self.rows["contracts"].update(edit)
                seal(self.folder, self.request, self.evidence, "contracts")
                self.assert_result(reason)

    def test_candidate_identity(self):
        for key in self.request["candidate"]:
            self.load("owner-console")
            self.rows["secrets"]["candidate"][key] = "d"*40
            self.assert_result("candidate-mismatch")

    def test_missing(self):
        del self.rows["codeql"]
        self.assert_result("missing")

    def test_partial_module_coverage(self):
        self.load("blood-lab")
        del self.rows["differential"]["steps"]["ledger"]
        seal(self.folder, self.request, self.evidence, "differential")
        self.assert_result("partial-or-failed-steps")

    def test_artifact(self):
        path = self.folder / "tests.json"
        path.unlink()
        self.assert_result("missing-artifact")
        digest = write(path, {"receipt": "DO_NOT_PRINT"})
        self.assert_result("digest-mismatch")
        self.request["expected"]["tests"]["sha256"] = digest
        self.assert_result("artifact-mismatch")

    def test_approved_disposition_never_waives_execution(self):
        approval = dict(candidate=self.request["candidate"].copy(), check="osv", reference="d"*64,
                        approved_at="2026-12-29T11:00:00Z", expires_at="2026-12-31T00:00:00Z")
        row = self.rows["osv"]
        row["exception"] = approval
        seal(self.folder, self.request, self.evidence, "osv")
        self.assert_result("exception-mismatch")
        self.request["approvals"]["osv"] = approval
        self.assert_result()
        row["executed"] = False
        self.assert_result("unproven")
        row["executed"] = True
        approval["expires_at"] = self.request["as_of"]
        self.assert_result("exception-stale")
        approval["candidate"]["head"] = "e"*40
        self.assert_result("exception-scope")

    def test_no_policy_downgrade(self):
        self.request["profiles"].remove("core")
        self.assert_result("invalid")
        self.load("owner-console")
        del self.request["expected"]["secrets"], self.rows["secrets"]
        self.assert_result("invalid")
        self.load("owner-console")
        self.request["version"] = "ldw.ci.v2"
        self.assert_result("invalid")

    def test_closed_sanitized_input(self):
        self.rows["tests"]["log"] = "DO_NOT_PRINT"
        self.assert_result("invalid")
        self.assert_result("invalid", b'{"version":"DO_NOT_PRINT","version":"ldw.ci.v1","checks":{}}')
        self.assert_result("invalid", b"DO_NOT_PRINT")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in PILOTS:
        folder = Path(sys.argv[2])
        folder.mkdir()
        request, evidence = fixture(folder, sys.argv[1])
        write(folder / "request.json", request)
        write(folder / "evidence.json", evidence)
    else:
        unittest.main()
