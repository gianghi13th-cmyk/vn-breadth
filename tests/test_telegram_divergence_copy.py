"""Explain Telegram divergence using observed data, not a live trading claim.

All checks run offline: no NEO account, VPS, or Telegram API required.
"""
from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.alerts.telegram_notifier import (
    build_alert_message, eligible_notifications,
)
from src.analytics.ws_product_features import investigate_events


TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DAY = "2026-11-25"


def source(hhmm, *, code="VNINDEX", up=44, down=56, change=0.4):
    stamp = f"{DAY}T{hhmm}+07:00"
    return {
        "trading_date": DAY, "index_code": code,
        "minute_bucket": stamp, "source_ts": stamp, "received_at": stamp,
        "index_value": 1250, "index_percent_change": change,
        "advances": up, "declines": down, "no_change": 10,
    }


class TelegramDivergenceCopyTests(TestCase):
    def test_warning_uses_latest_source_numbers_and_distinguishes_bot_time(self):
        points = [
            source("10:31", up=44, down=56, change=0.1),
            source("10:32", up=43, down=57, change=0.4),
        ]
        now = datetime(2026, 11, 25, 10, 35, tzinfo=TZ)
        with patch.dict("os.environ", {"VNBREADTH_PUBLIC_WEB_URL": "http://localhost:8502"}):
            notices = eligible_notifications(points, "VNINDEX", now)
        self.assertEqual(len(notices), 1)
        _, message = notices[0]
        self.assertIn("Ghi nhận từ 25/11/2026 10:31", message)
        self.assertIn("Mốc nguồn mới nhất 10:32", message)
        self.assertIn("Bot kiểm tra lúc 10:35", message)
        self.assertIn("BẰNG CHỨNG TẠI MỐC 10:32", message)
        self.assertIn("Số mã tăng/giảm: 43/57", message)
        self.assertIn("A−D: -14", message)
        self.assertIn("43,0%", message)
        self.assertNotIn("44,0%", message)  # 44% belongs to start, not end.
        self.assertIn("ĐÃ GHI NHẬN", message)
        self.assertIn("không xác nhận", message)
        self.assertIn("/chart VNINDEX", message)
        self.assertIn("/why VNINDEX", message)
        self.assertIn("/open VNINDEX", message)
        self.assertIn("không phải khuyến nghị mua/bán", message)
        self.assertNotIn("http://localhost", message)
        self.assertLess(len(message), 3900)

    def test_downward_divergence_and_public_link_scoped_to_correct_day(self):
        points = [
            source("13:01", code="VN30", up=70, down=30, change=-0.21),
            source("13:02", code="VN30", up=65, down=35, change=-0.4),
        ]
        now = datetime(2026, 11, 25, 13, 5, tzinfo=TZ)
        with patch.dict("os.environ", {
            "VNBREADTH_PUBLIC_WEB_URL":
                "https://vnbreadth.example.com/app?token=SECRET&theme=dark",
        }):
            notices = eligible_notifications(points, "VN30", now)
        self.assertEqual(len(notices), 1)
        message = notices[0][1]
        self.assertIn("Chỉ số giảm so với tham chiếu", message)
        self.assertIn("Số mã tăng/giảm: 65/35", message)
        self.assertIn("65,0%", message)
        self.assertIn("/chart VN30", message)
        self.assertIn("/why VN30", message)
        self.assertIn("page=events", message)
        self.assertIn("date=2026-11-25", message)
        self.assertIn("index=VN30", message)
        self.assertNotIn("SECRET", message)
        self.assertNotIn("mốc 10:31", message)
        self.assertLess(len(message), 3900)

    def test_legacy_caller_without_last_row_labels_start_evidence(self):
        points = [source("10:31"), source("10:32")]
        event = investigate_events(points)[0]
        latest = datetime.fromisoformat(points[-1]["minute_bucket"])
        message = build_alert_message("VNINDEX", event, latest)
        self.assertIn("BẰNG CHỨNG Ở ĐẦU ĐỢT 10:31", message)
        self.assertIn("-12 mã", message)
        self.assertIn("44,0%", message)
        self.assertNotIn("Bot kiểm tra lúc", message)

    def test_no_alert_for_single_source_observation_or_stale_event(self):
        only_one = [source("10:31")]
        now = datetime(2026, 11, 25, 10, 35, tzinfo=TZ)
        self.assertEqual(eligible_notifications(only_one, "VNINDEX", now), [])
        two = [source("10:31"), source("10:32")]
        self.assertEqual(eligible_notifications(
            two, "VNINDEX", now + timedelta(minutes=30)
        ), [])
        self.assertEqual(eligible_notifications(
            two, "VNINDEX", datetime(2026, 11, 25, 15, 20, tzinfo=TZ)
        )[0][0], "summary:VNINDEX:2026-11-25")

    def test_dedupe_key_tracks_episode_not_each_new_minute(self):
        initial = [source("10:31"), source("10:32")]
        followup = initial + [source("10:33", up=41, down=59)]
        t1 = datetime(2026, 11, 25, 10, 34, tzinfo=TZ)
        t2 = datetime(2026, 11, 25, 10, 35, tzinfo=TZ)
        first = eligible_notifications(initial, "VNINDEX", t1)
        second = eligible_notifications(followup, "VNINDEX", t2)
        self.assertEqual(first[0][0], second[0][0])
        self.assertIn("41,0%", second[0][1])
