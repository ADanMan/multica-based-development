"""Durable, revision-checked limits for one autonomous pass on a Multica task."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from .multica import ReadError, UNCERTAIN_WRITE_ERRORS
from .session import canonical_uuid

MAX_OPERATIONS = 10
MAX_SECONDS = 1200


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class PassStore:
    def __init__(self, api, now=None):
        self.api = api
        self.now = now or (lambda: datetime.now(timezone.utc))

    def open(self, key, goal):
        key = canonical_uuid(key, "invalid_pass_key")
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 500:
            raise ReadError("invalid_goal")
        task = self.api.read_task()
        data = {"kind":"mbd.pass", "schema_version":1, "key":key, "goal":goal, "operations":[]}
        try:
            row = self.api.append_record(task["id"], encode(data), f"mbd-pass-{task['id']}-{key}")
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise
        status = self.status(row["id"])
        if status["key"] != key or status["goal"] != goal:
            raise ReadError("conflict")
        return status

    def _read(self, rid):
        rid = canonical_uuid(rid, "invalid_pass_id")
        issue_id = self.api.read_task()["id"]
        row = self.api.read_record(issue_id, rid)
        if row.get("id") != rid or row.get("issue_id") != issue_id or row.get("parent_id") is not None:
            raise ReadError("scope_mismatch")
        try:
            data = json.loads(row["content"])
            start = datetime.fromisoformat(row["created_at"])
            if (data["kind"] != "mbd.pass" or type(data["schema_version"]) is not int or data["schema_version"] != 1
                    or not isinstance(data["operations"], list) or start.tzinfo is None):
                raise ValueError()
            remaining = max(0, min(MAX_SECONDS, MAX_SECONDS - (self.now() - start).total_seconds()))
        except (KeyError, TypeError, ValueError) as exc:
            raise ReadError("invalid_pass_record") from exc
        return row, data, remaining

    @staticmethod
    def _stop(ops, remaining):
        if ops and ops[-1].get("result", {}).get("code") in {"denied", "conflict", "scope_mismatch", "unknown_outcome", "action_timeout_unknown_outcome"}:
            code = ops[-1]["result"]["code"]
            return code, f"Resolve {code} before starting another pass."
        if len(ops) >= 2:
            a, b = ops[-2:]
            if (a["input_digest"] == b["input_digest"] and "result" in a and a["result"] == b.get("result")
                    and a["result"]["outcome"] == "failed"):
                return "repeated_failure", f"Resolve {a['result'].get('code', 'failure')} or provide new evidence."
        if remaining <= 0:
            return "time_limit", "Review the recorded progress before starting another timed pass."
        if len(ops) >= MAX_OPERATIONS and "result" in ops[-1]:
            return "operation_limit", "Review the recorded progress before starting another operation budget."
        if ops and "result" not in ops[-1]:
            return "operation_in_progress", "Reconcile the pending operation before retrying."
        return None, None

    def status(self, rid):
        row, data, remaining = self._read(rid)
        blocker, condition = self._stop(data["operations"], remaining)
        return {**data, "pass_id":row["id"], "seconds_remaining":remaining,
                "blocker":blocker, "resume_condition":condition}

    def list_status(self):
        result = []
        for row in self.api.read_roots(self.api.read_task()["id"]):
            try:
                record = json.loads(row.get("content", ""))
            except (ValueError, TypeError):
                continue
            if isinstance(record, dict) and record.get("kind") == "mbd.pass":
                result.append(self.status(row["id"]))
        return result

    def _persist(self, row, data):
        content = encode(data)
        try:
            self.api.update_comment(row["id"], row["revision"], content)
        except ReadError as exc:
            if str(exc) not in UNCERTAIN_WRITE_ERRORS and str(exc) != "conflict":
                raise
        try:
            current, _, remaining = self._read(row["id"])
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise
        if current["content"] != content:
            raise ReadError("unknown_outcome" if current["revision"] == row["revision"] else "conflict")
        return remaining

    def reserve(self, rid, operation_id, action, args):
        operation_id = canonical_uuid(operation_id, "invalid_operation")
        row, data, remaining = self._read(rid)
        ops = data["operations"]
        blocker, _ = self._stop(ops, remaining)
        if blocker:
            raise ReadError(blocker)
        if any(op["id"] == operation_id for op in ops):
            raise ReadError("operation_already_recorded")
        digest = hashlib.sha256(encode([action, args]).encode()).hexdigest()
        ops.append({"id":operation_id, "action":action, "input_digest":digest, "reservation":str(uuid4()),
                    "started_at":self.now().isoformat()})
        return self._persist(row, data)

    def finish(self, rid, operation_id, result):
        operation_id = canonical_uuid(operation_id, "invalid_operation")
        row, data, _ = self._read(rid)
        ops = data["operations"]
        if not ops or ops[-1]["id"] != operation_id:
            raise ReadError("operation_mismatch")
        if "result" in ops[-1]:
            if ops[-1]["result"] != result:
                raise ReadError("conflict")
        else:
            ops[-1]["result"] = result
            if "started_at" in ops[-1]:
                elapsed = self.now() - datetime.fromisoformat(ops[-1]["started_at"])
                ops[-1]["duration_ms"] = max(0, round(elapsed.total_seconds() * 1000))
            self._persist(row, data)
        return self.status(rid)
