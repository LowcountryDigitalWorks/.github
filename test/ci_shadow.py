"""Offline transport doubles and a fictional, independently pinned v1 bundle."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import shadow as s
from ci_evidence import fixture, seal, write

NOW = s.timestamp("2026-12-30T12:00:00Z")
START, END = "2026-12-30T10:00:00Z", "2026-12-30T10:05:00Z"


class Shadow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.request, self.evidence = fixture(self.folder, "owner-console")
        self.repo = "fictional-ui"
        self.full = s.ORG + "/" + self.repo
        self.request["candidate"]["repo"] = self.full
        self.request["profiles"] = ["core"]
        self.request["extra"] = []
        self.request["expected"].clear()
        checks = self.evidence["checks"]
        for check in list(checks):
            if check not in ("secrets", "workflows"):
                del checks[check]
                continue
            checks[check].update(candidate=self.request["candidate"], run=10, attempt=2)
            steps = checks[check]["steps"].pop("main")
            checks[check]["steps"] = {"linux": steps, "windows": steps}
            self.request["expected"][check] = dict(run=10, attempt=2, parts=["linux", "windows"])
            seal(self.folder, self.request, self.evidence, check)

        self.specs = [dict(id=i, name="quality / " + p, partition=p, checkout="Checkout",
                           steps={"History and tree": ["secrets"], "Lint and audit": ["workflows"]})
                      for i, p in enumerate(("linux", "windows"), 1)]
        flow = dict(id=7, run=10, attempt=2, blob="e"*40, base_blob="e"*40, refs=[], jobs=self.specs)
        self.plan = dict(pr=5, repo_id=42, head="a"*40, base="b"*40, tree="c"*40, merge="d"*40,
                         flows={"ci.yml": flow}, profiles=["core"], extra=[],
                         request_digest=s.digest(self.request))
        self.responses = self.transport()
        self.snapshot = self.collect()
        self.native = copy.deepcopy(self.snapshot)
        for spec, row in zip(self.specs, self.snapshot["jobs"]):
            spec["expected_checkout"] = dict(kind="merge", sha="d"*40, tree="c"*40)
            row["artifact_count"] = 2
            payload = dict(identity=row["identity"], workflow="e"*40,
                           checkout=spec["expected_checkout"], outcomes=row["steps"])
            artifact_id = 100 + spec["id"]
            sha = write(self.folder / f"job-{artifact_id}.json", payload)
            spec["artifact"] = dict(id=artifact_id, run=10, attempt=2, job=spec["id"],
                                    expired=False, sha256=sha)
            row["proof"] = copy.deepcopy(dict(payload, artifact=spec["artifact"]))
            spec["receipt_digest"] = s.digest(row)
        self.anchor = self.pin()

    def pin(self):
        policy = s.read(s.HERE / "profiles.v1.json")[1]
        return dict(revision="9"*40, sha256=s.digest([s.VERSION, self.repo, self.plan, policy]))

    def transport(self):
        repo = dict(full_name=self.full, id=42)
        pair = dict(number=5, head=dict(sha="a"*40, repo=repo), base=dict(sha="b"*40, repo=repo))
        run = dict(id=10, workflow_id=7, run_attempt=2, path=".github/workflows/ci.yml",
                   repository=repo, head_repository=repo, pull_requests=[pair], reference=None,
                   head_sha="a"*40, event="pull_request", referenced_workflows=[], status="completed",
                   conclusion="success", run_started_at=START, updated_at=END)
        url = "actions/runs/10"
        jobs = []
        for spec in self.specs:
            steps = [dict(name=n, number=i, status="completed", conclusion="success",
                          started_at=START, completed_at=END)
                     for i, n in enumerate(["Checkout", *spec["steps"]], 1)]
            jobs.append(dict(id=spec["id"], run_attempt=2, run_id=10, status="completed",
                             name=spec["name"], head_sha="a"*40, started_at=START, completed_at=END,
                             run_url=f"https://api.github.com/repos/{self.full}/{url}",
                             conclusion="success", steps=steps))
        result = {"pulls/5": dict(pair, state="open", merge_commit_sha="d"*40),
                  url: run, url + "/attempts/2/jobs?per_page=30": dict(total_count=2, jobs=jobs),
                  url + "/artifacts?per_page=20": dict(total_count=0, artifacts=[]),
                  "actions/runs?event=pull_request&per_page=20&head_sha=" + "a"*40:
                      dict(total_count=1, workflow_runs=[dict(id=10, run_attempt=2)])}
        for sha in ("a"*40, "b"*40, "d"*40):
            result["git/commits/" + sha] = dict(sha=sha, tree=dict(sha="c"*40),
                                                parents=[dict(sha="b"*40), dict(sha="a"*40)])
            result["contents/.github/workflows?ref=" + sha] = [dict(name="ci.yml", sha="e"*40, type="file")]
        return result

    def collect(self):
        return s.observe(self.repo, self.plan, NOW, lambda repo, path: self.responses[path])

    def verify(self):
        s.verify_bundle(self.repo, self.plan, self.snapshot, NOW, self.anchor,
                        self.request, self.evidence, self.folder)

    def test_fictional_bridge_and_artifact_bytes(self):
        self.verify()
        (self.folder / "secrets.json").write_bytes(b"{}")
        self.assertRaises(ValueError, self.verify)

    def test_api_alone_is_never_sufficient(self):
        report = s.assess(self.repo, self.plan, self.native, NOW)
        self.assertEqual(report["result"], "HOLD")
        for reason in ("untrusted-expectation", "checkout-unknown", "outcomes-unknown", "missing-artifact"):
            self.assertIn(reason, report["holds"])

    def test_missing_job_artifact(self):
        (self.folder / "job-101.json").unlink()
        self.assertRaises(ValueError, self.verify)

    def test_candidate_cannot_supply_new_expectations(self):
        self.plan["flows"]["ci.yml"]["jobs"][0]["steps"]["History and tree"] = ["tests"]
        self.assertRaises(ValueError, self.verify)

    def test_executed_step_without_known_raw_outcome(self):
        job = self.responses["actions/runs/10/attempts/2/jobs?per_page=30"]["jobs"][0]
        job["steps"][1]["conclusion"] = "skipped"
        report = s.assess(self.repo, self.plan, self.collect(), NOW)
        self.assertIn("incomplete-steps", report["holds"])
        self.assertIn("outcomes-unknown", report["holds"])

    def test_api_identity_pagination_and_conflicts(self):
        original = copy.deepcopy(self.responses)
        for path, key, value in [
            ("actions/runs/10", "head_sha", "f"*40), ("actions/runs/10", "id", 40),
            ("actions/runs/10", "run_attempt", 3), ("actions/runs/10", "workflow_id", 8),
            ("actions/runs/10", "repository", dict(id=42, full_name="fiction/wrong")),
            ("actions/runs/10", "path", "altered"), ("pulls/5", "merge_commit_sha", "f"*40),
            ("actions/runs/10/attempts/2/jobs?per_page=30", "total_count", 31),
            ("actions/runs/10/artifacts?per_page=20", "total_count", 2)
        ]:
            with self.subTest(field=key):
                self.responses = copy.deepcopy(original)
                self.responses[path][key] = value
                self.assertRaises(ValueError, self.collect)
        self.responses = original
        steps = original["actions/runs/10/attempts/2/jobs?per_page=30"]["jobs"][0]["steps"]
        steps.append(dict(steps[0], conclusion="failure"))
        self.assertRaises(ValueError, self.collect)

    def test_untrusted_and_nondurable(self):
        good = self.anchor
        for anchor in (None, {}, dict(good, revision="main"), dict(good, sha256="f"*64)):
            self.anchor = anchor
            self.assertRaises(ValueError, self.verify)
        self.anchor = good
        self.request["approvals"] = {"osv": {}}
        self.assertRaises(ValueError, self.verify)

    def test_wrong_job_partition_or_duplicate(self):
        original = copy.deepcopy(self.snapshot)
        for key in ("repo", "head", "base", "merge", "tree", "job", "partition", "attempt", "run", "blob"):
            self.snapshot = copy.deepcopy(original)
            self.snapshot["jobs"][0]["identity"][key] = "wrong"
            self.assertRaises(ValueError, self.verify)
        self.snapshot = copy.deepcopy(original)
        self.snapshot["jobs"].pop()
        self.assertRaises(ValueError, self.verify)
        self.snapshot = original
        self.snapshot["jobs"].append(self.snapshot["jobs"][0])
        self.assertRaises(ValueError, self.verify)

    def test_negative_even_when_receipt_digest_matches(self):
        original = copy.deepcopy(self.snapshot)
        for path, value in [
            ("conclusion", "cancelled"), ("other_failure", True), ("steps/Checkout", "skipped"),
            ("started", "2026-12-28T00:00:00Z"), ("finished", "2027-01-01T00:00:00Z"),
            ("artifact_count", 3), ("artifact_count", 0), ("proof", None),
            ("proof/checkout", None), ("proof/checkout/sha", "a"*40),
            ("proof/outcomes/History and tree", "failure"), ("proof/artifact/expired", True),
            ("proof/artifact/job", 2), ("proof/artifact/run", 11), ("proof/artifact/attempt", 3),
            ("proof/artifact/sha256", "0"*64), ("proof/workflow", "b"*40)
        ]:
            with self.subTest(path=path):
                self.snapshot = copy.deepcopy(original)
                row = self.snapshot["jobs"][0]
                obj = row
                *prefix, key = path.split("/")
                for p in prefix:
                    obj = obj[p]
                obj[key] = value
                self.specs[0]["receipt_digest"] = s.digest(row)
                self.anchor = self.pin()
                self.assertRaises(ValueError, self.verify)


if __name__ == "__main__":
    unittest.main()
