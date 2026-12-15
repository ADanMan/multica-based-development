"""Record ordinary work without claiming the issue or granting approval."""
import argparse
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import re
import sys

from .contract import Binding
from .multica import MulticaReader, ReadError
from .report import append_verified
from .session import canonical_uuid

ISSUE = re.compile(r"[A-Za-z][A-Za-z0-9_]*-[0-9]+")
FIELDS = ("goal", "decisions", "changes", "checks", "blockers", "next")
HEADER = "## MBD work note"
PRIVATE = re.compile(
    r"(?i)(?:\b(?:[\w.-]+[._-])?(?:password|secret|token|api[_-]?key|access[_-]?key)[\"']?\s*[:=]|\bbearer\s+|"
    r"-----BEGIN [^\n]*PRIVATE KEY|\b(?:ghp_|github_pat_|sk-)[\w-]{12,}|"
    r"@\w|/(?:Users|home)/|[A-Z]:[\\/]Users[\\/]|https?://[^/\s]+@)"
)


def summary(value, limit=1200):
    text = " ".join(value.split())
    if not text or len(text) > limit or PRIVATE.search(text):
        raise ReadError("unsafe_or_invalid_summary")
    return text


def create(api, title, goal):
    title, goal = summary(title, 160), summary(goal)
    result = api.create_task(title, goal)
    identifier = result.get("identifier")
    if not isinstance(identifier, str) or not ISSUE.fullmatch(identifier):
        raise ReadError("unknown_outcome")
    reader = MulticaReader(api.profile, replace(api.binding, issue=identifier), api.run)
    try:
        saved = reader.read_task()
        canonical_uuid(saved.get("id"), "invalid_receipt")
    except ReadError as exc:
        raise ReadError("unknown_outcome: " + identifier) from exc
    if (result.get("id") != saved["id"] or saved.get("title") != title
            or saved.get("description") != goal):
        raise ReadError("conflict: " + identifier)
    return "Created and verified in Multica · " + identifier


def brief(api):
    task = api.read_task()
    rows = api.read_roots(task["id"])
    candidates = []
    for row in rows:
        if (not isinstance(row, dict) or row.get("issue_id") != task["id"]
                or not isinstance(row.get("content"), str)
                or not row["content"].startswith(HEADER + "\n")):
            continue
        try:
            created = datetime.fromisoformat(row["created_at"]).astimezone(timezone.utc)
        except (KeyError, ValueError, TypeError) as exc:
            raise ReadError("invalid_response") from exc
        candidates.append((created, canonical_uuid(row.get("id"), "invalid_receipt"), row))
    notes = []
    for _, record_id, row in sorted(candidates, key=lambda x: x[:2])[-5:]:
        if row.get("content_truncated"):
            row = api.read_record(task["id"], record_id)
            if (row.get("issue_id") != task["id"] or row.get("content_truncated")
                    or not isinstance(row.get("content"), str)
                    or not row["content"].startswith(HEADER + "\n")):
                raise ReadError("invalid_response")
        notes.append(row["content"])
    return json.dumps({"issue": api.binding.issue, "title": task["title"],
                       "description": task.get("description", ""), "notes": notes}, ensure_ascii=False)


def note(api, args):
    parts = [f"**{key.title()}** — {summary(getattr(args, key))}" for key in FIELDS]
    body = "\n\n".join([HEADER, *parts])
    issue = canonical_uuid(api.read_task().get("id"), "invalid_receipt")
    key = hashlib.sha256(f"{issue}:{body}".encode()).hexdigest()
    return append_verified(api, issue, body, "mbd-note-" + key)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("profile", "instance", "workspace", "project"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--issue")
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser("new", allow_abbrev=False)
    new.add_argument("--title", required=True)
    new.add_argument("--goal", required=True)
    commands.add_parser("brief")
    update = commands.add_parser("note", allow_abbrev=False)
    for key in FIELDS:
        update.add_argument("--" + key, required=True)
    args = parser.parse_args(argv)
    if args.action == "new":
        if args.issue is not None:
            parser.error("new does not accept an issue")
    elif not ISSUE.fullmatch(args.issue or ""):
        parser.error("use --issue ID before brief or note")
    try:
        api = MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue or "new"))
        if args.action == "new":
            print(create(api, args.title, args.goal))
        elif args.action == "brief":
            print(brief(api))
        else:
            print(note(api, args))
    except ReadError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    return 0
