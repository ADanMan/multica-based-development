from dataclasses import asdict
from unittest.mock import Mock
from uuid import uuid4
import json
import unittest

from mbd.checkpoint import CheckpointStore
from mbd.multica import ReadError
from tests.test_multica import ISSUE, BINDING
from tests.test_contract import fixture


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock(binding=BINDING)
        self.task = dict(ISSUE, status="todo")
        self.api.read_task.return_value = self.task
        self.rows = {}
        self.api.read_roots.side_effect = lambda issue: list(self.rows.values())
        def append(issue, content, key):
            return self.rows.setdefault(key, dict(id=str(uuid4()), issue_id=issue, revision=1,
                                                  parent_id=None, content=content))
        self.api.append_record.side_effect = append
        self.store = CheckpointStore(self.api)
        self.store.sessions = Mock()
        self.store.plans = Mock()
        self.plan_id = str(uuid4())
        self.point = fixture()["checkpoint"]
        self.point.update(binding=asdict(BINDING), operation_id=str(uuid4()), attempt_id=str(uuid4()))
        self.store.plans.read.return_value = {"design": dict(self.point["design_ref"], sha256="a"*64),
                                               "plan": {"steps": [{"id": self.point["step"]}]}}

    def save(self):
        return self.store.save(self.plan_id, self.point)

    def test_lost_reply_and_repeated_operation(self):
        append = self.api.append_record.side_effect
        def lose(*args):
            append(*args)
            raise ReadError("timeout")
        self.api.append_record.side_effect = lose
        receipt = self.save()
        self.assertEqual(receipt, self.save())
        self.assertEqual(len(self.rows), 1)
        self.assertEqual(self.store.latest()["checkpoint"]["next_action"], self.point["next_action"])
        self.point["next_action"] = "different"
        with self.assertRaisesRegex(ReadError, "conflict"):
            self.save()

    def test_stale_base_and_fork(self):
        initial = self.save()
        self.point["operation_id"] = str(uuid4())
        with self.assertRaisesRegex(ReadError, "conflict"):
            self.save()
        self.point["previous_id"] = initial["checkpoint_id"]
        second = self.save()
        self.assertEqual(self.store.latest()["checkpoint_id"], second["checkpoint_id"])
        row = next(iter(self.rows.values()))
        bad = json.loads(row["content"])
        bad["checkpoint"]["operation_id"] = str(uuid4())
        self.rows["another"] = dict(row, id=str(uuid4()), content=json.dumps(bad))
        with self.assertRaisesRegex(ReadError, "conflict"):
            self.store.latest()

    def test_scope_and_unknown(self):
        self.api.append_record.side_effect = ReadError("timeout")
        with self.assertRaisesRegex(ReadError, "unknown_outcome"):
            self.save()
        self.point["binding"]["project"] = "elsewhere"
        with self.assertRaisesRegex(ReadError, "scope_mismatch"):
            self.save()

    def test_handed_off_checkpoint_requires_current_holder(self):
        initial = self.save()
        parent = initial["checkpoint_id"]
        self.rows["transfer"] = dict(id=str(uuid4()), issue_id=ISSUE["id"], parent_id=None,
                                     revision=1, content=json.dumps({"kind":"mbd.handoff","checkpoint_id":parent}))
        self.point.update(previous_id=parent, operation_id=str(uuid4()))
        with self.assertRaisesRegex(ReadError, "claim_not_prepared"):
            self.save()
        self.task["description"] = f"MBD claim v1 {parent} available"
        with self.assertRaisesRegex(ReadError, "claim_required"):
            self.save()
        receiver = str(uuid4())
        self.task["description"] = f"MBD claim v1 {parent} {receiver}"
        with self.assertRaisesRegex(ReadError, "claimed_elsewhere"):
            self.save()
        self.point["attempt_id"] = receiver
        self.assertEqual(self.save()["checkpoint"]["attempt_id"], receiver)
