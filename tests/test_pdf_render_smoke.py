"""Optional real-PDF extraction/render smoke tests in CI.

These tests run only when standard system Poppler tools exist. The
report itself uses ReportLab fonts and no network or user credentials.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase

from src.reports.pdf_sections import build_section_pdf


def index(t):
    source=f"2026-11-23T{t}+07:00"
    return {
        "index_code":"VNINDEX","trading_date":"2026-11-23",
        "source_ts":source,"minute_bucket":source,
        "received_at":source,"index_value":1250.5,
        "index_percent_change":.49,"advances":164,
        "declines":136,"no_change":68,
    }


class PDFRenderSmoke(TestCase):
    def setUp(self):
        self.request={
            "index_code":"VNINDEX","trading_date":"2026-11-23",
            "index_rows":[index("09:00"),index("09:05")],
            "history_rows":[],"stock_rows":[],
        }

    def test_brief_is_compact_pdf_not_an_entire_multichapter_report(self):
        pdf=build_section_pdf(section="brief",**self.request)
        count=len(re.findall(rb"/Type\s*/Page\b",pdf))
        self.assertGreaterEqual(count,2)
        self.assertLessEqual(count,4)
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_selected_stock_pdf_has_valid_pages(self):
        row={
            "symbol":"FPT","observed_date":"2026-11-23",
            "minute_bucket":"2026-11-23T09:00+07:00",
            "received_at":"2026-11-23T09:00+07:00",
            "close_price":100000,
            "percent_price_change":.5,"ref_price":99500,
            "total_trading_volume":80000,
            "total_trading_value":8000000000,
            "foreign_net_value":0,
        }
        pdf=build_section_pdf(section="ticker",**self.request,
                              selected_symbol="FPT",
                              stock_detail_rows=[row])
        count=len(re.findall(rb"/Type\s*/Page\b",pdf))
        self.assertGreaterEqual(count,2)
        self.assertLessEqual(count,6)

    def test_pdf_text_extraction_contains_its_real_source_and_vietnamese_copy(self):
        binary=shutil.which("pdftotext")
        if not binary:
            self.skipTest("Poppler pdftotext unavailable")
        pdf=build_section_pdf(section="brief",**self.request)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"report.pdf"
            path.write_bytes(pdf)
            proc=subprocess.run([binary,"-layout",str(path),"-"],
                                capture_output=True,text=True,timeout=15,
                                check=True)
        self.assertIn("VNINDEX",proc.stdout)
        self.assertIn("2026-11-23",proc.stdout)
        self.assertIn("VN-BREADTH",proc.stdout)
        self.assertIn("độ rộng",proc.stdout.lower())

    def test_pdf_can_be_rasterized_at_usable_resolution(self):
        binary=shutil.which("pdftoppm")
        if not binary:
            self.skipTest("Poppler pdftoppm unavailable")
        pdf=build_section_pdf(section="brief",**self.request)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"report.pdf"
            path.write_bytes(pdf)
            target=Path(tmp)/"cover"
            subprocess.run([
                binary,"-f","1","-l","1","-r","96","-png","-singlefile",
                str(path),str(target)
            ],capture_output=True,timeout=20,check=True)
            image=Path(tmp)/"cover.png"
            self.assertTrue(image.is_file())
            self.assertGreater(image.stat().st_size,2500)
