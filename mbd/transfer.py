"""Publish a handoff and reconstruct its state in a fresh agent process."""
import argparse
import json
import os
from pathlib import Path
import sys

from .approval import ApprovalStore
from .claim import ClaimStore
from .checkpoint import CheckpointStore
from .contract import Binding, ContractError
from .design import affected_criteria
from .git_state import GitStateError, verify_target
from .multica import UNCERTAIN_WRITE_ERRORS, MulticaReader, ReadError
from .session import canonical_uuid


class Transfer:
    def __init__(self, api):
        self.api = api
        self.claims = ClaimStore(api)
        self.points = CheckpointStore(api)
        self.approvals = ApprovalStore(api, os.environ.get("MBD_ALLOWED_SIGNERS"))

    @staticmethod
    def _record(latest):
        point = latest["checkpoint"]
        return {"kind": "mbd.handoff", "schema_version": 1, "checkpoint_id": latest["checkpoint_id"],
                "plan_id": latest["plan_id"], "sender_attempt_id": point["attempt_id"],
                "repository": point["git_state"]["repository"], "commit": point["git_state"]["commit"]}

    def handoff(self, attempt_id, checkpoint_id, checkout):
        task = self.api.read_task()
        latest = self.points.latest()
        point = latest["checkpoint"]
        if latest["checkpoint_id"] != checkpoint_id or point["attempt_id"] != attempt_id:
            raise ReadError("stale_handoff")
        self.points.sessions.context(attempt_id)
        git = verify_target(checkout, point["git_state"]["commit"])
        blockers = list(git["blockers"])
        if point["git_state"]["local_changes"]:
            blockers.append("checkpoint_has_local_changes")
        if blockers:
            return {"published": False, "git": git, "blockers": blockers,
                    "checkpoint_local_changes": point["git_state"]["local_changes"]}
        self.claims.prepare(checkpoint_id)
        record = self._record(latest)
        content = json.dumps(record, sort_keys=True, separators=(",", ":"))
        try:
            row = self.api.append_record(task["id"], content, "mbd-handoff-" + checkpoint_id)
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise
        if (row.get("content") != content or row.get("issue_id") != task["id"] or
                type(row.get("revision")) is not int or row["revision"] != 1 or row.get("parent_id") is not None):
            raise ReadError("conflict")
        if self.points.latest()["checkpoint_id"] != checkpoint_id:
            raise ReadError("stale_handoff")
        return {"published": True, "handoff_id": canonical_uuid(row.get("id"), "invalid_receipt"),
                **record, "git": git, "blockers": []}

    def _find(self, task, latest):
        expected = self._record(latest)
        matches = []
        for row in self.api.read_roots(task["id"]):
            try:
                record = json.loads(row.get("content", ""))
            except (ValueError, TypeError):
                continue
            if not isinstance(record, dict) or record.get("kind") != "mbd.handoff":
                continue
            if record.get("checkpoint_id") != latest["checkpoint_id"]:
                continue
            if (record != expected or type(record.get("schema_version")) is not int or
                    row.get("issue_id") != task["id"] or type(row.get("revision")) is not int or
                    row["revision"] != 1 or row.get("parent_id") is not None):
                raise ReadError("conflict")
            matches.append(canonical_uuid(row.get("id"), "invalid_receipt"))
        if not matches:
            raise ReadError("missing_handoff")
        if len(matches) != 1:
            raise ReadError("conflict")
        return matches[0]

    def resume(self, session_id, checkout):
        canonical_uuid(session_id, "invalid_session")
        task = self.api.read_task()
        latest = self.points.latest()
        handoff_id = self._find(task, latest)
        point = latest["checkpoint"]
        plan = self.points.plans.read(latest["plan_id"])
        design = plan["design"]
        if point["design_ref"] != {k: design[k] for k in ("id", "revision")}:
            raise ReadError("plan_mismatch")
        steps = [s for s in plan["plan"]["steps"] if s["id"] == point["step"]]
        if len(steps) != 1:
            raise ReadError("plan_mismatch")
        git = verify_target(checkout, point["git_state"]["commit"])
        blockers = list(git["blockers"])
        if point["git_state"]["local_changes"]:
            blockers.append("checkpoint_has_local_changes")
        if point["blocker"]:
            blockers.append("checkpoint_blocked")
        changes = None
        try:
            self.api.read_revision(design["id"], design["revision"], sha256=design["sha256"])
        except ReadError as exc:
            if str(exc) not in {"revision_unavailable", "digest_mismatch"}:
                raise
            current = self.api.read_current(design["id"])
            relevant = {key for step in plan["plan"]["steps"] for key in step["criteria"]}
            relevant.update(item["criterion"] for item in point["evidence"])
            changes = affected_criteria(design.get("criteria_index"), current["content"], relevant)
            changes.update(previous_revision=design["revision"], current_revision=current["revision"])
            if changes["scope"] != "criteria" or set(steps[0]["criteria"]).intersection(changes["review"]):
                blockers.append("design_changed")
        approval = None if "design_changed" in blockers else self.approvals.find(plan, task["id"])
        if not approval:
            blockers.append("approval_required")
        attempt_id = None
        if not blockers:
            attempt = self.points.sessions.start(session_id)
            try:
                attempt_id = self.claims.acquire(latest["checkpoint_id"], attempt["attempt_id"])
            except ReadError as exc:
                if str(exc) not in {"claim_not_prepared", "claimed_elsewhere", "unknown_outcome"}:
                    raise
                blockers.append(str(exc))
        if self.points.latest()["checkpoint_id"] != latest["checkpoint_id"]:
            raise ReadError("stale_handoff")
        action = point["next_action"]
        kind = "plan_step"
        if "design_changed" in blockers:
            kind = "review_design"
            action = f"Review this step against revision {changes['current_revision']} and request approval."
        reports = point["evidence"]
        evidence_review = {
            "scope": "sender_reports_only", "accepted_criteria": [],
            "different_commit": sorted({r["criterion"] for r in reports if r["commit"] != point["git_state"]["commit"]}),
            "reproduce_on_receiver": sorted({r["criterion"] for r in reports} | set(steps[0]["criteria"])),
        }
        return {"next_step": {"kind": kind, "step_id": point["step"], "criterion_ids": steps[0]["criteria"],
                              "action": action},
                "handoff_id": handoff_id, "checkpoint_id": latest["checkpoint_id"], "plan_id": latest["plan_id"],
                "design_changes": changes, "approval_id": approval, "design": design, "objective": plan["plan"]["objective"], "constraints": plan["plan"]["constraints"],
                "step": steps[0], "evidence_review": evidence_review, "evidence": reports, "next_action": action,
                "checkpoint_blocker": point["blocker"], "git": git, "blockers": blockers, "attempt_id": attempt_id, "can_execute": not blockers}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    send = commands.add_parser("handoff")
    send.add_argument("--attempt-id", required=True)
    send.add_argument("--checkpoint-id", required=True)
    receive = commands.add_parser("resume")
    receive.add_argument("--session-id", required=True)
    for command in (send, receive):
        command.add_argument("--checkout", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        flow = Transfer(MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue)))
        result = (flow.handoff(args.attempt_id, args.checkpoint_id, args.checkout) if args.command == "handoff"
                  else flow.resume(args.session_id, args.checkout))
    except (ContractError, GitStateError, ReadError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["blockers"] else 0


if __name__ == "__main__":
    sys.exit(main())
