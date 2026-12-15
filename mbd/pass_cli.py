"""Execute shared CLI operations under a durable per-task budget."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

from .budget import PassStore
from .contract import Binding
from .multica import MulticaReader, ReadError

ACTIONS = ("write-design", "save-plan", "read-plan", "start", "context", "checkpoint", "latest", "verify", "handoff", "resume")


def _execute(args, remaining):
    if remaining <= 0:
        return {"error": "time_limit"}, 1
    # The checkout may itself contain a different version of mbd.
    package_root = str(Path(__file__).resolve().parents[1])
    launch = "import sys; sys.path.insert(0, sys.argv.pop(1)); from mbd.cli import main; sys.exit(main())"
    process = subprocess.Popen([sys.executable, "-I", "-c", launch, package_root, *args], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=remaining)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        return {"error": "action_timeout_unknown_outcome"}, 1
    try:
        output = json.loads(stdout or stderr)
        if not isinstance(output, dict):
            raise ValueError()
    except (ValueError, UnicodeError):
        return {"error": "invalid_operation_output"}, 1
    return output, process.returncode


def summarize(output, code):
    result = {"outcome": "ok" if code == 0 and "error" not in output else "failed"}
    if result["outcome"] == "failed":
        blockers = output.get("blockers") or output.get("report", {}).get("blockers") or []
        result["code"] = (output.get("error") or ",".join(blockers)
                          or output.get("report", {}).get("outcome") or "operation_failed")
    commit = (output.get("git", {}).get("commit") or output.get("report", {}).get("commit")
              or output.get("checkpoint", {}).get("git_state", {}).get("commit"))
    design = output.get("design") or output.get("document") or {}
    if not design and all(k in output for k in ("id", "revision", "sha256")):
        design = output
    if design.get("sha256"):
        result["design"] = {k: design[k] for k in ("id", "revision", "sha256")}
    if commit:
        result["commit"] = commit
    for key in ("checkpoint_id", "record_id", "handoff_id", "plan_id", "attempt_id"):
        if output.get(key):
            result[key] = output[key]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("profile", "instance", "workspace", "project", "issue")
    for name in names:
        env = os.environ.get("MBD_" + name.upper())
        parser.add_argument("--" + name, default=env, required=not env)
    commands = parser.add_subparsers(dest="command", required=True)
    begin = commands.add_parser("open")
    begin.add_argument("--key", required=True)
    begin.add_argument("--goal", required=True)
    commands.add_parser("status").add_argument("--pass-id")
    step = commands.add_parser("run")
    step.add_argument("--pass-id", required=True)
    step.add_argument("--operation-id", required=True)
    step.add_argument("action", choices=ACTIONS)
    step.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    rc = 0
    try:
        api = MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue))
        store = PassStore(api)
        if args.command == "open":
            result = store.open(args.key, args.goal)
        elif args.command == "status":
            result = store.status(args.pass_id) if args.pass_id else store.list_status()
        else:
            scope = [part for name in names for part in ("--" + name, getattr(args, name))]
            remaining = store.reserve(args.pass_id, args.operation_id, args.action, args.arguments)
            output, rc = _execute([*scope, args.action, *args.arguments], remaining)
            try:
                state = store.finish(args.pass_id, args.operation_id, summarize(output, rc))
            except ReadError as exc:
                result = {"operation": output, "pass_id": args.pass_id, "operation_id": args.operation_id,
                          "error": "progress_unconfirmed", "cause": str(exc)}
                rc = 1
            else:
                result = {"operation": output, "pass": state}
    except (ReadError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return rc


if __name__ == "__main__":
    sys.exit(main())
