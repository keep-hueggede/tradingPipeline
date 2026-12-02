import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fundamentals import FIELDS, _fmt


class TestFundamentalsFormat(unittest.TestCase):
    def test_numbers_use_german_separators(self):
        self.assertEqual(_fmt(1234.5, "currency", "$"), "1.234,50 $")
        self.assertEqual(_fmt(0.25, "percent"), "25,00 %")
        self.assertEqual(_fmt(23.456, "float1"), "23,5")
        self.assertEqual(_fmt(1.5, "float2"), "1,50")

    def test_missing_values_use_dash(self):
        self.assertEqual(_fmt(None, "currency"), "–")

    def test_fields_keep_all_entries_and_groups(self):
        self.assertEqual(len(FIELDS), 18)
        self.assertEqual({f["group"] for f in FIELDS},
                         {"profil", "bewertung", "profit", "risiko"})


if __name__ == "__main__":
    unittest.main()
