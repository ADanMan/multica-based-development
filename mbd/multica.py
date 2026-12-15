"""Read a scoped issue and an exact linked document version through Multica CLI."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from uuid import UUID

from .contract import Binding


UNCERTAIN_WRITE_ERRORS = frozenset({"timeout", "cli_error", "invalid_response", "server_unreachable"})


class ReadError(ValueError):
    """Stable failure code suitable for returning to a harness."""


def run_cli(argv):
    env = {k: v for k, v in os.environ.items() if not k.startswith("MULTICA_")}
    return subprocess.run(argv, capture_output=True, check=True, text=True,
                          timeout=20, env=env).stdout


class MulticaReader:
    def __init__(self, profile: str, binding: Binding, run=run_cli):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", profile):
            raise ReadError("invalid_profile")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", binding.issue):
            raise ReadError("invalid_issue")
        self.binding = binding
        self.profile = profile
        self.prefix = ["multica", "--profile", profile]
        self.run = run
        self._verified = False

    def _execute(self, args):
        try:
            return self.run(self.prefix + args)
        except subprocess.CalledProcessError as exc:
            message = (exc.stderr or "").lower()
            if any(s in message for s in ("unauthorized", "forbidden", "permission denied",
                                          "not logged in", "not authenticated", "401", "403")):
                raise ReadError("denied") from exc
            if "could not reach the multica server" in message:
                raise ReadError("server_unreachable") from exc
            if "not found" in message:
                raise ReadError("not_found") from exc
            raise ReadError("cli_error") from exc
        except subprocess.TimeoutExpired as exc:
            raise ReadError("timeout") from exc
        except OSError as exc:
            raise ReadError("cli_unavailable") from exc

    def _check_profile(self):
        if self._verified:
            return
        config = self._execute(["config", "show"])
        server = re.search(r"^server_url:[ \t]*(\S+)[ \t]*$", config, re.MULTILINE)
        if not server:
            raise ReadError("invalid_response")
        if server[1].rstrip("/") != self.binding.instance.rstrip("/"):
            raise ReadError("scope_mismatch")

        self._verified = True

    def _json(self, *args, expected=dict):
        self._check_profile()
        command = ["--server-url", self.binding.instance, "--workspace-id",
                   self.binding.workspace, *args, "--output", "json"]
        try:
            raw = self._execute(command)
        except ReadError as exc:
            # One retry for slow project and issue reads. Never replay a mutation.
            if str(exc) != "timeout" or not (args[:2] in (("project", "get"), ("issue", "get"))
                                              or args[:3] == ("issue", "comment", "list")):
                raise
            raw = self._execute(command)
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise ReadError("invalid_response") from exc
        if not isinstance(data, expected):
            raise ReadError("invalid_response")
        return data

    def actor_role(self, user_id):
        members = self._json("workspace", "member", "list", expected=list)
        roles = [row.get("role") for row in members if isinstance(row, dict)
                 and row.get("user_id") == user_id and row.get("workspace_id") == self.binding.workspace]
        if len(roles) > 1:
            raise ReadError("ambiguous_member")
        return roles[0] if roles else None

    def update_description(self, issue_id, revision, description):
        return self._json("issue", "update", issue_id, "--description-base-revision", str(revision),
                          "--description", description)

    def update_comment(self, record_id, revision, content):
        return self._json("issue", "comment", "update", record_id, "--expected-revision", str(revision),
                          "--content", content)

    def append_record(self, issue_id, content, key):
        return self._json("issue", "comment", "add", issue_id, "--content", content,
                          "--idempotency-key", key)

    def read_roots(self, issue_id):
        return self._json("issue", "comment", "list", issue_id, "--roots-only", expected=list)

    def read_record(self, issue_id, record_id):
        rows = self._json("issue", "comment", "list", issue_id, "--thread", record_id,
                          "--full", expected=list)
        for row in rows:
            if isinstance(row, dict) and row.get("id") == record_id:
                return row
        raise ReadError("missing_record")

    def create_task(self, title, goal):
        project = self._json("project", "get", self.binding.project)
        if (project.get("id") != self.binding.project or
                project.get("workspace_id") != self.binding.workspace or project.get("archived_at")):
            raise ReadError("scope_mismatch")
        try:
            return self._json("issue", "create", "--project", self.binding.project,
                              "--title", title, "--description", goal)
        except ReadError as exc:
            if str(exc) in UNCERTAIN_WRITE_ERRORS:
                raise ReadError("unknown_outcome") from exc
            raise

    def read_task(self):
        task = self._json("issue", "get", self.binding.issue)
        if (task.get("workspace_id") != self.binding.workspace or
                task.get("project_id") != self.binding.project or
                self.binding.issue not in (task.get("id"), task.get("identifier"))):
            raise ReadError("scope_mismatch")
        if "description" in task and task["description"] is None:
            task["description"] = ""
        return task

    def read_current(self, doc_id: str):
        try:
            UUID(doc_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ReadError("invalid_document") from exc
        current = self._json("doc", "get", doc_id)
        if current.get("id") != doc_id or current.get("workspace_id") != self.binding.workspace:
            raise ReadError("scope_mismatch")
        head = current.get("revision")
        if type(head) is not int or head < 1:
            raise ReadError("invalid_response")
        if not isinstance(current.get("content"), str):
            raise ReadError("invalid_response")
        return current

    def read_revision(self, doc_id: str, revision: int, *, history_version=None, sha256=None):
        if type(revision) is not int or revision < 1:
            raise ReadError("invalid_revision")
        if history_version is not None and (type(history_version) is not int or history_version < 1):
            raise ReadError("invalid_history_version")
        if sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", sha256):
            raise ReadError("invalid_digest")
        current = self.read_current(doc_id)
        head = current["revision"]
        if revision == head:
            content = current.get("content")
        else:
            if revision > head or history_version is None or sha256 is None:
                raise ReadError("revision_unavailable")
            row = self._json("doc", "history", doc_id, "--version", str(history_version))
            if (row.get("doc_id") != doc_id or type(row.get("number")) is not int or
                    row["number"] != history_version):
                raise ReadError("invalid_response")
            content = row.get("content")
        if not isinstance(content, str):
            raise ReadError("invalid_response")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if sha256 is not None and sha256 != digest:
            raise ReadError("digest_mismatch")
        return {"id": doc_id, "revision": revision, "sha256": digest, "content": content}

    def write_design(self, document_key, doc_id, base_revision, content):
        task = self.read_task()
        metadata = task.get("metadata")
        if not isinstance(metadata, dict) or metadata.get(document_key) != doc_id:
            raise ReadError("scope_mismatch")
        if type(base_revision) is not int or base_revision < 1 or not isinstance(content, str):
            raise ReadError("invalid_revision")
        current = self.read_current(doc_id)
        if current["revision"] != base_revision:
            raise ReadError("conflict")
        if current["content"] != content:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as draft:
                draft.write(content)
                draft.flush()
                try:
                    self._json("doc", "update", doc_id, "--base-revision", str(base_revision),
                               "--content-file", draft.name)
                except ReadError as exc:
                    if str(exc) not in UNCERTAIN_WRITE_ERRORS:
                        raise
            try:
                current = self.read_current(doc_id)
            except ReadError as exc:
                if str(exc) in UNCERTAIN_WRITE_ERRORS:
                    raise ReadError("unknown_outcome") from exc
                raise
            if current["content"] != content:
                raise ReadError("conflict" if current["revision"] != base_revision else "unknown_outcome")
        return {"id": doc_id, "revision": current["revision"],
                "sha256": hashlib.sha256(content.encode()).hexdigest()}

    def read_linked(self, key: str, revision: int, *, history_version=None, sha256=None):
        if type(revision) is not int or revision < 1:
            raise ReadError("invalid_revision")
        task = self.read_task()
        metadata = task.get("metadata")
        if not isinstance(metadata, dict) or not metadata.get(key):
            raise ReadError("missing_document")
        return {"task": task, "document": self.read_revision(metadata[key], revision,
                                                            history_version=history_version, sha256=sha256)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "instance", "workspace", "project", "issue", "document-key"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--revision", required=True, type=int)
    parser.add_argument("--history-version", type=int)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    try:
        binding = Binding(args.instance, args.workspace, args.project, args.issue)
        result = MulticaReader(args.profile, binding).read_linked(
            args.document_key, args.revision, history_version=args.history_version, sha256=args.sha256)
    except ReadError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
