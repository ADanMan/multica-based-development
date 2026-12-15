import hashlib
import unittest
from unittest.mock import Mock
from uuid import uuid4

from mbd.multica import ReadError
from mbd.plan import PlanStore
from tests.test_multica import BINDING, ISSUE, DOC


def draft():
    return {"objective": "CSV export", "constraints": ["Keep headers"],
            "steps": [{"id": "check-empty", "result": "Headers on an empty response",
                       "criteria": ["CSV-02"], "check": "Test the empty response"}]}


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock(binding=BINDING)
        self.api.read_task.return_value = ISSUE
        self.digest = hashlib.sha256(b"first").hexdigest()
        self.api.read_revision.return_value = {"id": DOC, "revision": 1, "content": "first", "sha256": self.digest}
        self.rows = {}
        def append(issue, content, key):
            return self.rows.setdefault(key, dict(id=str(uuid4()), issue_id=issue, parent_id=None,
                                                  revision=1, content=content))
        self.api.append_record.side_effect = append
        self.store = PlanStore(self.api)
        self.op = str(uuid4())

    def save(self, **kwargs):
        return self.store.save(self.op, "mbd.p1.doc", 1, kwargs or draft())

    def test_retry_and_restore(self):
        saved = self.save()
        self.assertEqual(self.save(), saved)
        self.assertEqual(len(self.rows), 1)
        self.api.read_record.return_value = next(iter(self.rows.values()))
        restored = PlanStore(self.api).read(saved["plan_id"])
        self.assertEqual(restored["plan"], draft())
        self.assertEqual(restored["design"]["sha256"], self.digest)
        self.assertEqual(restored["status"], "draft")

    def test_payload_collision(self):
        self.save()
        changed = dict(draft(), objective="another")
        with self.assertRaisesRegex(ReadError, "conflict"):
            self.save(**changed)

    def test_edited_or_foreign_record(self):
        saved = self.save()
        row = next(iter(self.rows.values()))
        for change in (dict(revision=2), dict(issue_id="foreign"), dict(parent_id="reply")):
            self.api.read_record.return_value = dict(row, **change)
            with self.assertRaises(ReadError):
                self.store.read(saved["plan_id"])

    def test_bad_plan(self):
        for steps in ([], [draft()["steps"][0]] * 2, [{"id": "x"}]):
            with self.assertRaisesRegex(ReadError, "invalid_plan"):
                self.save(**dict(draft(), steps=steps))
        self.api.append_record.assert_not_called()

    def test_discovery_ignores_ordinary_comments(self):
        saved = self.save()
        self.api.read_roots.return_value = [{"content": "Human comment"}, next(iter(self.rows.values()))]
        plans = PlanStore(self.api).list_drafts()
        self.assertEqual([p["plan_id"] for p in plans], [saved["plan_id"]])

    def test_lost_response_retried_with_same_id(self):
        append = self.api.append_record.side_effect
        def lose(*args):
            append(*args)
            raise ReadError("timeout")
        self.api.append_record.side_effect = lose
        with self.assertRaisesRegex(ReadError, "unknown_outcome"):
            self.save()
        self.api.append_record.side_effect = append
        saved = self.save()
        self.assertEqual(len(self.rows), 1)
        self.assertEqual(saved["plan_id"], next(iter(self.rows.values()))["id"])
