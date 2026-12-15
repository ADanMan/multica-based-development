"""Offline demo. Multica is represented by the same in-memory store as the contract tests."""
from dataclasses import asdict
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from uuid import uuid4

from mbd.approval import ApprovalStore, NAMESPACE, signing_bytes
from mbd.evidence import run_check, verify_checkpoint
from mbd.transfer import Transfer
from tests.test_contract import fixture
from tests.test_multica import BINDING, DOC
from tests.test_signed_transfer import PilotIssue

HERE = Path(__file__).parent


def run(root, fixed=False):
    api = PilotIssue()
    sender = Transfer(api)
    tree = root / "sender"
    shutil.copytree(HERE / "csv", tree, ignore=shutil.ignore_patterns("__pycache__"))
    if fixed:
        shutil.copyfile(HERE / "fixed_export.py", tree / "export.py")
    git = ["git", "-C", str(tree)]
    subprocess.run(git + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "export.py", "test_export.py"], check=True)
    subprocess.run(git + ["-c", "user.name=Demo", "-c", "user.email=demo@example.test",
                          "-c", "commit.gpgsign=false", "commit", "-qm", "Export CSV"], check=True)
    commit = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
    point = fixture()["checkpoint"]
    point.update(binding=asdict(BINDING), design_ref={"id": DOC, "revision": 3},
                 attempt_id=sender.points.sessions.start(str(uuid4()))["attempt_id"],
                 operation_id=str(uuid4()))
    point["git_state"]["commit"] = commit
    point["evidence"] = []
    plan = sender.points.plans.save(str(uuid4()), "mbd.p1.doc", 3,
                                   json.loads((HERE.parent / "fixtures/csv_plan.json").read_text()))
    key = root / "demo-key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-C", "demo", "-N", "", "-f", key], check=True)
    signers = root / "allowed_signers"
    signers.write_text(api.actor + " " + key.with_suffix(".pub").read_text())
    signature = subprocess.check_output(["ssh-keygen", "-q", "-Y", "sign", "-n", NAMESPACE,
                                         "-f", key], input=signing_bytes(plan, api.actor)).decode()
    ApprovalStore(api, signers).publish(plan, api.actor, signature)
    checks = {"column-order": {"criterion": "CSV-01", "unittest": "test_export.ExportTests.test_column_order"},
              "empty-export": {"criterion": "CSV-02", "unittest": "test_export.ExportTests.test_empty_export"}}

    def policy(folder):
        path = root / "policy.json"
        path.write_text(json.dumps({"checkout": str(folder), "checks": checks}))
        return path

    first = run_check("column-order", tree, commit, policy(tree))
    if not first["accepted"]:
        raise RuntimeError(first)
    point["evidence"].append(dict(criterion="CSV-01", check=first["test"], commit=commit,
                                  outcome=first["outcome"], source="sender unittest"))
    steps = []
    for name in ("receiver", "return"):
        checkpoint = sender.points.save(plan["plan_id"], point)["checkpoint_id"]
        handoff = sender.handoff(point["attempt_id"], checkpoint, tree)
        if not handoff["published"]:
            raise RuntimeError(handoff)
        tree = root / name
        subprocess.run(["git", "clone", "-q", str(root / "sender"), str(tree)], check=True)
        receiver = Transfer(api)
        receiver.approvals = ApprovalStore(api, signers)
        state = receiver.resume(str(uuid4()), tree)
        if not state["can_execute"] or state["handoff_id"] != handoff["handoff_id"]:
            raise RuntimeError(state)
        reports = [verify_checkpoint(api, receiver.points, check, tree, policy(tree)) for check in checks]
        steps.append(dict(handoff=handoff["handoff_id"], revision=state["design"]["revision"],
                          next_action=state["next_action"], reports=[r["report"] for r in reports]))
        point = dict(point, previous_id=checkpoint, operation_id=str(uuid4()), attempt_id=state["attempt_id"])
        sender = receiver
    return dict(issue=BINDING.issue, commit=commit, steps=steps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixed", action="store_true", help="Run the same tests with the corrected exporter")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = run(Path(tmp), args.fixed)
    print(json.dumps(result, indent=2, ensure_ascii=False))
