
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(
    0,
    str(PROJECT_ROOT / "src" / "finance")
)

from indicators import calculate_breadth, detect_divergence


class TestBreadthIndicators(unittest.TestCase):

    def test_real_market_data(self):
        result = calculate_breadth(110, 207)

        self.assertEqual(
            result["breadth_ratio"], 34.70
        )
        self.assertEqual(
            result["ad_difference"], -97
        )
        self.assertEqual(
            result["total_active"], 317
        )

    def test_more_advances(self):
        result = calculate_breadth(80, 20)

        self.assertEqual(
            result["breadth_ratio"], 80.0
        )
        self.assertEqual(
            result["ad_difference"], 60
        )

    def test_equal_advances_declines(self):
        result = calculate_breadth(50, 50)

        self.assertEqual(
            result["breadth_ratio"], 50.0
        )
        self.assertEqual(
            result["ad_difference"], 0
        )

    def test_zero_market_data(self):
        with self.assertRaises(ValueError):
            calculate_breadth(0, 0)

    def test_negative_data(self):
        with self.assertRaises(ValueError):
            calculate_breadth(-5, 100)

    def test_missing_data(self):
        with self.assertRaises(ValueError):
            calculate_breadth(None, 100)

    def test_index_up_breadth_down(self):
        result = detect_divergence(1.5, -50)

        self.assertIn("CANH BAO", result)

    def test_index_down_breadth_up(self):
        result = detect_divergence(-0.8, 40)

        self.assertIn("CANH BAO", result)

    def test_no_divergence(self):
        result = detect_divergence(-0.59, -97)

        self.assertEqual(
            result,
            "Chua phat hien lech pha"
        )

    def test_invalid_percent_change(self):
        result = detect_divergence(None, -20)

        self.assertEqual(
            result,
            "Khong du du lieu"
        )


if __name__ == "__main__":
    unittest.main()
