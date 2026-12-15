from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import unittest
from uuid import uuid4

from mbd.budget import PassStore
from mbd.multica import ReadError


class Issue:
    def __init__(self):
        self.rows = {}
        self.replies = {}
        self.now = datetime.now(timezone.utc)

    def read_task(self):
        return {"id": "issue"}

    def append_record(self, issue, content, key):
        if key in self.replies:
            return deepcopy(self.replies[key])
        row = dict(id=str(uuid4()), issue_id=issue, content=content, revision=1, parent_id=None,
                   created_at=self.now.isoformat())
        self.rows[row["id"]] = row
        self.replies[key] = deepcopy(row)
        return deepcopy(row)

    def read_record(self, issue, rid):
        return deepcopy(self.rows[rid])

    def update_comment(self, rid, revision, content):
        row = self.rows[rid]
        if row["revision"] != revision:
            raise ReadError("conflict")
        row.update(revision=revision+1, content=content)

    def read_roots(self, issue):
        return list(self.rows.values())


class PassTests(unittest.TestCase):
    def setUp(self):
        self.api = Issue()
        self.store = PassStore(self.api, now=lambda: self.api.now)
        self.key = str(uuid4())
        self.rid = self.store.open(self.key, "Check CSV-02")["pass_id"]

    def run_one(self, outcome):
        op = str(uuid4())
        self.store.reserve(self.rid, op, "verify", ["--check", "csv"])
        return self.store.finish(self.rid, op, outcome)

    def test_finish_accepts_uuidgen_format(self):
        op = str(uuid4()).upper()
        self.store.reserve(self.rid, op, "read-plan", [])
        state = self.store.finish(self.rid, op, {"outcome": "ok"})
        self.assertEqual(state["operations"][0]["id"], op.lower())
        self.assertEqual(state["operations"][0]["result"], {"outcome": "ok"})

    def test_operation_budget(self):
        for _ in range(10):
            status = self.run_one({"outcome": "ok"})
        self.assertEqual(status["blocker"], "operation_limit")
        with self.assertRaisesRegex(ReadError, "operation_limit"):
            self.store.reserve(self.rid, str(uuid4()), "verify", [])
        self.assertEqual(len(status["operations"]), 10)

    def test_expired_does_not_start_operation(self):
        self.api.now += timedelta(minutes=20)
        with self.assertRaisesRegex(ReadError, "time_limit"):
            self.store.reserve(self.rid, str(uuid4()), "verify", [])
        self.assertEqual(self.store.status(self.rid)["operations"], [])

    def test_same_failure_and_cold_recovery(self):
        self.run_one({"outcome":"failed", "code":"missing_check", "commit":"abc"})
        self.run_one({"outcome":"failed", "code":"missing_check", "commit":"abc"})
        status = PassStore(self.api).list_status()[0]
        self.assertEqual(status["blocker"], "repeated_failure")
        self.assertIn("missing_check", status["resume_condition"])
        self.assertEqual(len(status["operations"]), 2)
        self.assertEqual(self.store.open(self.key, "Check CSV-02")["blocker"], "repeated_failure")

    def test_pending_and_different_observation(self):
        pending = str(uuid4())
        self.store.reserve(self.rid, pending, "verify", [])
        with self.assertRaisesRegex(ReadError, "operation_in_progress"):
            self.store.reserve(self.rid, str(uuid4()), "context", [])
        self.store.finish(self.rid, pending, {"outcome":"failed", "code":"x","commit":"a"})
        self.assertIsNone(self.run_one({"outcome":"failed", "code":"x","commit":"b"})["blocker"])

    def test_done_result_does_not_launch_twice(self):
        op = str(uuid4())
        self.store.reserve(self.rid, op, "context", [])
        self.store.finish(self.rid, op, {"outcome":"ok"})
        with self.assertRaisesRegex(ReadError, "operation_already_recorded"):
            self.store.reserve(self.rid, op, "context", [])
        self.assertEqual(len(self.store.finish(self.rid, op, {"outcome":"ok"})["operations"]), 1)

    def test_permission_denial_stops_immediately(self):
        status = self.run_one({"outcome":"failed", "code":"denied"})
        self.assertEqual(status["blocker"], "denied")

    def test_summary_tracks_new_design_version(self):
        from mbd.pass_cli import summarize
        def report(revision):
            return summarize({"blockers":["approval_required"], "design":{"id":"D", "revision":revision,
                              "sha256":str(revision)}, "git":{"commit":"abc"}}, 1)
        self.run_one(report(1))
        self.assertIsNone(self.run_one(report(2))["blocker"])

    def test_duration_survives_cold_read(self):
        op = str(uuid4())
        self.store.reserve(self.rid, op, "verify", [])
        self.api.now += timedelta(seconds=4)
        self.store.finish(self.rid, op, {"outcome": "ok", "commit":"a"})
        logged = PassStore(self.api).status(self.rid)["operations"][-1]
        self.assertEqual(logged["duration_ms"], 4000)
        self.assertIn("started_at", logged)
