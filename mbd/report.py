"""Show recorded verification outcomes for the latest checkpoint."""
import argparse
import hashlib
import json
import re
import sys

from .checkpoint import CheckpointStore
from .contract import Binding, ContractError
from .multica import MulticaReader, ReadError, UNCERTAIN_WRITE_ERRORS
from .session import canonical_uuid


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate field")
    return fields


def _outcome(result):
    outcome = result.get("outcome")
    code = result.get("exit_code")
    blockers = result.get("blockers")
    if (result.get("executed") is not True or type(result.get("accepted")) is not bool
            or not isinstance(result.get("check"), str) or not result["check"].strip()
            or not isinstance(result.get("test"), str)
            or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,}", result["test"])
            or not isinstance(blockers, list) or not all(isinstance(b, str) and b.strip() for b in blockers)
            or outcome not in ("passed", "failed", "skipped", "unknown")):
        return "invalid"
    if outcome == "unknown" and code is None and not result["accepted"]:
        return "unknown"
    if type(code) is not int or result["accepted"] != (outcome == "passed" and not blockers):
        return "invalid"
    if outcome == "passed":
        if code != 0:
            return "invalid"
        return "blocked" if blockers else "passed"
    return outcome if code != 0 or outcome == "unknown" else "invalid"


def _collect(rows, issue_id, latest, commit, results):
    for row in rows:
        if (not isinstance(row, dict) or row.get("issue_id") != issue_id or row.get("parent_id") is not None
                or type(row.get("revision")) is not int or row["revision"] != 1):
            continue
        try:
            canonical_uuid(row.get("id"), "invalid_receipt")
            record = json.loads(row.get("content"), object_pairs_hook=_unique_fields)
        except (ValueError, TypeError, ReadError):
            continue
        if (not isinstance(record, dict) or record.get("kind") != "mbd.verification"
                or type(record.get("schema_version")) is not int or record["schema_version"] != 1
                or record.get("issue_id") != issue_id or record.get("plan_id") != latest["plan_id"]
                or record.get("checkpoint_id") != latest["checkpoint_id"]):
            continue
        result = record.get("report")
        if (not isinstance(result, dict) or result.get("commit") != commit
                or result.get("expected_commit") != commit):
            continue
        criterion = result.get("criterion")
        if isinstance(criterion, str) and criterion in results:
            results[criterion].add(_outcome(result))


def _summary(outcomes):
    if not outcomes:
        return "open"
    return next(iter(outcomes)) if len(outcomes) == 1 else "conflict"


def _cell(value):
    return re.sub(r"([^\w\s-])", r"\\\1", " ".join(value.split()))


def _snapshot(api):
    points = CheckpointStore(api)
    latest = points.latest()
    point = latest["checkpoint"]
    plan = points.plans.read(latest["plan_id"])
    step = next((s for s in plan["plan"]["steps"] if s["id"] == point["step"]), None)
    if step is None or point["design_ref"] != {k: plan["design"][k] for k in ("id", "revision")}:
        raise ReadError("plan_mismatch")

    commit = point["git_state"]["commit"]
    sender = {criterion: set() for criterion in step["criteria"]}
    for item in point["evidence"]:
        outcomes = sender.setdefault(item["criterion"], set())
        if item["commit"] == commit:
            outcomes.add(item["outcome"])
    results = {criterion: set() for criterion in sender}
    issue_id = plan["binding"]["issue"]
    _collect(api.read_roots(issue_id), issue_id, latest, commit, results)

    if points.latest()["checkpoint_id"] != latest["checkpoint_id"]:
        raise ReadError("stale_checkpoint")

    lines = ["# Verification report", "", f"Step {_cell(point['step'])} at `{commit[:12]}`", "",
             "| Criterion | Verification | Sender evidence |", "| --- | --- | --- |"]
    for criterion, outcomes in results.items():
        lines.append(f"| {_cell(criterion)} | {_summary(outcomes)} | {_summary(sender[criterion])} |")
    lines.extend(["", "Informational only. This report grants no approval and claims no task."])
    return issue_id, latest["checkpoint_id"], "\n".join(lines)


def render(api):
    return _snapshot(api)[2]


def share(api):
    """Append one Markdown snapshot and confirm the exact text through a fresh read."""
    issue, checkpoint, body = _snapshot(api)
    digest = hashlib.sha256(f"{issue}:{checkpoint}:{body}".encode()).hexdigest()
    return append_verified(api, issue, body, "mbd-report-" + digest)


def append_verified(api, issue, body, key):
    try:
        row = api.append_record(issue, body, key)
        record_id = canonical_uuid(row.get("id"), "invalid_receipt")
        saved = api.read_record(issue, record_id)
    except ReadError as exc:
        if str(exc) in UNCERTAIN_WRITE_ERRORS or str(exc) == "missing_record":
            raise ReadError("unknown_outcome") from exc
        raise
    for item in (row, saved):
        if (item.get("id") != record_id or item.get("issue_id") != issue
                or item.get("content") != body or item.get("parent_id") is not None
                or type(item.get("revision")) is not int or item["revision"] != 1):
            raise ReadError("conflict")
    return f"Saved and verified in Multica · {api.binding.issue}\n\n{body}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog="Example: mbd --issue DEMO-12 report")
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("command", choices=["report", "share-report"])
    args = parser.parse_args(argv)
    try:
        api = MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue))
        print(share(api) if args.command == "share-report" else render(api))
    except (ContractError, ReadError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    return 0
