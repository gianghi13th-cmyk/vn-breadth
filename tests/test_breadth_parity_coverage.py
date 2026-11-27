"""Offline regression: identical breadth coverage language on Telegram, web and PDF.

Tests use synthetic snapshots solely to exercise the code. They are not
purported to be real VNINDEX observations for 27/11/2026.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.analytics.ws_deep_analysis import market_state
from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_product_features import market_health
from src.alerts.telegram_companion import short_brief
from src.alerts.telegram_notifier import build_daily_summary
from src.reports.pdf_sections import build_section_pdf
from src.reports import premium_report

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DAY = "2026-11-27"


def point(time, *, index="VNINDEX", a=217, d=93, pct=1.49):
    stamp = f"{DAY}T{time}+07:00"
    return {
        "trading_date": DAY, "index_code": index,
        "minute_bucket": stamp, "source_ts": stamp, "received_at": stamp,
        "index_value": 1653.9, "index_percent_change": pct,
        "advances": a, "declines": d, "no_change": 59,
    }


def sample_259():
    # Explicitly 259 *recorded* valid-market-session minute positions.
    morning = [datetime(2026, 11, 27, 9, 0) + timedelta(minutes=i)
               for i in range(151)]
    afternoon = [datetime(2026, 11, 27, 13, 0) + timedelta(minutes=i)
                 for i in range(108)]
    times = morning + afternoon
    rows = [point(t.strftime("%H:%M")) for t in times]
    for row in rows[:15]:
        row["advances"] = 0
        row["declines"] = 0
    return rows


class CoverageParityTests(TestCase):
    def test_zero_advances_zero_declines_has_unknown_state_not_neutral(self):
        empty = point("09:00", a=0, d=0)
        self.assertEqual(market_state(empty), "unknown")
        story = market_story([empty], "VNINDEX")
        self.assertEqual(story["label"], "Thiếu dữ liệu")
        self.assertIn("Chưa tính được Breadth Ratio", story["snapshot"])
        self.assertNotIn("không có dữ liệu%", story["snapshot"])
        self.assertEqual(story["classified_count"], 0)
        self.assertEqual(story["breadth_valid_count"], 0)
        self.assertEqual(story["unknown_count"], 1)

    def test_259_source_244_breadth_15_missing_not_inferred_as_safe(self):
        rows = sample_259()
        story = market_story(rows, "VNINDEX")
        health = market_health(rows)
        self.assertEqual(story["total"], 259)
        self.assertEqual(story["breadth_valid_count"], 244)
        self.assertEqual(story["classified_count"], 244)
        self.assertEqual(story["unknown_count"], 15)
        self.assertEqual(story["breadth_missing_count"], 15)
        self.assertEqual(story["divergent_count"], 0)
        self.assertEqual(health["valid_breadth_minutes"], 244)
        self.assertEqual(health["classified_minutes"], 244)
        self.assertEqual(health["unknown_minutes"], 15)
        self.assertIn("244 mốc đủ điều kiện phân loại", story["coverage_note"])
        self.assertIn("15 mốc chưa phân loại được", story["coverage_note"])
        self.assertIn("không được tính là không có lệch pha", story["coverage_note"])
        self.assertIn("Tại mốc nguồn cuối", story["meaning"])
        self.assertNotIn("đang xanh", story["meaning"])
        self.assertEqual(story["breadth_above_half"], 244)

    def test_index_scope_before_minute_dedup_prevents_vn30_overwrite(self):
        a = point("13:00", index="VNINDEX", a=70, d=30, pct=.5)
        b = point("13:00", index="VN30", a=10, d=90, pct=-.7)
        story = market_story([a, b], "VNINDEX")
        self.assertEqual(story["total"], 1)
        self.assertIn("70 mã tăng", story["snapshot"])
        self.assertEqual(story["label"], "Tăng đồng thuận")

    def test_telegram_brief_and_post_session_use_shared_coverage(self):
        rows = sample_259()
        story = market_story(rows, "VNINDEX")
        reader = lambda index_code, now: (DAY, rows, len(rows))
        now = datetime(2026, 11, 27, 20, 0, tzinfo=TZ)
        brief = short_brief(reader, now, "VNINDEX")
        self.assertIn(story["coverage_note"], brief)
        self.assertIn(story["key_finding"], brief)
        self.assertIn("0/244 mốc được phân loại", brief)
        self.assertNotIn("0/259 mốc", brief)
        self.assertIn("/breadth VNINDEX", brief)
        summary = build_daily_summary(
            "VNINDEX", market_health(rows), DAY, rows=rows
        )
        self.assertIn(story["coverage_note"], summary)
        self.assertIn(story["meaning"], summary)
        self.assertLess(len(summary), 3900)
        self.assertLess(len(brief), 3900)

    def test_quick_pdf_repeats_shared_coverage_not_alternate_denominator(self):
        rows = [point("09:00", a=0, d=0), point("09:01")]
        captured = []
        original = premium_report._p
        def capture(text, sty, kind="body"):
            captured.append(str(text))
            return original(text, sty, kind)
        with patch.object(premium_report, "_p", side_effect=capture):
            result = build_section_pdf(
                section="brief", index_code="VNINDEX", trading_date=DAY,
                index_rows=rows, history_rows=[], stock_rows=[]
            )
        self.assertTrue(result.startswith(b"%PDF-"))
        output = "\n".join(captured)
        story = market_story(rows, "VNINDEX")
        self.assertIn(story["coverage_note"], output)
        self.assertIn(story["meaning"], output)
        self.assertIn("1 mốc chưa phân loại được", output)
