import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock
from uuid import uuid4

from mbd.approval import ApprovalStore, signing_bytes
from mbd.multica import ReadError


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.user = str(uuid4())
        self.plan_id = str(uuid4())
        self.issue = str(uuid4())
        self.plan = {"plan_id":self.plan_id, "binding":{"issue":self.issue, "workspace":"workspace",
                     "project":"project", "instance":"https://unit.invalid"},
                     "design":{"id":str(uuid4()), "revision":4, "sha256":"a"*64},
                     "plan":{"objective":"CSV", "steps":[{"id":"step"}]}}
        self.api = Mock()
        self.api.read_task.return_value = {"id":self.issue}
        self.api.actor_role.return_value = "owner"
        key = root / "ephemeral"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
        self.signers = root / "allowed_signers"
        self.signers.write_text(self.user + " " + key.with_suffix(".pub").read_text())
        message = root / "message"
        message.write_bytes(signing_bytes(self.plan, self.user))
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(key), "-n", "mbd-approval-v1",
                        str(message)], check=True)
        self.signature = message.with_suffix(".sig").read_text()
        self.store = ApprovalStore(self.api, self.signers)
        self.api.append_record.side_effect = lambda issue, content, key: dict(
            id=str(uuid4()), issue_id=issue, author_type="member", author_id=self.user,
            revision=1, parent_id=None, content=content)
        self.row = self.store.publish(self.plan, self.user, self.signature)
        self.api.read_roots.return_value = [self.row]

    def test_exact_approval_and_role_revocation(self):
        self.assertEqual(self.store.find(self.plan, self.issue), self.row["id"])
        self.api.actor_role.return_value = None
        self.assertIsNone(self.store.find(self.plan, self.issue))

    def test_plan_revision_content_and_scope_are_bound(self):
        for altered in [dict(self.plan, design=dict(self.plan["design"], revision=5)),
                        dict(self.plan, plan={"objective":"edited"}),
                        dict(self.plan, binding=dict(self.plan["binding"], project="other"))]:
            self.assertIsNone(self.store.find(altered, self.issue))

    def test_signature_and_author_required(self):
        for row in [dict(self.row, content="approved"), dict(self.row, author_id=str(uuid4())),
                    dict(self.row, revision=2), dict(self.row, author_type="agent")]:
            self.api.read_roots.return_value = [row]
            self.assertIsNone(self.store.find(self.plan, self.issue))
        body = json.loads(self.row["content"])
        body["signature"] = "unsigned"
        self.api.read_roots.return_value = [dict(self.row, content=json.dumps(body))]
        self.assertIsNone(self.store.find(self.plan, self.issue))
        self.api.append_record.reset_mock()
        with self.assertRaisesRegex(ReadError, "invalid_approval"):
            self.store.publish(self.plan, self.user, "unsigned")
        self.api.append_record.assert_not_called()
