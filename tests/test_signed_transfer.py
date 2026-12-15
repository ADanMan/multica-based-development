"""Exercise competing receivers with real signatures, Git, and the checkpoint chain."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from uuid import uuid4

from mbd.approval import ApprovalStore, NAMESPACE, signing_bytes
from mbd.multica import ReadError
from mbd.transfer import Transfer
from tests.test_claim import MemoryIssue
from tests.test_contract import fixture
from tests.test_multica import BINDING, DOC, ISSUE


class PilotIssue(MemoryIssue):
    binding = BINDING

    def __init__(self):
        super().__init__()
        self.task.update(ISSUE, status="todo")
        self.records = {}
        self.actor = str(uuid4())

    def append_record(self, issue, content, key):
        with self.lock:
            return self.records.setdefault(key, dict(id=str(uuid4()), issue_id=issue,
                content=content, author_type="member", author_id=self.actor,
                revision=1, parent_id=None))

    def read_roots(self, issue):
        with self.lock:
            return [row for row in self.records.values() if row["issue_id"] == issue]

    def read_record(self, issue, record_id):
        return next(row for row in self.read_roots(issue) if row["id"] == record_id)

    def read_revision(self, doc_id, revision, **kwargs):
        assert doc_id == DOC and revision == 3
        content = "CSV design"
        digest = hashlib.sha256(content.encode()).hexdigest()
        assert kwargs.get("sha256") in (None, digest)
        return dict(id=DOC, revision=revision, content=content, sha256=digest)

    def actor_role(self, actor):
        return "member" if actor == self.actor else None


class SignedTransferTests(unittest.TestCase):
    def test_only_winning_receiver_can_append_successor(self):
        api = PilotIssue()
        sender = Transfer(api)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checkout = root / "checkout"
            subprocess.run(["git", "init", "-q", str(checkout)], check=True)
            git = ["git", "-C", str(checkout)]
            subprocess.run(git + ["-c", "user.name=Test", "-c", "user.email=test@example.test",
                "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "CSV"], check=True)
            commit = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
            point = fixture()["checkpoint"]
            point.update(binding=asdict(BINDING), design_ref={"id": DOC, "revision": 3},
                         attempt_id=sender.points.sessions.start(str(uuid4()))["attempt_id"],
                         operation_id=str(uuid4()))
            point["git_state"]["commit"] = commit
            plan = sender.points.plans.save(str(uuid4()), "mbd.p1.doc", 3, {
                "objective": "CSV", "constraints": [], "steps": [{"id": point["step"],
                    "criteria": ["CSV-02"], "result": "CSV header", "check": "Empty export"}]})
            parent = sender.points.save(plan["plan_id"], point)["checkpoint_id"]
            self.assertTrue(sender.handoff(point["attempt_id"], parent, checkout)["published"])

            key = root / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            signers = root / "allowed_signers"
            signers.write_text(api.actor + " " + key.with_suffix(".pub").read_text())
            signed = subprocess.check_output(["ssh-keygen", "-q", "-Y", "sign", "-n", NAMESPACE,
                "-f", str(key)], input=signing_bytes(plan, api.actor)).decode()
            ApprovalStore(api, signers).publish(plan, api.actor, signed)

            def resume(session_id):
                receiver = Transfer(api)
                receiver.approvals = ApprovalStore(api, signers)
                return receiver.resume(session_id, checkout)

            sessions = [str(uuid4()), str(uuid4())]
            api.barrier = threading.Barrier(2)
            with ThreadPoolExecutor(2) as workers:
                results = list(workers.map(resume, sessions))
            self.assertCountEqual([result["can_execute"] for result in results], [True, False])
            winner = next(result for result in results if result["can_execute"])
            loser_index = next(i for i, result in enumerate(results) if not result["can_execute"])
            self.assertEqual(results[loser_index]["blockers"], ["claimed_elsewhere"])
            attempts = {json.loads(row["content"]).get("session_id"): row["id"]
                        for row in api.read_roots(ISSUE["id"])}
            successor = dict(point, previous_id=parent, operation_id=str(uuid4()),
                             attempt_id=attempts[sessions[loser_index]])
            with self.assertRaisesRegex(ReadError, "claimed_elsewhere"):
                sender.points.save(plan["plan_id"], successor)
            self.assertEqual(sender.points.latest()["checkpoint_id"], parent)
            successor.update(operation_id=str(uuid4()), attempt_id=winner["attempt_id"])
            receipt = sender.points.save(plan["plan_id"], successor)
            self.assertEqual(sender.points.latest(), receipt)
            self.assertEqual(sender.points.save(plan["plan_id"], successor), receipt)
