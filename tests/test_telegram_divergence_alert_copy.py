"""Regression for the human-readable Telegram divergence alert.

Pure offline tests; no Telegram network sends or private credentials.
Divergence thresholds, subscription policy and ledger are not changed.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.analytics.ws_product_features import investigate_events
from src.alerts.telegram_notifier import (
    build_alert_message, eligible_notifications,
)

TZ=ZoneInfo("Asia/Ho_Chi_Minh")


def point(hour, *, index="VNINDEX", up=117, down=149, change=.46,
          date="2026-11-25"):
    ts=f"{date}T{hour}+07:00"
    return {
        "index_code":index,"trading_date":date,
        "minute_bucket":ts,"source_ts":ts,"received_at":ts,
        "index_value":1697.14,"index_percent_change":change,
        "advances":up,"declines":down,"no_change":11,
    }


class DivergenceAlertCopyTests(TestCase):
    def test_up_divergence_has_purpose_evidence_and_actions(self):
        rows=[point("10:31"),point("10:32")]
        event=investigate_events(rows)[0]
        with patch.dict(os.environ,{"VNBREADTH_PUBLIC_WEB_URL":""}):
            msg=build_alert_message("VNINDEX",event,event["end"])
        self.assertIn("CẢNH BÁO LỆCH PHA VNINDEX",msg)
        self.assertIn("25/11/2026 10:31",msg)
        self.assertIn("TĂNG so với tham chiếu",msg)
        self.assertIn("mã GIẢM nhiều hơn",msg)
        self.assertIn("A−D) ở đầu đợt: -32 mã",msg)
        self.assertIn("44,0%",msg)
        self.assertIn("Có 2 bản tin nguồn",msg)
        self.assertIn("10:31; mốc cuối của đợt: 10:32",msg)
        self.assertIn("CẢNH BÁO GIÚP BẠN ĐIỀU GÌ?",msg)
        self.assertIn("đà tăng chưa lan tỏa rộng",msg)
        self.assertIn("không xác nhận",msg.lower())
        self.assertIn("/alerts VNINDEX",msg)
        self.assertIn("/why VNINDEX",msg)
        self.assertIn("/open VNINDEX",msg)
        self.assertIn("không phải khuyến nghị mua/bán",msg)
        self.assertLess(len(msg),3900)

    def test_down_divergence_explains_breadth_not_stock_impact(self):
        rows=[
            point("10:31",index="VN30",up=149,down=117,change=-.4),
            point("10:32",index="VN30",up=149,down=117,change=-.3),
        ]
        event=investigate_events(rows)[0]
        msg=build_alert_message("VN30",event,event["end"])
        self.assertIn("chỉ số GIẢM",msg)
        self.assertIn("số mã TĂNG nhiều hơn",msg)
        self.assertIn("+32 mã",msg)
        self.assertIn("56,0%",msg)
        self.assertIn("không đo đóng góp theo vốn hóa",msg)
        self.assertIn("/alerts VN30",msg)
        self.assertNotIn("VNINDEX",msg)

    def test_event_before_latest_source_is_not_described_as_live(self):
        rows=[point("10:31"),point("10:32")]
        e=investigate_events(rows)[0]
        now=datetime(2026,11,25,10,40,tzinfo=TZ)
        message=build_alert_message("VNINDEX",e,now)
        self.assertIn("đã được ghi nhận ở các bản tin trước đó",message)
        self.assertNotIn("Đợt này chạm tới bản tin cuối đang có",message)

    def test_link_is_day_and_index_scoped_and_never_leaks_url_secret(self):
        rows=[point("10:31"),point("10:32")]
        e=investigate_events(rows)[0]
        with patch.dict(os.environ,{
            "VNBREADTH_PUBLIC_WEB_URL":
                "https://vnbreadth.example.com/?token=SHOULD_NOT_APPEAR&theme=dark",
        }):
            msg=build_alert_message("VNINDEX",e,e["end"])
        self.assertIn("page=events",msg)
        self.assertIn("date=2026-11-25",msg)
        self.assertIn("index=VNINDEX",msg)
        self.assertNotIn("SHOULD_NOT_APPEAR",msg)
        self.assertNotIn("localhost",msg)
        with patch.dict(os.environ,{"VNBREADTH_PUBLIC_WEB_URL":
                                     "http://localhost:8502"}):
            msg=build_alert_message("VNINDEX",e,e["end"])
        self.assertIn("/open VNINDEX",msg)
        self.assertNotIn("http://localhost",msg)

    def test_alert_eligibility_and_dedup_keys_unchanged(self):
        rows=[point("10:31"),point("10:32")]
        now=datetime(2026,11,25,10,33,tzinfo=TZ)
        signals=eligible_notifications(rows,"VNINDEX",now)
        self.assertEqual(len(signals),1)
        key,text=signals[0]
        self.assertEqual(key,"event:VNINDEX:2026-11-25T10:31:00+07:00:up_divergent")
        self.assertIn("CẢNH BÁO LỆCH PHA",text)
        self.assertEqual(eligible_notifications(
            rows,"VNINDEX",now+timedelta(minutes=11)
        ),[])
        self.assertEqual(eligible_notifications(
            rows,"VNINDEX",datetime(2026,11,25,15,20,tzinfo=TZ)
        )[0][0],"summary:VNINDEX:2026-11-25")

    def test_one_point_or_wrong_day_does_not_trigger_alert(self):
        now=datetime(2026,11,25,10,33,tzinfo=TZ)
        self.assertEqual(eligible_notifications(
            [point("10:31")],"VNINDEX",now
        ),[])
        self.assertEqual(eligible_notifications(
            [point("10:31",date="2026-11-24"),
             point("10:32",date="2026-11-24")],"VNINDEX",now
        ),[])
