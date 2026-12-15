from pathlib import Path
import tempfile
import unittest

from examples.roundtrip import run


class DemoTests(unittest.TestCase):
    def test_roundtrip_before_and_after_fix(self):
        for fixed in (False, True):
            with self.subTest(fixed=fixed), tempfile.TemporaryDirectory() as tmp:
                result = run(Path(tmp), fixed)
                self.assertEqual(len({s["handoff"] for s in result["steps"]}), 2)
                for step in result["steps"]:
                    self.assertEqual(step["revision"], 3)
                    order, empty = step["reports"]
                    self.assertTrue(order["accepted"])
                    self.assertEqual(empty["accepted"], fixed)
                    self.assertEqual(empty["outcome"], "passed" if fixed else "failed")
                    self.assertEqual(empty["commit"], result["commit"])
