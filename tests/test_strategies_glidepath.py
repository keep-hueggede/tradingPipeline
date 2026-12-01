import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import config
from strategies import recommend_split_glidepath


class TestGlidepath(unittest.TestCase):
    def test_split_sums_to_one(self):
        for years in (0, 5, 10, 20, 27, 40, 60):
            split = recommend_split_glidepath(years)
            self.assertAlmostEqual(sum(split.values()), 1.0, places=6)

    def test_aggressive_share_grows_with_horizon(self):
        values = [recommend_split_glidepath(y)["Aggressiv"] for y in range(0, 41)]
        self.assertEqual(values, sorted(values))

    def test_bounds(self):
        self.assertAlmostEqual(
            recommend_split_glidepath(0)["Aggressiv"], config.split_aggressive_min
        )
        self.assertAlmostEqual(
            recommend_split_glidepath(40)["Aggressiv"], config.split_aggressive_max
        )

    def test_short_horizon_is_conservative(self):
        split = recommend_split_glidepath(0)
        self.assertGreater(split["Konservativ"], split["Aggressiv"])
        self.assertGreaterEqual(split["Konservativ"], 0.65)

    def test_negative_years_are_clamped(self):
        self.assertEqual(recommend_split_glidepath(-5), recommend_split_glidepath(0))


if __name__ == "__main__":
    unittest.main()
