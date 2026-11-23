"""Offline regression checks for the purple/orange analytical PDF.
No API calls, database writes, external fonts or network downloads.
"""
import re
import unittest

from src.reports.premium_report import (
    _analysis_observations, _diagnostics, _valid_history, build_premium_pdf_report,
)
from src.reports.pdf_sections import SECTION_TITLES, build_section_pdf


class PremiumReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "index_value": 1689.2 + i / 7,
                "index_percent_change": -0.79,
                "advances": 102 + i,
                "declines": 220 - i,
                "no_change": 60,
                "total_value": 4000000000000 + i * 500000000,
                "minute_bucket": f"2026-11-19T14:{50+i:02d}+07:00",
                "source_ts": f"2026-11-19T14:{50+i:02d}:00+07:00",
                "received_at": f"2026-11-19T14:{50+i:02d}:02+07:00",
            }
            for i in range(3)
        ]
        self.history = [
            dict(
                trading_date="2026-11-18", index_value=1703.01,
                advances=64, declines=272, no_change=36,
                first_minute="2026-11-18T10:06+07:00",
                last_minute="2026-11-18T15:05+07:00",
                snapshot_count=282, total_value=4000000000000,
            ),
            dict(
                trading_date="2026-11-19", index_value=1689.62,
                advances=107, declines=207, no_change=65,
                first_minute="2026-11-19T09:00+07:00",
                last_minute="2026-11-19T15:05+07:00",
                snapshot_count=342, total_value=4200000000000,
            ),
        ]
        self.stocks = [
            dict(symbol="FPT", close_price=110000, percent_price_change=1.25,
                 foreign_net_value=900000000),
            dict(symbol="VPB", close_price=30000, percent_price_change=-1.45,
                 foreign_net_value=-1200000000),
            dict(symbol="HPG", close_price=24000, percent_price_change=0.0,
                 foreign_net_value=0),
        ]
        self.kwargs = {
            "index_code":"VNINDEX", "trading_date":"2026-11-19",
            "index_rows":self.rows, "history_rows":self.history,
            "stock_rows":self.stocks,
            "membership":{"expected":400, "as_of":"2026-11-19", "source":"NEO"},
        }

    def test_lunch_observations_excluded_from_intraday_analysis(self):
        # Market-stream records saved at lunch are not active-session minutes.
        outside = dict(self.rows[0],
                       minute_bucket="2026-11-19T12:15+07:00",
                       source_ts="2026-11-19T12:15:00+07:00")
        valid = _analysis_observations([self.rows[0], outside, self.rows[1]])
        self.assertEqual(len(valid), 2)
        self.assertTrue(all("12:15" not in r["minute_bucket"] for r in valid))
        with self.assertRaisesRegex(ValueError, "khung phiên"):
            build_premium_pdf_report(
                section="full",
                **{**self.kwargs, "index_rows": [outside]}
            )

    def test_market_minute_deduplicated_in_report(self):
        duplicate = dict(self.rows[0], index_value=1701)
        valid = _analysis_observations([self.rows[0], duplicate, self.rows[1]])
        self.assertEqual(len(valid), 2)
        self.assertEqual(valid[0]["index_value"], 1701)

    def test_full_report_is_multi_page(self):
        payload = build_section_pdf(section="full", **self.kwargs)
        self.assertTrue(payload.startswith(b"%PDF-"))
        pages = len(re.findall(rb"/Type\s*/Page\b", payload))
        # Cover + the expanded analytical chapters.
        self.assertGreaterEqual(pages, 11)
        self.assertGreater(len(payload), 10000)

    def test_every_section_uses_unified_styled_engine(self):
        for section in SECTION_TITLES:
            with self.subTest(section=section):
                payload = build_section_pdf(section=section, **self.kwargs)
                self.assertTrue(payload.startswith(b"%PDF-"))
                self.assertGreaterEqual(
                    len(re.findall(rb"/Type\s*/Page\b", payload)), 2
                )

    def test_very_sparse_rows_never_generate_fake_trend_data(self):
        diagnostics = _diagnostics([self.rows[0]], self.rows[0], "2026-11-19")
        self.assertEqual(diagnostics["point_delta"], 0.0)
        self.assertEqual(diagnostics["ratio_count"], 1)
        self.assertEqual(diagnostics["large_gaps"], 0)
        observed, qualified = _valid_history(self.history, "2026-11-19")
        self.assertEqual(len(observed), 2)
        self.assertEqual(len(qualified), 1)
        pdf = build_premium_pdf_report(
            section="history", **{**self.kwargs, "index_rows":self.rows[:1]}
        )
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_six_new_pdf_sections_are_real_chapters(self):
        expected = {"overview","timeline","distribution","quality",
                    "comparison","events"}
        self.assertTrue(expected <= set(SECTION_TITLES))
        for section in ("timeline","distribution","quality","comparison","events"):
            with self.subTest(section=section):
                pdf=build_section_pdf(section=section,**self.kwargs)
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertGreater(len(pdf),2500)

    def test_full_report_with_two_indices_and_stock_distribution(self):
        """Data-rich export must build without errors, not just a sparse sample."""
        from datetime import time
        day="2026-11-19"
        both=[]
        signals=[]
        for i in range(32):
            clock=f"09:{i:02d}"
            for code in ("VNINDEX","VN30"):
                both.append(dict(
                    trading_date=day, index_code=code,
                    minute_bucket=f"{day}T{clock}+07:00",
                    source_ts=f"{day}T{clock}:00+07:00",
                    received_at=f"{day}T{clock}:03+07:00",
                    index_value=(1680 if code=="VNINDEX" else 1800)+i*.2,
                    index_percent_change=(.3 if code=="VNINDEX" else -.2),
                    advances=110+i%3, declines=185-i%3, no_change=60,
                ))
            signals.append(dict(both[-2]))
            # Genuine sign mismatch for the event log.
            signals[-1]["advances"]=70
            signals[-1]["declines"]=190
        stocks=[
            dict(symbol=f"ST{i:03d}",close_price=10000+i,
                 percent_price_change=((i%15)-7)*.55,
                 total_trading_value=900000000+i*2e9,
                 foreign_net_value=(i%11-5)*10000000)
            for i in range(369)
        ]
        pdf=build_section_pdf(
            section="full",
            **{**self.kwargs,"compare_rows":both,
               "event_rows":signals,"stock_rows":stocks},
        )
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreater(len(pdf),20000)
        pages=len(re.findall(rb"/Type\s*/Page\b",pdf))
        self.assertGreaterEqual(pages,11)
        self.assertLessEqual(pages,19)

    def test_comparison_missing_counterpart_is_not_an_error(self):
        pdf=build_section_pdf(
            section="comparison",
            **{**self.kwargs,"compare_rows":[]},
        )
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreaterEqual(len(re.findall(rb"/Type\s*/Page\b",pdf)),2)

    def test_no_data_rejected(self):
        with self.assertRaises(ValueError):
            build_section_pdf(section="full", **{**self.kwargs, "index_rows":[]})
        with self.assertRaises(ValueError):
            build_section_pdf(section="bogus", **self.kwargs)

    def test_missing_stock_fields_supported(self):
        payload = build_section_pdf(
            section="stocks",
            **{**self.kwargs, "stock_rows":[{"symbol":"AAA"},
                                           {"symbol":"BBB","percent_price_change":None}]}
        )
        self.assertTrue(payload.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
