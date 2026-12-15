import unittest
from mbd.context import build_context
from mbd.contract import ContractError
from tests.test_contract import fixture


class ContextTests(unittest.TestCase):
    def test_clean_session(self):
        data = fixture()
        row = data["criteria"][0]
        data["criteria"].insert(0, dict(row, text="foreign", binding=dict(row["binding"], project="other")))
        result = build_context(data, "empty-export")
        self.assertEqual(result["criteria"], [{"id": "CSV-02", "text": row["text"]}])
        for key in ("constraints", "approval_ref", "plan"):
            self.assertEqual(result[key], data[key])
        self.assertEqual(result["design_ref"], {"id": "D", "revision": 4})

    def test_missing_criterion(self):
        data = fixture()
        data["criteria"] = []
        with self.assertRaisesRegex(ContractError, "missing_criterion"):
            build_context(data, "empty-export")

    def test_revision_and_requested_step(self):
        data = fixture()
        data["plan"]["review"] = ["CSV-02"]
        row = data["criteria"][0]
        row["design_ref"] = {"id": "D", "revision": 5}
        with self.assertRaisesRegex(ContractError, "missing_criterion"):
            build_context(data, "review")
        row["design_ref"]["revision"] = 4
        self.assertEqual(build_context(data, "review")["step"], "review")
