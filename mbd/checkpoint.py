"""Append and recover the checkpoint chain for a scoped Multica issue."""
import argparse
import json
from pathlib import Path
import sys

from .claim import ClaimStore
from .contract import Binding, ContractError, decode_checkpoint, encode_checkpoint
from .multica import UNCERTAIN_WRITE_ERRORS, MulticaReader, ReadError
from .plan import PlanStore
from .session import TaskSession, canonical_uuid


class CheckpointStore:
    def __init__(self, api):
        self.api = api
        self.plans = PlanStore(api)
        self.sessions = TaskSession(api)

    def _point(self, data, task):
        point = decode_checkpoint(data)
        binding = point.binding
        if (binding.instance.rstrip("/") != self.api.binding.instance.rstrip("/") or
                binding.workspace != task["workspace_id"] or binding.project != task["project_id"] or
                binding.issue not in (task["id"], task["identifier"])):
            raise ReadError("scope_mismatch")
        canonical_uuid(point.operation_id, "invalid_operation")
        canonical_uuid(point.attempt_id, "invalid_attempt")
        if point.previous_id is not None:
            canonical_uuid(point.previous_id, "invalid_previous")
        return encode_checkpoint(point)

    def _chain(self, task):
        # Comment listing order is not a causal order. Rebuild from parent IDs.
        children = {}
        operations = set()
        for row in self.api.read_roots(task["id"]):
            try:
                record = json.loads(row["content"])
            except (TypeError, KeyError, ValueError):
                continue
            if not isinstance(record, dict) or record.get("kind") != "mbd.checkpoint":
                continue
            if row.get("issue_id") != task["id"] or row.get("parent_id") is not None:
                raise ReadError("scope_mismatch")
            if type(row.get("revision")) is not int or row["revision"] != 1:
                raise ReadError("edited_checkpoint")
            point = self._point(record.get("checkpoint"), task)
            plan_id = canonical_uuid(record.get("plan_id"), "invalid_plan_id")
            cid = canonical_uuid(row.get("id"), "invalid_receipt")
            if point["previous_id"] in children or point["operation_id"] in operations:
                raise ReadError("conflict")
            operations.add(point["operation_id"])
            children[point["previous_id"]] = {"checkpoint_id": cid, "plan_id": plan_id, "checkpoint": point}
        ordered = []
        parent = None
        while parent in children:
            record = children.pop(parent)
            ordered.append(record)
            parent = record["checkpoint_id"]
        if children:
            raise ReadError("broken_chain")
        return ordered

    def latest(self):
        chain = self._chain(self.api.read_task())
        if not chain:
            raise ReadError("missing_checkpoint")
        return chain[-1]

    @staticmethod
    def _existing(chain, plan_id, point):
        for item in chain:
            if item["checkpoint"]["operation_id"] == point["operation_id"]:
                if item["plan_id"] != plan_id or item["checkpoint"] != point:
                    raise ReadError("conflict")
                return item
        return None

    def save(self, plan_id, data):
        plan_id = canonical_uuid(plan_id, "invalid_plan_id")
        task = self.api.read_task()
        point = self._point(data, task)
        chain = self._chain(task)
        prior = self._existing(chain, plan_id, point)
        if prior:
            return prior
        parent = chain[-1]["checkpoint_id"] if chain else None
        if point["previous_id"] != parent:
            raise ReadError("conflict")
        ClaimStore(self.api).require_writer(task, parent, point["attempt_id"],
                                            chain[-1]["checkpoint"]["attempt_id"] if chain else None)
        self.sessions.context(point["attempt_id"])
        plan = self.plans.read(plan_id)
        if (point["design_ref"] != {k: plan["design"][k] for k in ("id", "revision")} or
                point["step"] not in [step["id"] for step in plan["plan"]["steps"]]):
            raise ReadError("plan_mismatch")
        content = json.dumps({"kind": "mbd.checkpoint", "plan_id": plan_id, "checkpoint": point},
                             ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if len(content.encode()) > 65536:
            raise ReadError("checkpoint_too_large")
        key = f"mbd-point-{task['id']}-{parent or 'root'}"
        try:
            receipt = self.api.append_record(task["id"], content, key)
        except ReadError as exc:
            if str(exc) not in UNCERTAIN_WRITE_ERRORS:
                raise
        else:
            if receipt.get("content") != content or receipt.get("issue_id") != task["id"]:
                raise ReadError("conflict")
        try:
            chain = self._chain(task)
        except ReadError as exc:
            if str(exc) in (UNCERTAIN_WRITE_ERRORS | {"cli_unavailable"}):
                raise ReadError("unknown_outcome") from exc
            raise
        saved = self._existing(chain, plan_id, point)
        if not saved:
            raise ReadError("unknown_outcome")
        return saved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("latest")
    save = commands.add_parser("save")
    save.add_argument("--plan-id", required=True)
    save.add_argument("--file", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        store = CheckpointStore(MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue)))
        if args.command == "latest":
            result = store.latest()
        else:
            try:
                data = json.loads(args.file.read_text(encoding="utf-8"))
            except (ValueError, OSError) as exc:
                raise ReadError("invalid_checkpoint_file") from exc
            result = store.save(args.plan_id, data)
    except (ReadError, ContractError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
