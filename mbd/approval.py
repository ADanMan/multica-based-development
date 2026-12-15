"""Verify an explicit human approval of a Multica plan and design revision."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .contract import Binding
from .multica import UNCERTAIN_WRITE_ERRORS, MulticaReader, ReadError
from .plan import PlanStore
from .session import canonical_uuid

NAMESPACE = "mbd-approval-v1"


def signing_bytes(plan, actor_id):
    statement = {"action": "approve_implementation", "schema_version": 1,
                 "actor_id": canonical_uuid(actor_id, "invalid_actor"),
                 **{k: plan[k] for k in ("binding", "plan_id", "design", "plan")}}
    return (json.dumps(statement, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


class ApprovalStore:
    def __init__(self, api, signers):
        self.api = api
        self.signers = Path(signers) if signers else None

    def _valid(self, plan, actor_id, signature):
        if not self.signers or not isinstance(signature, str) or len(signature) > 8192:
            return False
        if not signature.startswith("-----BEGIN SSH SIGNATURE-----"):
            return False
        if not self.signers.is_file():
            raise ReadError("approval_policy_unavailable")
        message = signing_bytes(plan, actor_id)
        try:
            with tempfile.NamedTemporaryFile() as sig:
                sig.write(signature.encode("ascii"))
                sig.flush()
                result = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(self.signers),
                                         "-I", actor_id, "-n", NAMESPACE, "-s", sig.name],
                                        input=message, capture_output=True, timeout=5)
        except UnicodeEncodeError:
            return False
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ReadError("approval_verifier_unavailable") from exc
        return result.returncode == 0 and self.api.actor_role(actor_id) in {"owner", "admin", "member"}

    def publish(self, plan, actor_id, signature):
        task = self.api.read_task()
        if task["id"] != plan["binding"]["issue"]:
            raise ReadError("scope_mismatch")
        if not self._valid(plan, actor_id, signature):
            raise ReadError("invalid_approval")
        body = {"kind": "mbd.approval", "plan_id": plan["plan_id"], "actor_id": actor_id,
                "signature": signature}
        content = json.dumps(body, sort_keys=True, separators=(",", ":"))
        key = "mbd-approval-" + hashlib.sha256(content.encode()).hexdigest()
        try:
            row = self.api.append_record(task["id"], content, key)
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise
        if row.get("content") != content or not self._authored(row, task["id"], actor_id):
            raise ReadError("approval_receipt_mismatch")
        return row

    @staticmethod
    def _authored(row, issue_id, actor_id):
        return (row.get("issue_id") == issue_id and row.get("parent_id") is None and
                row.get("author_type") == "member" and row.get("author_id") == actor_id and
                type(row.get("revision")) is int and row["revision"] == 1)

    def find(self, plan, issue_id):
        if not self.signers:
            return None
        for row in self.api.read_roots(issue_id):
            try:
                body = json.loads(row.get("content", ""))
            except (ValueError, TypeError):
                continue
            if not isinstance(body, dict) or body.get("kind") != "mbd.approval" or body.get("plan_id") != plan["plan_id"]:
                continue
            actor = body.get("actor_id")
            if (self._authored(row, issue_id, actor) and actor and
                    self._valid(plan, actor, body.get("signature"))):
                return canonical_uuid(row.get("id"), "invalid_receipt")
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, default=os.environ.get("MBD_" + name.upper()),
                            required=not os.environ.get("MBD_" + name.upper()))
    parser.add_argument("--plan-id", required=True)
    parser.add_argument("--actor-id", required=True)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("statement")
    publish = subs.add_parser("publish")
    publish.add_argument("--signature", type=Path, required=True)
    args = parser.parse_args()
    try:
        api = MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue))
        plan = PlanStore(api).read(args.plan_id)
        if args.command == "statement":
            sys.stdout.buffer.write(signing_bytes(plan, args.actor_id))
        else:
            store = ApprovalStore(api, os.environ.get("MBD_ALLOWED_SIGNERS"))
            row = store.publish(plan, args.actor_id, args.signature.read_text(encoding="ascii"))
            print(json.dumps({"approval_id":row["id"]}))
    except (ReadError, OSError, UnicodeError) as exc:
        print(json.dumps({"error":str(exc)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
