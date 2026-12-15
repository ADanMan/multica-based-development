"""Run an operator-selected unittest on the receiver and verify its Git state."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from .checkpoint import CheckpointStore
from .contract import Binding, ContractError
from .multica import UNCERTAIN_WRITE_ERRORS, MulticaReader, ReadError
from .session import canonical_uuid
from .git_state import GitStateError, verify_target


class EvidenceError(ValueError):
    pass


def _select(policy, checkout, check_id):
    path = Path(policy).resolve()
    if path.is_relative_to(checkout):
        raise EvidenceError("policy_inside_checkout")
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        allowed = Path(config["checkout"])
        checks = config["checks"]
        if not allowed.is_absolute() or allowed.resolve() != checkout:
            raise EvidenceError("checkout_mismatch")
        if check_id not in checks:
            raise EvidenceError("unknown_check")
        criterion, test = checks[check_id]["criterion"], checks[check_id]["unittest"]
    except (KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        raise EvidenceError("invalid_policy") from exc
    if (not isinstance(criterion, str) or not criterion.strip() or not isinstance(test, str)
            or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,}", test)):
        raise EvidenceError("invalid_policy")
    return criterion, test


def run_check(check_id, checkout, expected_commit, policy):
    checkout = Path(checkout).resolve()
    criterion, test = _select(policy, checkout, check_id)
    before = verify_target(checkout, expected_commit)
    report = {"criterion": criterion, "check": check_id, "test": test, "commit": before["commit"],
              "expected_commit": expected_commit, "executed": False, "accepted": False,
              "outcome": "unknown", "exit_code": None, "blockers": before["blockers"]}
    if before["commit"] != expected_commit:
        return report
    with tempfile.TemporaryDirectory() as tmp:
        receipt = Path(tmp) / "result.json"
        runner = Path(__file__).with_name("_unittest_runner.py").resolve()
        try:
            process = subprocess.run([sys.executable, "-I", "-B", str(runner), test, str(receipt)],
                                     cwd=checkout, env={"PATH": os.defpath, "HOME": tmp, "TMPDIR": tmp},
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, timeout=60)
        except subprocess.TimeoutExpired:
            report.update(executed=True, blockers=[*report["blockers"], "test_timeout"])
            return report
        report.update(executed=True, exit_code=process.returncode)
        try:
            result = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {}
        if isinstance(result, dict) and result.get("test") == test:
            outcome = result.get("outcome")
            if outcome in ("passed", "failed", "skipped", "unknown") and (outcome == "passed") == (process.returncode == 0):
                report["outcome"] = outcome
    after = verify_target(checkout, expected_commit)
    report["blockers"] = list(dict.fromkeys([*before["blockers"], *after["blockers"]]))
    report["accepted"] = not report["blockers"] and report["outcome"] == "passed"
    return report


def verify_checkpoint(api, points, check_id, checkout, policy):
    task = api.read_task()
    latest = points.latest()
    point = latest["checkpoint"]
    plan = points.plans.read(latest["plan_id"])
    criteria = {item["criterion"] for item in point["evidence"]}
    for step in plan["plan"]["steps"]:
        if step["id"] == point["step"]:
            criteria.update(step["criteria"])
    criterion, _ = _select(policy, Path(checkout).resolve(), check_id)
    if criterion not in criteria:
        raise EvidenceError("unrelated_criterion")
    report = run_check(check_id, checkout, point["git_state"]["commit"], policy)
    if points.latest()["checkpoint_id"] != latest["checkpoint_id"]:
        raise ReadError("stale_checkpoint")
    record = {"kind": "mbd.verification", "schema_version": 1, "checkpoint_id": latest["checkpoint_id"],
              "issue_id": task["id"], "plan_id": latest["plan_id"], "report": report}
    content = json.dumps(record, sort_keys=True, separators=(",", ":"))
    key = "mbd-verification-" + hashlib.sha256(content.encode()).hexdigest()
    try:
        row = api.append_record(task["id"], content, key)
    except ReadError as exc:
        if str(exc) in UNCERTAIN_WRITE_ERRORS:
            raise ReadError("unknown_outcome") from exc
        raise
    if (row.get("issue_id") != task["id"] or row.get("content") != content or row.get("parent_id") is not None
            or type(row.get("revision")) is not int or row["revision"] != 1):
        raise ReadError("conflict")
    return {"record_id": canonical_uuid(row.get("id"), "invalid_receipt"), **record}


def scoped_main(argv=None):
    parser = argparse.ArgumentParser(description="Reproduce a task check at its checkpoint commit.")
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    verify = parser.add_subparsers(dest="command", required=True).add_parser("verify")
    verify.add_argument("--checkout", type=Path, required=True)
    verify.add_argument("--check", required=True)
    verify.add_argument("--policy", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        api = MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue))
        result = verify_checkpoint(api, CheckpointStore(api), args.check, args.checkout, args.policy)
    except (EvidenceError, GitStateError, ContractError, ReadError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["report"]["accepted"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", required=True)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--policy", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = run_check(args.check, args.checkout, args.commit, args.policy)
    except (EvidenceError, GitStateError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
