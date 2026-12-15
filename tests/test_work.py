import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from uuid import uuid4

from mbd import cli
from mbd.multica import MulticaReader, ReadError


class WorkTests(unittest.TestCase):
    def setUp(self):
        self.project = dict(id=str(uuid4()), workspace_id=str(uuid4()))
        self.task = dict(id=str(uuid4()), workspace_id=self.project["workspace_id"],
                         project_id=self.project["id"], identifier="TEST-8",
                         title="Check exports", description="Check the header")
        self.env = dict(MBD_PROFILE="demo", MBD_INSTANCE="https://example.test",
                        MBD_WORKSPACE=self.project["workspace_id"], MBD_PROJECT=self.project["id"],
                        MBD_ISSUE="OTHER-9")
        self.new = ["new", "--title", self.task["title"], "--goal", self.task["description"]]
        self.note = ["--issue", "TEST-8", "note", "--goal", "Проверить выгрузку",
                     "--decisions", "Preserve order", "--changes", "No edits",
                     "--checks", "Empty export failed", "--blockers", "Missing header",
                     "--next", "Move writeheader"]
        self.row = dict(id=str(uuid4()), issue_id=self.task["id"], revision=1, created_at="2026-01-01T00:00:00Z")
        self.calls = []
        self.rows = []

    def remote(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("project", "get"):
            return self.project
        if args[:2] == ("issue", "create"):
            return self.task
        if args[:2] == ("issue", "get"):
            return self.task
        if args[:3] == ("issue", "comment", "add"):
            self.rows.append(dict(self.row, content=args[5]))
            return self.rows[-1]
        if args[:3] == ("issue", "comment", "list"):
            return self.rows
        self.fail(args)

    def invoke(self, args, expected=0):
        out = io.StringIO()
        with patch.dict("os.environ", self.env, clear=True), redirect_stdout(out), redirect_stderr(out), \
                patch.object(MulticaReader, "_json", side_effect=self.remote):
            try:
                code = cli.main(args)
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, out.getvalue())
        return out.getvalue()

    def test_create_scoped_and_confirm(self):
        self.assertIn("TEST-8", self.invoke(self.new))
        self.assertEqual([x[:2] for x in self.calls], [("project","get"),("issue","create"),("issue","get")])
        self.assertIn(self.project["id"], self.calls[1])
        self.assertEqual(self.calls[2][2], "TEST-8")

    def test_wrong_project_before_create(self):
        self.project = dict(self.project, workspace_id=str(uuid4()))
        self.assertIn("scope_mismatch", self.invoke(self.new, 1))
        self.assertEqual(len(self.calls), 1)

    def test_no_blind_retry(self):
        original = self.remote
        def fail(*args, **kwargs):
            result = original(*args, **kwargs)
            if args[1] == "create":
                raise ReadError("timeout")
            return result
        self.remote = fail
        self.assertIn("unknown_outcome", self.invoke(self.new, 1))
        self.assertEqual(len(self.calls), 2)

    def test_wrong_saved_description(self):
        self.task["description"] = "Unexpected"
        self.assertIn("conflict", self.invoke(self.new, 1))

    def test_existing_note_roundtrip(self):
        text = self.invoke(self.note)
        self.assertIn("TEST-8", text)
        body = self.rows[0]["content"]
        for field in self.note[4::2]:
            self.assertIn(field, body)
        self.assertIn("--thread", self.calls[-1])
        self.invoke(self.note)
        self.assertEqual(self.calls[1][-1], self.calls[4][-1])
        brief = json.loads(self.invoke(["--issue", "TEST-8", "brief"]))
        self.assertIn(body, brief["notes"])
        self.assertEqual(brief["title"], self.task["title"])

    def test_wrong_issue_before_note(self):
        self.task["project_id"] = str(uuid4())
        self.assertIn("scope_mismatch", self.invoke(self.note, 1))
        self.assertFalse(self.rows)

    def test_no_implicit_or_missing_fields(self):
        for args in (self.note[2:], self.note[:-2], ["--issue","TEST-8",*self.new]):
            self.invoke(args, 2)
        self.assertFalse(self.calls)

    def test_reject_private_text_before_write(self):
        for value in ("password=demo", "/Users/example/private", "person@example.org", "Bearer example", "  "):
            self.invoke(self.note[:-1]+[value], 1)
            self.invoke(self.new[:-1]+[value], 1)
        self.assertFalse(self.calls)

    def test_prefixed_and_quoted_assignments_never_leave_the_process(self):
        for text in ("GITHUB_TOKEN=example", "DB_PASSWORD=example", '{"password":"example"}',
                     "client_secret: demo", "AWS_SECRET_ACCESS_KEY=demo"):
            with self.subTest(text=text):
                self.invoke(self.note[:-1]+[text], 1)
                self.invoke(self.new[:-1]+[text], 1)
        self.assertFalse(self.calls)

    def test_last_five_across_orderings(self):
        self.rows = [dict(self.row, content=f"## MBD work note\n\n{i}", id=str(uuid4()),
                          created_at=f"2026-01-0{i}T12:00:00Z") for i in range(1,7)]
        expected = [r["content"] for r in self.rows[1:]]
        for order in (self.rows, self.rows[::-1]):
            self.rows = order
            self.assertEqual(json.loads(self.invoke(["--issue", "TEST-8", "brief"]))["notes"], expected)

    def test_expand_truncated_summary(self):
        full = "## MBD work note\n\n" + "detail " * 120 + "Next action"
        self.rows = [dict(self.row, content=full[:50], content_truncated=True)]
        original = self.remote
        def read(*args, **kwargs):
            if "--thread" in args:
                self.assertIn("--full", args)
                return [dict(self.row, content=full)]
            return original(*args, **kwargs)
        self.remote = read
        self.assertEqual(json.loads(self.invoke(["--issue", "TEST-8", "brief"]))["notes"], [full])
