"""Start a Multica-bound session or reconstruct it in a fresh process."""
import argparse
import hashlib
import json
import sys
from uuid import UUID

from .contract import Binding
from .multica import UNCERTAIN_WRITE_ERRORS, MulticaReader, ReadError


def canonical_uuid(value, error):
    try:
        return str(UUID(value))
    except (ValueError, AttributeError, TypeError) as exc:
        raise ReadError(error) from exc


class TaskSession:
    def __init__(self, api: MulticaReader):
        self.api = api

    def _record(self, task, session_id):
        return {"kind": "mbd.session.start", "schema_version": 1, "session_id": session_id,
                "instance": self.api.binding.instance.rstrip("/"), "workspace_id": task["workspace_id"],
                "project_id": task["project_id"], "issue_id": task["id"]}

    def start(self, session_id):
        session_id = canonical_uuid(session_id, "invalid_session")
        task = self.api.read_task()
        record = self._record(task, session_id)
        content = json.dumps(record, sort_keys=True, separators=(",", ":"))
        key = "mbd-start-" + hashlib.sha256(content.encode()).hexdigest()
        try:
            receipt = self.api.append_record(task["id"], content, key)
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise
        if receipt.get("content") != content or receipt.get("issue_id") != task["id"]:
            raise ReadError("conflict")
        return {"attempt_id": canonical_uuid(receipt.get("id"), "invalid_receipt"),
                "issue": task["identifier"], "status": task["status"]}

    def context(self, attempt_id, document_key=None, revision=None, *, history_version=None, sha256=None):
        attempt_id = canonical_uuid(attempt_id, "invalid_attempt")
        task = self.api.read_task()
        receipt = self.api.read_record(task["id"], attempt_id)
        if receipt.get("issue_id") != task["id"] or receipt.get("parent_id") is not None:
            raise ReadError("scope_mismatch")
        try:
            record = json.loads(receipt["content"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ReadError("invalid_session_record") from exc
        if not isinstance(record, dict) or type(record.get("schema_version")) is not int:
            raise ReadError("invalid_session_record")
        expected = self._record(task, canonical_uuid(record.get("session_id"), "invalid_session_record"))
        if record != expected:
            raise ReadError("scope_mismatch")
        result = {"attempt_id": attempt_id,
                  "task": {k: task[k] for k in ("id", "identifier", "title", "description", "status")}}
        if document_key is not None:
            metadata = task.get("metadata")
            if not isinstance(metadata, dict) or not metadata.get(document_key):
                raise ReadError("missing_document")
            result["document"] = self.api.read_revision(metadata[document_key], revision,
                                                        history_version=history_version, sha256=sha256)
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start")
    start.add_argument("--session-id", required=True)
    context = commands.add_parser("context")
    context.add_argument("--attempt-id", required=True)
    context.add_argument("--document-key")
    context.add_argument("--revision", type=int)
    context.add_argument("--history-version", type=int)
    context.add_argument("--sha256")
    args = parser.parse_args(argv)
    try:
        binding = Binding(args.instance, args.workspace, args.project, args.issue)
        session = TaskSession(MulticaReader(args.profile, binding))
        if args.command == "start":
            result = session.start(args.session_id)
        else:
            if (args.document_key is None) != (args.revision is None):
                parser.error("--document-key and --revision must be used together")
            if not args.document_key and (args.sha256 or args.history_version is not None):
                parser.error("document verification requires --document-key and --revision")
            result = session.context(args.attempt_id, args.document_key, args.revision,
                                     history_version=args.history_version, sha256=args.sha256)
    except ReadError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
