"""Telegram after-session recap must explain its purpose, not merely list metrics.

Pure tests: no live Telegram, WebSocket or external price data.
"""
from __future__ import annotations

import os
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.analytics.ws_editorial_insights import market_story
from src.analytics.ws_product_features import market_health
from src.alerts.telegram_notifier import (
    build_daily_summary, eligible_notifications,
)
from src.alerts.telegram_companion import short_brief


TZ=ZoneInfo("Asia/Ho_Chi_Minh")
DAY="2026-11-27"


def point(t, *, index="VNINDEX", change=.49,up=70,down=30,price=1697.14):
    stamp=f"{DAY}T{t}+07:00"
    return {
        "trading_date":DAY, "index_code":index,
        "minute_bucket":stamp, "source_ts":stamp, "received_at":stamp,
        "index_value":price,"index_percent_change":change,
        "advances":up,"declines":down,"no_change":12,
    }


def rows(index="VNINDEX", *, divergence=False):
    return [
        point("13:00",index=index,up=20 if divergence else 60,
              down=80 if divergence else 40,price=1692.5),
        point("13:01",index=index,up=20 if divergence else 70,
              down=80 if divergence else 30,price=1694),
        point("15:05",index=index,up=70,down=30,price=1697.14),
    ]


class DailySummaryTests(TestCase):
    def test_no_divergence_message_explains_benefit_and_mean_not_full_day_share(self):
        session=rows()
        health=market_health(session)
        msg=build_daily_summary("VNINDEX",health,DAY,rows=session)
        self.assertIn("TỔNG KẾT DỮ LIỆU SAU PHIÊN",msg)
        self.assertIn("🎯 BẢN TIN NÀY GIÚP GÌ CHO BẠN?",msg)
        self.assertIn("📍 MỐC NGUỒN GẦN NHẤT",msg)
        self.assertIn("1697",msg.replace(" ","").replace(".",""))
        self.assertIn("15:05",msg)
        self.assertIn(market_story(session,"VNINDEX")["meaning"],msg)
        self.assertIn(market_story(session,"VNINDEX")["key_finding"],msg)
        self.assertIn("trung bình tỷ lệ tăng tại từng mốc",msg)
        self.assertIn("KHÔNG phải tỷ lệ cổ phiếu tăng liên tục",msg)
        self.assertIn("Chưa phát hiện mốc lệch pha",msg)
        self.assertNotIn("Phát hiện 0 mốc",msg)
        self.assertIn("/why VNINDEX",msg)
        self.assertIn("/chart VNINDEX",msg)
        self.assertIn("không phải khuyến nghị mua/bán",msg)
        self.assertLess(len(msg),3900)

    def test_divergence_explains_how_to_investigate_not_buy_sell(self):
        session=rows(divergence=True)
        health=market_health(session)
        msg=build_daily_summary("VNINDEX",health,DAY,rows=session)
        self.assertIn("2 mốc chỉ số và độ rộng trái chiều",msg)
        self.assertIn("mở nhật ký lệch pha",msg)
        self.assertIn("không phải tín hiệu dự báo",msg)
        self.assertIn("đa số mốc đã quan sát",msg)
        self.assertIn("Tại bản tin 15:05",msg)
        self.assertLess(len(msg),3900)

    def test_vn30_is_scoped_and_web_link_only_if_securely_configured(self):
        session=rows("VN30")
        health=market_health(session)
        with patch.dict(os.environ,{
            "VNBREADTH_PUBLIC_WEB_URL":
                "https://vnbreadth.example.com/app?token=SECRET&theme=dark",
        }):
            msg=build_daily_summary("VN30",health,DAY,rows=session)
        self.assertIn("VN30",msg)
        self.assertIn("/chart VN30",msg)
        self.assertNotIn("vnbreadth.example.com",msg)
        self.assertNotIn("page=overview",msg)
        self.assertNotIn("SECRET",msg)
        self.assertNotIn("VNINDEX",msg)
        self.assertIn("/why VN30",msg)

    def test_backward_compatible_no_rows_does_not_invent_market_figures(self):
        msg=build_daily_summary(
            "VNINDEX",
            dict(last_state="up_confirmed",mean_breadth=65.6,
                 eligible_minutes=259,valid_breadth_minutes=200,
                 divergent_minutes=0),
            DAY,
        )
        self.assertIn("Chưa có dãy bản tin chi tiết",msg)
        self.assertIn("65,6%",msg)
        self.assertNotIn("Tại bản tin",msg)
        self.assertLess(len(msg),3900)

    def test_scheduled_notice_uses_shared_web_evidence_at_end_of_day(self):
        sample=rows("VNINDEX",divergence=True)
        now=datetime(2026,11,27,15,20,tzinfo=TZ)
        notices=eligible_notifications(sample,"VNINDEX",now)
        self.assertEqual(len(notices),1)
        key,message=notices[0]
        self.assertEqual(key,"summary:VNINDEX:2026-11-27")
        self.assertIn(market_story(sample,"VNINDEX")["key_finding"],message)
        self.assertNotIn("Khuyến nghị mua",message)
        self.assertEqual(eligible_notifications(
            sample,"VNINDEX",datetime(2026,11,27,14,45,tzinfo=TZ)
        ),[])

    def test_ondemand_brief_has_same_session_takeaway_and_next_steps(self):
        sample=rows("VNINDEX",divergence=True)
        def reader(code,now):
            return DAY,sample,len(sample)
        msg=short_brief(reader,datetime(2026,11,27,19,0,tzinfo=TZ),"VNINDEX")
        self.assertIn(market_story(sample,"VNINDEX")["key_finding"],msg)
        self.assertIn("/why VNINDEX",msg)
        self.assertIn("/chart VNINDEX",msg)
        self.assertIn("/watchlist",msg)
        self.assertLess(len(msg),3900)
