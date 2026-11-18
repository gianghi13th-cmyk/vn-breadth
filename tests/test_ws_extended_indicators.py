"""Regression tests for extra academic market-breadth indicators.

No API, network, SQLite or user secrets required.
"""
import unittest

from src.analytics.ws_breadth_analysis import (
    cumulative_ad_series, liquidity_change, net_breadth,
    session_is_well_covered,
)


def day(date, a, d, complete=True):
    return {
        "trading_date": date,
        "advances": a,
        "declines": d,
        "complete_session": complete,
    }


class ExtendedIndicatorsTests(unittest.TestCase):
    def test_net_breadth_includes_unchanged(self):
        self.assertAlmostEqual(net_breadth(60, 20, 20), 40.0)
        self.assertAlmostEqual(net_breadth(20, 60, 20), -40.0)
        self.assertAlmostEqual(net_breadth(0, 0, 10), 0.0)

    def test_net_breadth_invalid(self):
        for values in ((0, 0, 0), (-1, 2, 3), (1, None, 0),
                       (1, float("nan"), 3), (True, 1, 1)):
            self.assertIsNone(net_breadth(*values))

    def test_liquidity_only_numeric_and_nonzero_base(self):
        self.assertAlmostEqual(liquidity_change(120, 100), 20)
        self.assertAlmostEqual(liquidity_change(75, 100), -25)
        self.assertIsNone(liquidity_change(100, 0))
        self.assertIsNone(liquidity_change(-2, 100))
        self.assertIsNone(liquidity_change(None, 100))

    def test_coverage_proxy(self):
        valid = dict(snapshot_count=140, first_minute="2026-11-18T09:00:00+07:00",
                     last_minute="2026-11-18T14:50:00+07:00")
        self.assertTrue(session_is_well_covered(valid))
        self.assertFalse(session_is_well_covered({**valid, "snapshot_count": 10}))
        self.assertFalse(session_is_well_covered({**valid, "last_minute": "2026-11-18T11:20:00+07:00"}))
        self.assertFalse(session_is_well_covered({**valid, "first_minute": None}))

    def test_ad_line_only_complete_and_rebased(self):
        rows = [
            day("2026-11-18", 60, 20),
            day("2026-11-19", 99, 2, complete=False),
            day("2026-11-20", 15, 25),
        ]
        self.assertEqual(cumulative_ad_series(rows), [
            dict(trading_date="2026-11-18", ad_difference=40, ad_line=40),
            dict(trading_date="2026-11-20", ad_difference=-10, ad_line=30),
        ])

    def test_ad_line_rolling_window(self):
        rows = [day(f"2026-11-{i:02d}", 10, 9) for i in range(1, 14)]
        result = cumulative_ad_series(rows, max_sessions=10)
        self.assertEqual(len(result), 10)
        self.assertEqual(result[0]["trading_date"], "2026-11-04")
        self.assertEqual(result[-1]["ad_line"], 10)
        with self.assertRaises(ValueError):
            cumulative_ad_series(rows, max_sessions=0)


if __name__ == "__main__":
    unittest.main()
