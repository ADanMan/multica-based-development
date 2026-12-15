import json
import unittest
from unittest.mock import Mock
from uuid import uuid4

from mbd.multica import ReadError
from mbd.session import TaskSession
from tests.test_multica import BINDING, ISSUE, DOC


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock(binding=BINDING)
        self.api.read_task.return_value = dict(ISSUE, status="todo")
        self.attempt = str(uuid4())
        self.idempotent = {}
        def append(issue_id, content, key):
            return self.idempotent.setdefault(key, dict(id=self.attempt, issue_id=issue_id,
                                              parent_id=None, content=content))
        self.api.append_record.side_effect = append
        self.session = TaskSession(self.api)

    def test_repeated_start_and_fresh_context(self):
        sid = str(uuid4())
        first = self.session.start(sid)
        self.assertEqual(first, self.session.start(sid))
        self.assertEqual(len(self.idempotent), 1)
        self.api.read_record.return_value = next(iter(self.idempotent.values()))
        self.api.read_revision.return_value = {"content": "original", "revision": 1}
        restored = TaskSession(self.api).context(self.attempt, "mbd.p1.doc", 1)
        self.assertEqual(restored["task"]["title"], ISSUE["title"])
        self.assertEqual(restored["document"]["content"], "original")
        self.assertEqual(restored["attempt_id"], first["attempt_id"])
        self.api.read_revision.assert_called_once_with(DOC, 1, history_version=None, sha256=None)

    def test_conflicting_receipt(self):
        self.api.append_record.side_effect = None
        self.api.append_record.return_value = dict(id=self.attempt, issue_id=ISSUE["id"], content="different")
        with self.assertRaisesRegex(ReadError, "conflict"):
            self.session.start(str(uuid4()))

    def test_foreign_record(self):
        self.session.start(str(uuid4()))
        row = next(iter(self.idempotent.values()))
        self.api.read_record.return_value = dict(row, issue_id="foreign")
        with self.assertRaisesRegex(ReadError, "scope_mismatch"):
            self.session.context(self.attempt)
        altered = json.loads(row["content"])
        altered["project_id"] = "foreign"
        self.api.read_record.return_value = dict(row, content=json.dumps(altered))
        with self.assertRaisesRegex(ReadError, "scope_mismatch"):
            self.session.context(self.attempt)

    def test_timeout_and_invalid_session(self):
        self.api.append_record.side_effect = ReadError("timeout")
        with self.assertRaisesRegex(ReadError, "unknown_outcome"):
            self.session.start(str(uuid4()))
        with self.assertRaisesRegex(ReadError, "invalid_session"):
            self.session.start(" ")

    def test_network_loss_after_submission_has_unknown_outcome(self):
        self.api.append_record.side_effect = ReadError("server_unreachable")
        with self.assertRaisesRegex(ReadError, "unknown_outcome"):
            self.session.start(str(uuid4()))
