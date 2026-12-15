import unittest
from export import export_csv


class ExportTests(unittest.TestCase):
    def test_column_order(self):
        self.assertEqual(export_csv([{"b": 2, "a": 1}], ["a", "b"]), "a,b\r\n1,2\r\n")

    def test_empty_export(self):
        self.assertEqual(export_csv([], ["b", "a"]), "b,a\r\n")
