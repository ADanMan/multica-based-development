from pathlib import Path
import json
import tempfile
import unittest

from mbd.evidence import run_check, EvidenceError
from tests.test_git_state import git


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "csv"
        git(self.root, "init", "csv")
        (self.repo / "test_csv.py").write_text(
            'import unittest\nfrom pathlib import Path\nclass T(unittest.TestCase):\n'
            '    def test_pass(self): self.assertEqual(1, 1)\n'
            '    def test_fail(self): self.fail("fixture")\n'
            '    @unittest.skip("fixture")\n    def test_skip(self): pass\n'
            '    def test_mutate(self): Path("side-effect").touch()\n')
        git(self.repo, "add", "test_csv.py")
        git(self.repo, "-c", "user.name=Pilot", "-c", "user.email=pilot@example.test",
            "-c", "commit.gpgsign=false", "commit", "-m", "fixture")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        self.policy = self.root / "checks.json"
        checks = {name: {"criterion":"CSV-01", "unittest":f"test_csv.T.test_{name}"}
                  for name in ("pass","skip","fail","missing","mutate")}
        self.policy.write_text(json.dumps({"checkout":str(self.repo.resolve()), "checks":checks}))

    def run_case(self, check="pass", sha=None):
        return run_check(check, self.repo, sha or self.sha, self.policy)

    def test_pass_fail_skip_and_missing(self):
        self.assertTrue(self.run_case()["accepted"])
        for check, expected in (("fail", "failed"), ("skip", "skipped"), ("missing", "unknown")):
            with self.subTest(check=check):
                result = self.run_case(check)
                self.assertFalse(result["accepted"])
                self.assertEqual(result["outcome"], expected)

    def test_wrong_version_and_dirty_tree(self):
        wrong = self.run_case(sha="0"*40)
        self.assertFalse(wrong["executed"])
        (self.repo / "untracked").touch()
        dirty = self.run_case()
        self.assertFalse(dirty["accepted"])
        self.assertIn("dirty_checkout", dirty["blockers"])

    def test_run_mutates_tree(self):
        result = self.run_case("mutate")
        self.assertFalse(result["accepted"])
        self.assertIn("dirty_checkout", result["blockers"])

    def test_policy_scope(self):
        with self.assertRaisesRegex(EvidenceError, "unknown_check"):
            self.run_case("arbitrary")
        with self.assertRaisesRegex(EvidenceError, "checkout_mismatch"):
            run_check("pass", self.root / "other", self.sha, self.policy)

    def test_report_stored_against_current_checkpoint(self):
        from unittest.mock import Mock
        from mbd.evidence import verify_checkpoint
        from mbd.multica import ReadError
        api = Mock()
        api.read_task.return_value = {"id":"task"}
        api.append_record.side_effect = lambda issue, body, key: {"issue_id":issue, "content":body,
            "revision":1, "parent_id":None, "id":"00000000-0000-4000-8000-000000000002"}
        points = Mock()
        latest = {"checkpoint_id":"checkpoint", "plan_id":"plan", "checkpoint":{
            "git_state":{"commit":self.sha}, "evidence":[{"criterion":"CSV-01"}], "step":"s"}}
        points.latest.return_value = latest
        points.plans.read.return_value = {"plan":{"steps":[{"id":"s","criteria":["CSV-02"]}]}}
        result = verify_checkpoint(api, points, "pass", self.repo, self.policy)
        self.assertTrue(result["report"]["accepted"])
        args = api.append_record.call_args.args
        self.assertEqual(json.loads(args[1])["checkpoint_id"], "checkpoint")
        points.latest.side_effect = [latest, dict(latest, checkpoint_id="changed")]
        api.append_record.reset_mock()
        with self.assertRaisesRegex(ReadError, "stale_checkpoint"):
            verify_checkpoint(api, points, "pass", self.repo, self.policy)
        api.append_record.assert_not_called()
