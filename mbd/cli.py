"""Shared command entry point for terminal-based harnesses."""
import argparse
import os
import sys

from . import checkpoint, design, evidence, plan, report, session, transfer, work


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    names = ("profile", "instance", "workspace", "project", "issue")
    for name in names:
        parser.add_argument("--" + name, default=None if name == "issue" else os.environ.get("MBD_" + name.upper()))
    operations = {"write-design": (design.main, "write-design"), "start": (session.main, "start"), "context": (session.main, "context"),
                  "save-plan": (plan.main, "save"), "read-plan": (plan.main, "read"),
                  "checkpoint": (checkpoint.main, "save"), "latest": (checkpoint.main, "latest"),
                  "verify": (evidence.scoped_main, "verify"),
                  "report": (report.main, "report"),
                  "share-report": (report.main, "share-report"),
                  "handoff": (transfer.main, "handoff"), "resume": (transfer.main, "resume")}
    operations.update({name: (work.main, name) for name in ("new", "brief", "note")})
    parser.add_argument("operation", choices=operations)
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.issue is None and operations[args.operation][0] is not work.main:
        args.issue = os.environ.get("MBD_ISSUE")
    scope = []
    for name in names:
        value = getattr(args, name)
        if value is not None:
            scope.extend(["--" + name, value])
    run, command = operations[args.operation]
    return run([*scope, command, *args.arguments])


if __name__ == "__main__":
    sys.exit(main())
