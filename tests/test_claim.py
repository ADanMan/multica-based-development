import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from mbd.claim import ClaimStore
from mbd.multica import ReadError


class MemoryIssue:
    def __init__(self):
        self.lock = threading.Lock()
        self.task = {"id":"issue", "description":"Original\n\nHuman note.", "description_revision":0}
        self.lose = False
        self.barrier = None

    def read_task(self):
        with self.lock:
            return self.task.copy()

    def update_description(self, issue_id, version, text):
        if self.barrier:
            self.barrier.wait(timeout=3)
        with self.lock:
            if version != self.task["description_revision"]:
                raise ReadError("conflict")
            self.task.update(description=text, description_revision=version+1)
            if self.lose:
                raise ReadError("timeout")


class ClaimTests(unittest.TestCase):
    def setUp(self):
        self.api = MemoryIssue()
        self.store = ClaimStore(self.api)
        self.point = str(uuid4())
        self.owner = str(uuid4())

    def test_concurrent_claim(self):
        self.store.prepare(self.point)
        self.api.barrier = threading.Barrier(2)
        def claim(actor):
            try:
                return self.store.acquire(self.point, actor)
            except ReadError as exc:
                return str(exc)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(claim, (self.owner,str(uuid4()))))
        self.assertEqual(results.count("claimed_elsewhere"), 1)
        winner = next(r for r in results if r != "claimed_elsewhere")
        self.assertEqual(claim(winner), winner)
        self.assertTrue(self.api.task["description"].startswith("Original\n\nHuman note."))

    def test_no_reset_and_timeout(self):
        self.store.prepare(self.point)
        self.api.lose = True
        self.assertEqual(self.store.acquire(self.point, self.owner), self.owner)
        self.store.prepare(self.point)
        with self.assertRaisesRegex(ReadError, "claimed_elsewhere"):
            self.store.acquire(self.point, str(uuid4()))

    def test_missing_slot(self):
        with self.assertRaisesRegex(ReadError, "claim_not_prepared"):
            self.store.acquire(self.point, self.owner)
