"""Small-source check of NEO foreign buy/sell/net values, without guessing units."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import TestCase

from src.analytics.ws_foreign_source import foreign_source_consistency


def record(raw):
    return {"raw_json":json.dumps(raw) if isinstance(raw,dict) else raw}


class ForeignSourceTests(TestCase):
    def test_official_market_stream_example_net_matches_buy_minus_sell(self):
        example={
            "foreignBuyValue":1_755_220_000,
            "foreignSellValue":20_262_867_600,
            "foreignNetValue":-18_507_647_600,
        }
        self.assertEqual(foreign_source_consistency([record(example)]),{
            "sample_count":1,"checked":1,"matched":1,
            "mismatched":0,"missing":0,
        })

    def test_mismatches_and_missing_fields_do_not_pass_silently(self):
        rows=[
            record({"foreignBuyValue":10_000,"foreignSellValue":2_000,
                    "foreignNetValue":8000}),
            record({"foreignBuyValue":10_000,"foreignSellValue":2_000,
                    "foreignNetValue":80}),
            record({"foreignBuyValue":10,"foreignSellValue":2}),
            record("not-json"),
            record(None),
            record({"foreignBuyValue":"nan","foreignSellValue":2,
                    "foreignNetValue":0}),
        ]
        result=foreign_source_consistency(rows)
        self.assertEqual(result["sample_count"],6)
        self.assertEqual(result["checked"],2)
        self.assertEqual(result["matched"],1)
        self.assertEqual(result["mismatched"],1)
        self.assertEqual(result["missing"],4)

    def test_vietnamese_formatting_in_browser_helpers(self):
        from src.app.ws_advanced_pages import _fmt
        self.assertEqual(_fmt(1697.14,2),"1.697,14")
        self.assertEqual(_fmt(-12.5,1,"%"),"-12,5%")
        self.assertEqual(_fmt(None),"N/A")
        root=Path(__file__).resolve().parents[1]
        dashboard=(root/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        self.assertIn('replace(",", "_").replace(".", ",")',dashboard)

    def test_quality_page_only_samples_25_records_read_only(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/"src/app/ws_advanced_pages.py").read_text(encoding="utf-8")
        self.assertIn('ORDER BY symbol LIMIT 25',source)
        self.assertIn('WHERE observed_date=?',source)
        self.assertIn('foreign_source_consistency(',source)
        self.assertIn("không",source.lower())
        self.assertNotIn("UPDATE ws_stock_snapshots",source)
        self.assertNotIn("DELETE FROM ws_stock_snapshots",source)
