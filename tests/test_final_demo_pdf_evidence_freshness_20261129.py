"""Final demo guardrails: fresh source evidence and current Streamlit controls.

Offline tests only. No VPS, Telegram Bot API, market feed or SQLite writes.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest import TestCase

import pandas as pd

from src.app.ws_dashboard import report_evidence_signature

ROOT=Path(__file__).resolve().parents[1]


def rows():
    return [{
        "trading_date":"2026-11-27",
        "index_code":"VNINDEX",
        "minute_bucket":"2026-11-27T15:04+07:00",
        "source_ts":"2026-11-27T15:04:12+07:00",
        "received_at":"2026-11-27T15:04:14+07:00",
        "index_value":1653.9,
        "index_percent_change":1.49,
        "advances":217, "declines":93,
        "no_change":59,
    }]


class PDFEvidenceFreshnessFinalTests(TestCase):
    def test_same_count_same_latest_source_different_stock_price_changes_signature(self):
        index=rows()
        stocks=[{
            "symbol":"FPT","close_price":102_000,
            "received_at":"2026-11-27T15:05:00+07:00",
            "percent_price_change":1.25,
        }]
        before=report_evidence_signature(index,stocks)
        after=report_evidence_signature(
            index,[{**stocks[0],"close_price":103_000}]
        )
        self.assertNotEqual(before,after)
        self.assertEqual(len(stocks),1)
        self.assertEqual(index[0]["source_ts"],rows()[0]["source_ts"])

    def test_fixed_row_count_with_vn30_revised_source_changes_signature(self):
        index=rows()
        comparison=[
            {**index[0],"index_code":"VNINDEX"},
            {**index[0],"index_code":"VN30",
             "index_value":1834.75,"advances":21,"declines":9},
        ]
        original=report_evidence_signature(index,comparison)
        updated=[dict(x) for x in comparison]
        updated[1]["advances"]=19
        updated[1]["declines"]=11
        self.assertNotEqual(original,report_evidence_signature(index,updated))

    def test_revised_historical_minute_and_membership_changes_signature(self):
        index=rows()
        past=[{**index[0],"trading_date":"2026-11-26",
               "minute_bucket":"2026-11-26T09:01+07:00",
               "index_value":1600.0}]
        original=report_evidence_signature(index,past,[{"group":"Toàn bộ VNINDEX"}])
        revised=[{**past[0],"index_value":1590.0}]
        self.assertNotEqual(original,
                            report_evidence_signature(index,revised,[{"group":"Toàn bộ VNINDEX"}]))
        self.assertNotEqual(original,
                            report_evidence_signature(index,past,[{"group":"VNINDEX ngoài VN30"}]))

    def test_deterministic_across_dictionary_key_order_and_datetime_reconstruction(self):
        data=[{"source":pd.Timestamp("2026-11-27T15:05+07:00"),
               "price":123.4,"missing":float("nan")}]
        reordered=[{"missing":float("nan"),"price":123.4,
                    "source":datetime.fromisoformat("2026-11-27T15:05:00+07:00")}]
        self.assertEqual(report_evidence_signature(data),
                         report_evidence_signature(reordered))

    def test_key_report_generation_remains_explicit_and_signature_checks_every_input(self):
        text=(ROOT/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        source=text[text.index("def render_stocks_or_report("):text.index("@st.fragment(")]
        self.assertIn("report_evidence_signature(",source)
        for dataset in (
            "pdf_index_input", "report_history", "pdf_stock_rows",
            "comparison_rows", "event_rows", "detail_stock_rows",
            "[catalog_info]",
        ):
            self.assertIn(dataset,source)
        self.assertIn('if ready is not None and ready[0] != report_signature',source)
        self.assertIn('if st.button(',source)
        self.assertIn('build_section_pdf(',source)
        self.assertIn('index_rows=pdf_index_input',source)

    def test_ui_code_uses_no_deprecated_full_width_props(self):
        for path in (
            "src/app/ws_dashboard.py",
            "src/app/ws_advanced_pages.py",
            "src/app/ws_stock_lookup.py",
            "src/app/telegram_page.py",
            "src/app/dashboard.py",
        ):
            source=(ROOT/path).read_text(encoding="utf-8")
            self.assertNotIn("use_container_width=",source,path)
        version=(ROOT/"requirements_full_market.txt").read_text(encoding="utf-8")
        self.assertIn("streamlit>=1.53",version)
