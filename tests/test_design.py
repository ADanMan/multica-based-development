import unittest

from mbd.design import index_design, affected_criteria


class DesignTests(unittest.TestCase):
    baseline = "# Export\nShared encoding: UTF-8.\n- [CSV-01] Column order.\n- [CSV-02] Empty response."

    def compare(self, new):
        return affected_criteria(index_design(self.baseline), new, ["CSV-01", "CSV-02"])

    def test_criterion_changes(self):
        change = self.compare(self.baseline.replace("Empty response.", "Only headers."))
        self.assertEqual(change["review"], ["CSV-02"])
        self.assertEqual(change["unchanged"], ["CSV-01"])
        self.assertEqual(change["current_text"]["CSV-02"], "Only headers.")

    def test_added_removed_and_shared_constraint(self):
        self.assertEqual(self.compare(self.baseline.replace("CSV-02", "CSV-03"))["review"], ["CSV-02", "CSV-03"])
        self.assertEqual(self.compare(self.baseline.replace("UTF-8", "UTF-16"))["review"], ["CSV-01","CSV-02"])

    def test_unstructured_or_ambiguous_means_review(self):
        for new in ("plain design", self.baseline+"\n- [CSV-01] Duplicate."):
            self.assertEqual(self.compare(new)["review"], ["CSV-01","CSV-02"])
        delta = affected_criteria(None, self.baseline, ["CSV-01","CSV-02"])
        self.assertEqual(delta["unchanged"], [])
        self.assertEqual(delta["scope"], "unknown")
