from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from io import StringIO
import json
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from mbd import cli
from tests.test_contract import fixture
from tests.test_multica import BINDING, DOC, ISSUE


class ReportTests(unittest.TestCase):
    def row(self, body):
        return dict(id=str(uuid4()), issue_id=ISSUE["id"], parent_id=None,
                    revision=1, content=json.dumps(body))

    def setUp(self):
        self.api = Mock(spec=["read_task", "read_record", "read_roots", "binding"])
        self.api.binding = BINDING
        self.api.read_task.return_value = ISSUE
        point = fixture()["checkpoint"]
        self.commit = point["git_state"]["commit"]
        point.update(binding=asdict(BINDING), operation_id=str(uuid4()), attempt_id=str(uuid4()),
                     design_ref=dict(id=DOC, revision=1), previous_id=None,
                     evidence=[dict(criterion="extra", check="sender", source="local",
                                    outcome="passed", commit=self.commit)])
        step = dict(id=point["step"], criteria=["first", "second", "first"], result="done", check="test")
        plan = self.row(dict(kind="mbd.plan", schema_version=1, status="draft",
                             binding=dict(asdict(BINDING), issue=ISSUE["id"]), operation_id=str(uuid4()),
                             design=dict(point["design_ref"], sha256="a"*64),
                             plan=dict(objective="demo", constraints=[], steps=[
                                 step, dict(step, id="other", criteria=["unrelated"])])))
        self.api.read_record.return_value = plan
        checkpoint = self.row(dict(kind="mbd.checkpoint", plan_id=plan["id"], checkpoint=point))
        self.rows = [checkpoint]
        self.api.read_roots.return_value = self.rows
        self.record = dict(kind="mbd.verification", schema_version=1, issue_id=ISSUE["id"],
                           checkpoint_id=checkpoint["id"], plan_id=plan["id"])
        self.result = dict(criterion="first", check="demo", test="tests.Demo.test_one",
                           commit=self.commit, expected_commit=self.commit, executed=True,
                           accepted=True, outcome="passed", exit_code=0, blockers=[])

    def receipt(self, **changes):
        return self.row(dict(self.record, report=dict(self.result, **changes)))

    def render(self, status=0):
        env = {"MBD_" + k.upper(): v for k, v in asdict(BINDING).items()}
        out, err = StringIO(), StringIO()
        with patch.dict("os.environ", dict(env, MBD_PROFILE="demo"), clear=True), \
                patch("mbd.report.MulticaReader", return_value=self.api) as reader, \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.main(["--issue", BINDING.issue, "report"]), status, err.getvalue())
        reader.assert_called_once_with("demo", BINDING)
        if status:
            self.assertEqual(out.getvalue(), "")
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def test_read_only_markdown(self):
        self.rows.extend([self.receipt(), self.receipt(),
                          self.receipt(criterion="second", accepted=False, outcome="failed", exit_code=1)])
        output = self.render()
        self.assertIn(self.commit[:12], output)
        self.assertNotIn(self.commit, output)
        self.assertEqual(output.count("| first | passed |"), 1)
        self.assertIn("| second | failed |", output)
        self.assertIn("| extra | open | passed |", output)
        self.assertNotIn("unrelated", output)
        self.assertIn("informational", output.lower())

    def test_ignore_unrelated_edited_and_stale(self):
        row = self.receipt()
        self.rows.extend([dict(row, revision=2), dict(row, revision=True), dict(row, parent_id="reply"),
                          dict(row, issue_id="other"), dict(row, content="plain text"),
                          self.receipt(commit="f"*40), self.receipt(expected_commit="f"*40),
                          self.receipt(criterion="unrelated")])
        for field in ("issue_id", "plan_id", "checkpoint_id", "kind"):
            self.rows.append(self.row(dict(self.record, report=self.result, **{field: "other"})))
        output = self.render()
        self.assertIn("| first | open |", output)
        self.assertNotIn("unrelated", output)

    def test_conflicts_are_order_independent(self):
        self.rows.extend([self.receipt(), self.receipt(accepted=False, outcome="skipped", exit_code=1)])
        output = self.render()
        self.assertIn("| first | conflict |", output)
        self.rows.reverse()
        self.assertEqual(self.render(), output)

    def test_inconsistent_passes(self):
        for change in (dict(executed=1), dict(accepted=1), dict(accepted=False),
                       dict(blockers=["dirty"]), dict(exit_code=False), dict(exit_code=1),
                       dict(outcome=[]), dict(test=None)):
            with self.subTest(change=change):
                self.rows[1:] = [self.receipt(**change)]
                self.assertIn("| first | invalid |", self.render())

    def test_missing_checkpoint(self):
        self.rows.clear()
        self.assertIn("missing_checkpoint", self.render(1))

    def test_ambiguous_and_malformed_records(self):
        row = self.receipt()
        duplicate = row["content"].replace('"accepted": true', '"accepted": false, "accepted": true')
        self.rows.extend([dict(row, content=duplicate), self.row(dict(self.record, report=[])),
                          self.receipt(criterion=[]), self.row(dict(self.record, schema_version=True,
                                                                   report=self.result))])
        self.assertIn("| first | open |", self.render())

    def test_blocked_and_timed_out_checks(self):
        self.rows.extend([self.receipt(accepted=False, blockers=["dirty"]),
                          self.receipt(criterion="second", accepted=False, outcome="unknown",
                                       exit_code=None, blockers=["test_timeout"])])
        output = self.render()
        self.assertIn("| first | blocked |", output)
        self.assertIn("| second | unknown |", output)

    def test_new_checkpoint_supersedes_receipts(self):
        previous = self.rows[0]
        body = json.loads(previous["content"])
        body["checkpoint"].update(previous_id=previous["id"], operation_id=str(uuid4()))
        self.rows.insert(0, self.row(body))
        self.rows.append(self.receipt())
        self.assertIn("| first | open |", self.render())

    def test_checkpoint_changed_during_read(self):
        previous = self.rows[0]
        body = json.loads(previous["content"])
        body["checkpoint"].update(previous_id=previous["id"], operation_id=str(uuid4()))
        changed = [previous, self.row(body)]
        self.api.read_roots.side_effect = [self.rows, self.rows, changed]
        self.assertIn("stale_checkpoint", self.render(status=1))

    def test_share_and_confirm(self):
        from mbd.report import share
        def append(issue, body, key):
            self.assertEqual(issue, ISSUE["id"])
            self.assertTrue(key.startswith("mbd-report-"))
            self.assertIn("Verification report", body)
            return dict(self.row({}), content=body)

        self.api.mock_add_spec(["read_task", "read_record", "read_roots", "binding", "append_record"])
        self.api.append_record.side_effect = append
        read = self.api.read_record.return_value
        self.api.read_record.side_effect = lambda issue, key: (
            read if key == read["id"] else dict(self.row({}), id=key, content=self.api.append_record.call_args.args[1]))
        share(self.api)
        share(self.api)
        a, b = self.api.append_record.call_args_list
        self.assertEqual(a, b)

    def test_share_rejects_mismatched_readback(self):
        from mbd.report import share, ReadError
        self.api.mock_add_spec(["read_task", "read_record", "read_roots", "binding", "append_record"])
        self.api.append_record.side_effect = lambda issue, body, key: dict(self.row({}), content=body)
        with self.assertRaisesRegex(ReadError, "conflict"):
            share(self.api)

    def test_share_uncertain_write_never_claims_success(self):
        from mbd.report import ReadError, share
        self.api.mock_add_spec(["read_task", "read_record", "read_roots", "binding", "append_record"])
        self.api.append_record.side_effect = ReadError("timeout")
        with self.assertRaisesRegex(ReadError, "unknown_outcome"):
            share(self.api)
        self.api.append_record.assert_called_once()
