"""Prevent public demo from regenerating heavyweight PDFs every 30s.

Structural offline regression only; financial PDF rendering is independently
covered by test_pdf_sections.py, test_premium_report.py and test_pdf_web_parity.py.
"""
from __future__ import annotations

import ast
from pathlib import Path
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1]


class ReportOnDemandTests(TestCase):
    def test_full_pdf_is_only_built_after_explicit_button(self):
        path = ROOT / "src/app/ws_dashboard.py"
        source = path.read_text(encoding="utf-8")
        module = ast.parse(source)
        pdf_calls = [
            node for node in ast.walk(module)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "build_section_pdf"
        ]
        self.assertEqual(len(pdf_calls), 1)
        gated = [
            node for node in ast.walk(module)
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Call)
            and isinstance(node.test.func, ast.Attribute)
            and isinstance(node.test.func.value, ast.Name)
            and node.test.func.value.id == "st"
            and node.test.func.attr == "button"
            and any(
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "build_section_pdf"
                for branch in node.body for child in ast.walk(branch)
            )
        ]
        self.assertEqual(len(gated), 1)
        self.assertIn("vb_report_pdf_ready", source)
        self.assertIn("report_signature", source)
        self.assertIn("ws_generate_pdf", source)

    def test_telegram_guide_is_consistent_with_public_bot(self):
        source = (ROOT/"src/app/telegram_page.py").read_text(encoding="utf-8")
        self.assertIn("/stock FPT",source)
        self.assertIn("/chart VNINDEX",source)
        self.assertNotIn("/open VNINDEX",source)
        self.assertIn("Bot không phát link dẫn về website",source)
        self.assertNotIn("http://localhost",source)
