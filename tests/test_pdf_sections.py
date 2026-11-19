"""Focused PDF export tests: no API, database, secrets or network used."""
import unittest

from src.reports.pdf_sections import SECTION_TITLES, build_section_pdf


class PDFSectionsTests(unittest.TestCase):
    def setUp(self):
        self.index_rows = [
            {
                "index_value": 1700 + i,
                "index_percent_change": -0.4,
                "advances": 75 + i, "declines": 190 - i, "no_change": 35,
                "total_value": 3500000000000 + i * 100000000,
                "minute_bucket": f"2026-11-19T14:{i+50:02d}+07:00",
                "source_ts": f"2026-11-19T14:{i+50:02d}:00+07:00",
                "received_at": f"2026-11-19T14:{i+50:02d}:01+07:00",
            }
            for i in range(3)
        ]
        self.history = [
            {
                "trading_date": "2026-11-18",
                "minute_bucket": "2026-11-18T15:05+07:00",
                "index_value": 1712, "advances": 65, "declines": 220,
                "no_change": 20, "total_value": 3600000000000,
                "first_minute": "2026-11-18T10:06+07:00",
                "last_minute": "2026-11-18T15:05+07:00",
                "snapshot_count": 282,
            },
            {
                "trading_date": "2026-11-19",
                "minute_bucket": "2026-11-19T15:05+07:00",
                "index_value": 1720, "advances": 80, "declines": 205,
                "no_change": 25, "total_value": 4300000000000,
                "first_minute": "2026-11-19T09:00+07:00",
                "last_minute": "2026-11-19T15:05+07:00",
                "snapshot_count": 342,
            },
        ]
        self.stocks = [
            {"symbol": "FPT", "close_price": 50000,
             "percent_price_change": 1.2, "foreign_net_value": 1000000000},
            {"symbol": "VPB", "close_price": 23000,
             "percent_price_change": -0.5, "foreign_net_value": -500000000},
        ]

    def test_all_sections_generate_real_pdf_bytes(self):
        for section in SECTION_TITLES:
            with self.subTest(section=section):
                result = build_section_pdf(
                    section=section, index_code="VNINDEX",
                    trading_date="2026-11-19",
                    index_rows=self.index_rows, history_rows=self.history,
                    stock_rows=self.stocks,
                    membership={"expected": 400, "as_of": "2026-11-19", "source": "NEO"}
                )
                self.assertTrue(result.startswith(b"%PDF-"))
                self.assertGreater(len(result), 4000)

    def test_empty_invalid_and_unsupported_rejected(self):
        common = dict(
            index_code="VNINDEX", trading_date="2026-11-19",
            history_rows=[], stock_rows=[],
        )
        with self.assertRaises(ValueError):
            build_section_pdf(section="bogus", index_rows=self.index_rows, **common)
        with self.assertRaises(ValueError):
            build_section_pdf(section="history", index_rows=[], **common)
        with self.assertRaises(ValueError):
            build_section_pdf(section="full", index_code="ABC",
                              trading_date="2026-11-19", index_rows=self.index_rows,
                              history_rows=[], stock_rows=[])


if __name__ == "__main__":
    unittest.main()
