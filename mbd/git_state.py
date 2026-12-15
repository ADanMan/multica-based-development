"""Inspect local code availability before a cross-machine handoff."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


class GitStateError(ValueError):
    pass


def _git(path, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
               GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=path,
                              env=env, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise GitStateError("git_timeout") from exc
    except OSError as exc:
        raise GitStateError("git_unavailable") from exc


def inspect_checkout(path):
    tree = _git(path, "rev-parse", "--is-inside-work-tree")
    if tree.returncode or tree.stdout.strip() != b"true":
        raise GitStateError("not_a_checkout")
    head = _git(path, "rev-parse", "--verify", "HEAD^{commit}")
    if head.returncode:
        raise GitStateError("missing_head")
    status = _git(path, "status", "--porcelain=v1", "-z", "--no-renames",
                  "--untracked-files=all", "--ignore-submodules=none")
    if status.returncode:
        raise GitStateError("status_unavailable")
    return {"commit": head.stdout.decode("ascii").strip(),
            "local_changes": [os.fsdecode(item) for item in status.stdout.split(b"\0") if item]}


def verify_target(path, commit):
    if not isinstance(commit, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit):
        raise GitStateError("invalid_commit")
    state = inspect_checkout(path)
    blockers = []
    if state["commit"] != commit:
        obj = _git(path, "cat-file", "-t", commit)
        blockers.append("wrong_head" if obj.returncode == 0 and obj.stdout.strip() == b"commit"
                        else "missing_commit")
    if state["local_changes"]:
        blockers.append("dirty_checkout")
    return {**state, "expected_commit": commit, "blockers": blockers, "ready": not blockers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--commit", help="Require a clean checkout at this exact commit.")
    args = parser.parse_args()
    try:
        result = (inspect_checkout(args.checkout) if args.commit is None
                  else verify_target(args.checkout, args.commit))
    except GitStateError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result.get("ready", True) else 1


if __name__ == "__main__":
    sys.exit(main())
