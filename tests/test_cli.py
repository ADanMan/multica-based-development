from contextlib import chdir
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mbd import cli, pass_cli


class CLITests(unittest.TestCase):
    @patch.dict("os.environ", {}, clear=True)
    def test_task_arguments_reach_each_operation(self):
        for action, module, target in (("start", "session", "start"), ("context", "session", "context"),
                                       ("checkpoint", "checkpoint", "save"), ("handoff", "transfer", "handoff"),
                                       ("resume", "transfer", "resume")):
            with self.subTest(action=action), patch("mbd.cli." + module + ".main", return_value=7) as call:
                self.assertEqual(cli.main(["--profile", "pilot", action, "--help"]), 7)
                call.assert_called_once_with(["--profile", "pilot", target, "--help"])

    def test_planning_operations_available_in_budgeted_pass(self):
        for action, module, command in (
            ("write-design", "design", "write-design"),
            ("save-plan", "plan", "save"),
            ("read-plan", "plan", "read"),
        ):
            with self.subTest(action=action), patch("mbd.cli." + module + ".main", return_value=0) as run:
                self.assertIn(action, pass_cli.ACTIONS)
                with patch.dict("os.environ", {}, clear=True):
                    self.assertEqual(cli.main(["--issue", "TEST-8", action, "--help"]), 0)
                run.assert_called_once_with(["--issue", "TEST-8", command, "--help"])

    def test_design_write_budget_receipt(self):
        design = {"id": "D", "revision": 3, "sha256": "a" * 64}
        self.assertEqual(pass_cli.summarize(design, 0), {"outcome": "ok", "design": design})

    def test_budget_worker_uses_same_package_in_other_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            stale = Path(temp) / "mbd"
            stale.mkdir()
            (stale / "__init__.py").touch()
            (stale / "cli.py").write_text('print("stale checkout")')
            scope = ["--profile", "pilot", "--instance", "https://example.test",
                     "--workspace", "workspace", "--project", "project", "--issue", "TEST-8"]
            with chdir(temp):
                output, status = pass_cli._execute([*scope, "start", "--session-id", "invalid"], 5)
            self.assertEqual((output, status), ({"error": "invalid_session"}, 1))
