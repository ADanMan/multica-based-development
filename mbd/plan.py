"""Save scoped implementation plans and read them in another harness."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from .contract import Binding
from .design import index_design
from .multica import UNCERTAIN_WRITE_ERRORS, MulticaReader, ReadError
from .session import canonical_uuid


def text_value(value):
    return isinstance(value, str) and bool(value.strip())


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != {"objective", "constraints", "steps"}:
        raise ReadError("invalid_plan")
    if not text_value(plan["objective"]) or not isinstance(plan["constraints"], list):
        raise ReadError("invalid_plan")
    if not all(map(text_value, plan["constraints"])) or not isinstance(plan["steps"], list) or not plan["steps"]:
        raise ReadError("invalid_plan")
    seen = set()
    for step in plan["steps"]:
        if not isinstance(step, dict) or set(step) != {"id", "result", "criteria", "check"}:
            raise ReadError("invalid_plan")
        if not all(text_value(step[k]) for k in ("id", "result", "check")) or step["id"] in seen:
            raise ReadError("invalid_plan")
        criteria = step["criteria"]
        if not isinstance(criteria, list) or not criteria or not all(map(text_value, criteria)):
            raise ReadError("invalid_plan")
        seen.add(step["id"])


class PlanStore:
    def __init__(self, api):
        self.api = api

    def _scope(self, task):
        return {"instance": self.api.binding.instance.rstrip("/"), "workspace": task["workspace_id"],
                "project": task["project_id"], "issue": task["id"]}

    def save(self, operation_id, document_key, revision, plan, *, history_version=None, sha256=None):
        operation_id = canonical_uuid(operation_id, "invalid_operation")
        validate_plan(plan)
        task = self.api.read_task()
        metadata = task.get("metadata")
        if not isinstance(metadata, dict) or not metadata.get(document_key):
            raise ReadError("missing_document")
        doc = self.api.read_revision(metadata[document_key], revision, history_version=history_version, sha256=sha256)
        record = {"kind": "mbd.plan", "schema_version": 1, "status": "draft",
                  "binding": self._scope(task), "operation_id": operation_id,
                  "design": {"id": doc["id"], "revision": revision, "sha256": doc["sha256"]},
                  "plan": plan}
        index = index_design(doc["content"])
        if index:
            record["design"]["criteria_index"] = index
        content = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if len(content.encode("utf-8")) > 65536:
            raise ReadError("plan_too_large")
        key = hashlib.sha256(f"{task['id']}/{operation_id}".encode()).hexdigest()
        try:
            receipt = self.api.append_record(task["id"], content, "mbd-plan-" + key)
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise
        if receipt.get("content") != content:
            raise ReadError("conflict")
        return self._decode(receipt, task)

    def _decode(self, row, task):
        if row.get("issue_id") != task["id"] or row.get("parent_id") is not None:
            raise ReadError("scope_mismatch")
        if type(row.get("revision")) is not int or row["revision"] != 1:
            raise ReadError("edited_plan")
        try:
            record = json.loads(row["content"])
        except (ValueError, TypeError, KeyError) as exc:
            raise ReadError("invalid_plan_record") from exc
        if (not isinstance(record, dict) or record.get("kind") != "mbd.plan" or
                type(record.get("schema_version")) is not int or record["schema_version"] != 1 or
                record.get("status") != "draft" or record.get("binding") != self._scope(task)):
            raise ReadError("invalid_plan_record")
        canonical_uuid(record.get("operation_id"), "invalid_operation")
        design = record.get("design")
        if not isinstance(design, dict):
            raise ReadError("invalid_design_ref")
        canonical_uuid(design.get("id"), "invalid_design_ref")
        if (type(design.get("revision")) is not int or design["revision"] < 1 or
                not isinstance(design.get("sha256"), str) or not re.fullmatch("[0-9a-f]{64}", design["sha256"])):
            raise ReadError("invalid_design_ref")
        validate_plan(record.get("plan"))
        return {"plan_id": canonical_uuid(row.get("id"), "invalid_receipt"), **{
            k: record[k] for k in ("status", "operation_id", "binding", "design", "plan")}}

    def read(self, plan_id):
        plan_id = canonical_uuid(plan_id, "invalid_plan_id")
        task = self.api.read_task()
        row = self.api.read_record(task["id"], plan_id)
        if row.get("id") != plan_id:
            raise ReadError("invalid_receipt")
        return self._decode(row, task)

    def list_drafts(self):
        task = self.api.read_task()
        result = []
        for row in self.api.read_roots(task["id"]):
            try:
                payload = json.loads(row.get("content", ""))
            except (ValueError, TypeError):
                continue
            if isinstance(payload, dict) and payload.get("kind") == "mbd.plan":
                plan = self._decode(row, task)
                result.append({"plan_id": plan["plan_id"], "objective": plan["plan"]["objective"],
                               "design": plan["design"], "status": plan["status"]})
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("read").add_argument("--plan-id", required=True)
    save = commands.add_parser("save")
    save.add_argument("--operation-id", required=True)
    save.add_argument("--document-key", required=True)
    save.add_argument("--revision", type=int, required=True)
    save.add_argument("--history-version", type=int)
    save.add_argument("--sha256")
    save.add_argument("--file", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        store = PlanStore(MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue)))
        if args.command == "list":
            result = store.list_drafts()
        elif args.command == "read":
            result = store.read(args.plan_id)
        else:
            try:
                data = json.loads(args.file.read_text(encoding="utf-8"))
            except (ValueError, OSError) as exc:
                raise ReadError("invalid_plan_file") from exc
            result = store.save(args.operation_id, args.document_key, args.revision, data,
                                history_version=args.history_version, sha256=args.sha256)
    except ReadError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
