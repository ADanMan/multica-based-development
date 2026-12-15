import hashlib
import json
import subprocess
import unittest
from unittest.mock import Mock

from mbd.contract import Binding
from mbd.multica import MulticaReader, ReadError

BINDING = Binding("https://example.test", "ws-a", "proj-a", "TEST-8")
DOC = "00000000-0000-4000-8000-000000000001"
ISSUE = dict(id="issue-uuid", identifier="TEST-8", workspace_id="ws-a", project_id="proj-a",
             title="Example", description="Task", metadata={"mbd.p1.doc": DOC})
CURRENT = dict(id=DOC, workspace_id="ws-a", revision=3, content="latest")
OLD = dict(doc_id=DOC, number=1, title="Example", content="first")


PIN = hashlib.sha256(b"first").hexdigest()


class ReaderTests(unittest.TestCase):
    def setup_reader(self, *responses):
        def output(item):
            if isinstance(item, str):
                return item
            return json.dumps(item)
        self.run = Mock(side_effect=["server_url: https://example.test\n"] +
                        [item if isinstance(item, Exception) else output(item) for item in responses])
        return MulticaReader("pilot", BINDING, self.run)

    def test_null_description_from_new_issue(self):
        reader = self.setup_reader(dict(ISSUE, description=None, description_revision=0))
        self.assertEqual(reader.read_task()["description"], "")

    def test_exact_revision(self):
        reader = self.setup_reader(ISSUE, CURRENT, OLD)
        result = reader.read_linked("mbd.p1.doc", 1, history_version=1, sha256=PIN)
        self.assertEqual(result["document"]["content"], "first")
        self.assertEqual(result["document"]["revision"], 1)
        self.assertEqual(result["task"]["description"], "Task")
        args = self.run.call_args.args[0]
        self.assertIn("--profile", args)
        self.assertEqual(args[-7:], ["doc", "history", DOC, "--version", "1", "--output", "json"])

    def test_scope_rejected_before_history(self):
        for obj in [dict(ISSUE, workspace_id="other"), dict(ISSUE, project_id="other"),
                    dict(ISSUE, identifier="TEST-9")]:
            reader = self.setup_reader(obj)
            with self.assertRaisesRegex(ReadError, "scope_mismatch"):
                reader.read_linked("mbd.p1.doc", 1)
        reader = self.setup_reader(ISSUE, dict(CURRENT, workspace_id="other"))
        with self.assertRaisesRegex(ReadError, "scope_mismatch"):
            reader.read_linked("mbd.p1.doc", 1)

    def test_wrong_or_malformed_revision(self):
        for row in [dict(OLD, number=3), dict(OLD, number=True), dict(OLD, doc_id="other"),
                    dict(OLD, content=None), "not JSON"]:
            with self.subTest(row=row), self.assertRaises(ReadError):
                self.setup_reader(ISSUE, CURRENT, row).read_linked("mbd.p1.doc", 1, history_version=1, sha256=PIN)

    def test_missing_link_or_invalid_requested_version(self):
        with self.assertRaisesRegex(ReadError, "missing_document"):
            self.setup_reader(dict(ISSUE, metadata={})).read_linked("mbd.p1.doc", 1)
        with self.assertRaisesRegex(ReadError, "invalid_revision"):
            self.setup_reader().read_linked("mbd.p1.doc", 0)

    def test_retry_one_read_timeout_but_never_retry_writes(self):
        exc = subprocess.TimeoutExpired([], 20)
        reader = self.setup_reader(exc, ISSUE)
        self.assertEqual(reader.read_task(), ISSUE)
        self.assertEqual(self.run.call_args_list[1], self.run.call_args_list[2])
        reader = self.setup_reader(exc, exc)
        with self.assertRaisesRegex(ReadError, "timeout"):
            reader.read_task()
        self.assertEqual(self.run.call_count, 3)
        reader = self.setup_reader(exc)
        with self.assertRaisesRegex(ReadError, "timeout"):
            reader.append_record("issue", "body", "key")
        self.assertEqual(self.run.call_count, 2)

    def test_instance_profile_and_access(self):
        with self.assertRaisesRegex(ReadError, "invalid_profile"):
            MulticaReader("", BINDING)
        with self.assertRaisesRegex(ReadError, "scope_mismatch"):
            MulticaReader("pilot", BINDING, Mock(return_value="server_url: https://other.test")).read_task()
        for message, code in [("Unauthorized", "denied"), ("Forbidden", "denied"),
                              ("Could not reach the Multica server. Check your network connection.", "server_unreachable"),
                              ("The requested resource was not found.", "not_found")]:
            exc = subprocess.CalledProcessError(1, [], stderr=message)
            with self.assertRaisesRegex(ReadError, code):
                self.setup_reader(exc).read_task()

    def test_live_revision_and_coalesced_history(self):
        reader = self.setup_reader(ISSUE, CURRENT)
        self.assertEqual(reader.read_linked("mbd.p1.doc", 3)["document"]["content"], "latest")
        with self.assertRaisesRegex(ReadError, "revision_unavailable"):
            self.setup_reader(ISSUE, CURRENT).read_linked("mbd.p1.doc", 2)
        with self.assertRaisesRegex(ReadError, "digest_mismatch"):
            self.setup_reader(ISSUE, CURRENT, dict(OLD, content="later edit")).read_linked(
                "mbd.p1.doc", 1, history_version=1, sha256=PIN)

    def test_write_linked_design_reconciles_after_lost_response(self):
        exc = subprocess.TimeoutExpired([], 20)
        reader = self.setup_reader(ISSUE, CURRENT, exc, dict(CURRENT, revision=4, content="new"))
        written = reader.write_design("mbd.p1.doc", DOC, 3, "new")
        self.assertEqual(written["revision"], 4)
        self.assertEqual(written["sha256"], hashlib.sha256(b"new").hexdigest())
        calls = [c.args[0] for c in self.run.call_args_list]
        self.assertEqual(sum("update" in argv for argv in calls), 1)
        reader = self.setup_reader(ISSUE, CURRENT)
        with self.assertRaisesRegex(ReadError, "conflict"):
            reader.write_design("mbd.p1.doc", DOC, 2, "new")
