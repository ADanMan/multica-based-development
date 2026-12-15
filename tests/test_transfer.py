import json
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from mbd.multica import ReadError
from mbd.transfer import Transfer
from tests.test_contract import fixture


class TransferTests(TestCase):
    def setUp(self):
        self.api = Mock()
        self.flow = Transfer(self.api)
        self.flow.points = Mock()
        self.flow.claims = Mock()
        point = fixture()["checkpoint"]
        self.record = {"checkpoint_id": str(uuid4()), "plan_id": str(uuid4()), "checkpoint": point}
        self.flow.points.latest.return_value = self.record
        self.task = {"id": "issue"}
        self.api.read_task.return_value = self.task
        self.plan = {"status": "draft", "design": dict(point["design_ref"], sha256="a"*64),
                     "plan": {"objective": "CSV", "constraints": ["columns"],
                              "steps": [{"id": point["step"], "criteria": ["CSV-02"]}]}}
        self.flow.points.plans.read.return_value = self.plan
        self.rows = []
        def append(issue_id, content, key):
            row = {"id": str(uuid4()), "issue_id": issue_id, "revision": 1, "parent_id": None, "content": content}
            self.rows.append(row)
            return row
        self.api.append_record.side_effect = append
        self.api.read_roots.side_effect = lambda issue: self.rows
        self.api.read_revision.return_value = dict(self.plan["design"], content="CSV design")
        self.status = patch("mbd.transfer.verify_target", return_value={"ready": True, "blockers": [], "local_changes":[]})
        self.git = self.status.start()
        self.addCleanup(self.status.stop)

    def send(self):
        return self.flow.handoff(self.record["checkpoint"]["attempt_id"], self.record["checkpoint_id"], ".")

    def test_handoff_and_draft_resume(self):
        self.send()
        result = self.flow.resume(str(uuid4()), ".")
        self.assertEqual(result["step"]["criteria"], ["CSV-02"])
        self.assertEqual(result["next_action"], self.record["checkpoint"]["next_action"])
        self.assertIn("approval_required", result["blockers"])
        self.assertFalse(result["can_execute"])
        self.flow.points.sessions.start.assert_not_called()

    def test_dirty_sender_and_unavailable_recipient(self):
        self.git.return_value = {"ready":False, "blockers":["dirty_checkout"], "local_changes":["?? local"]}
        result = self.send()
        self.assertEqual(result["git"]["local_changes"], ["?? local"])
        self.assertFalse(self.rows)
        self.git.return_value = {"ready":True, "blockers":[], "local_changes":[]}
        self.send()
        self.git.return_value = {"ready":False, "blockers":["missing_commit"], "local_changes":[]}
        result = self.flow.resume(str(uuid4()), ".")
        self.assertIn("missing_commit", result["blockers"])

    def test_stale_transfer_and_design(self):
        self.send()
        self.record["checkpoint_id"] = str(uuid4())
        with self.assertRaisesRegex(ReadError, "missing_handoff"):
            self.flow.resume(str(uuid4()), ".")
        self.record["checkpoint_id"] = json.loads(self.rows[0]["content"])["checkpoint_id"]
        self.api.read_revision.side_effect = ReadError("revision_unavailable")
        self.api.read_current.return_value = {"revision":5, "content":"Unstructured update."}
        self.assertIn("design_changed", self.flow.resume(str(uuid4()), ".")["blockers"])

    def test_approved_resume_needs_successful_claim(self):
        self.send()
        self.flow.approvals = Mock()
        self.flow.approvals.find.return_value = str(uuid4())
        attempt = str(uuid4())
        self.flow.points.sessions.start.return_value = {"attempt_id": attempt}
        self.flow.claims.acquire.return_value = attempt
        session = str(uuid4())
        result = self.flow.resume(session, ".")
        self.assertTrue(result["can_execute"])
        self.assertEqual(result["attempt_id"], attempt)
        self.flow.claims.acquire.side_effect = ReadError("claimed_elsewhere")
        result = self.flow.resume(str(uuid4()), ".")
        self.assertFalse(result["can_execute"])
        self.assertIn("claimed_elsewhere", result["blockers"])

    def test_resume_distinguishes_pending_and_previous_criteria(self):
        self.send()
        restored = self.flow.resume(str(uuid4()), ".")
        self.assertEqual(restored["next_step"]["criterion_ids"], ["CSV-02"])
        self.assertEqual(restored["next_step"]["action"], restored["next_action"])
        self.assertEqual(restored["evidence"][0]["criterion"], "CSV-01")

    def test_previous_approval_does_not_release_changed_step(self):
        from mbd.design import index_design
        self.send()
        before = "# CSV\n- [CSV-01] Order.\n- [CSV-02] Empty."
        self.plan["design"]["criteria_index"] = index_design(before)
        self.api.read_revision.side_effect = ReadError("revision_unavailable")
        self.api.read_current.return_value = {"revision":5, "content":before.replace("Empty.", "Headers.")}
        self.flow.approvals = Mock()
        self.flow.approvals.find.return_value = str(uuid4())
        result = self.flow.resume(str(uuid4()), ".")
        self.assertEqual(result["design_changes"]["unchanged"], ["CSV-01"])
        self.assertEqual(result["design_changes"]["review"], ["CSV-02"])
        self.assertIn("approval_required", result["blockers"])
        self.assertIsNone(result["approval_id"])
        self.assertEqual(result["next_step"]["kind"], "review_design")
        self.assertNotEqual(result["next_action"], self.record["checkpoint"]["next_action"])
        self.flow.claims.acquire.assert_not_called()

    def test_sender_success_is_never_receiver_acceptance(self):
        point = self.record["checkpoint"]
        point["evidence"].append({"criterion": "CSV-02", "check": "empty-export",
                                  "commit": "b"*40, "outcome": "passed", "source": "prior run"})
        self.send()
        restored = self.flow.resume(str(uuid4()), ".")
        verdict = restored["evidence_review"]
        self.assertEqual(verdict["accepted_criteria"], [])
        self.assertEqual(verdict["different_commit"], ["CSV-02"])
        self.assertEqual(verdict["reproduce_on_receiver"], ["CSV-01", "CSV-02"])
        self.assertEqual(restored["next_step"]["criterion_ids"], ["CSV-02"])
