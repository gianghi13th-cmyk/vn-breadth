"""Offline checks for the expanded VN-Breadth features (no network/real alerts)."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.analytics.history_input import read_daily_price_csv
from src.analytics.ws_product_features import (
    investigate_events, line_points, ma_participation, market_health,
    market_minutes,
)
from src.alerts.telegram_notifier import (
    build_alert_message, eligible_notifications, send_telegram,
)
from src.news.rss_context import contextual_headlines, parse_feed

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def record(minute, *, a=10, d=20, change=.4, index=100, date="2026-11-23"):
    ts=f"{date}T{minute}+07:00"
    return {
        "minute_bucket":ts, "source_ts":ts,"received_at":ts,
        "trading_date":date, "index_code":"VNINDEX", "index_value":index,
        "advances":a, "declines":d, "no_change":5,
        "index_percent_change":change,
    }


class ProductFeaturesTests(TestCase):
    def test_web_and_pdf_filter_out_lunch_repeats(self):
        rows=[
            record("09:00"), record("09:00",index=101), record("09:01"),
            record("11:30"), record("12:00"), record("13:00"), record("13:06")
        ]
        points=market_minutes(rows)
        self.assertEqual(len(points),5)
        self.assertEqual(points[0]["index_value"],101)
        xs,ys=line_points(rows,"index_value")
        self.assertEqual(len(xs),len(ys))
        self.assertEqual(xs.count(None),3)  # missing morning period, lunch, afternoon gap
        self.assertTrue(all(x is None or x.hour != 12 for x in xs))

    def test_health_has_denominator_and_missing_data(self):
        rows=[record("09:00",a=20,d=10),
              record("09:01",a=10,d=20),
              record("09:02",a=10,d=20)]
        health=market_health(rows)
        self.assertEqual(health["eligible_minutes"],3)
        self.assertEqual(health["valid_breadth_minutes"],3)
        self.assertEqual(health["above_half"],1)
        self.assertEqual(health["divergent_minutes"],2)

    def test_event_investigation_has_source_and_horizon_evidence(self):
        rows=[record("09:00",index=100),record("09:01",index=100.2),
              record("09:10",a=20,d=10,index=99)]
        data=investigate_events(rows,horizons=(10,))
        self.assertEqual(len(data),1)
        self.assertEqual(data[0]["source_points"],2)
        self.assertAlmostEqual(data[0]["breadth_start"],(10/30)*100)
        self.assertEqual(data[0]["followups"][10]["checked_at"],"09:10")
        self.assertTrue(data[0]["followups"][10]["observed"])

    def test_ma_requires_real_distinct_dates_and_no_future_leakage(self):
        start=datetime(2026,1,1)
        history=[
            {"trading_date":(start+timedelta(days=i)).date().isoformat(),
             "symbol":"AAA","close_price":100+i,"sector":"Tech"}
            for i in range(200)
        ]
        result=ma_participation(history,as_of=history[18]["trading_date"])
        self.assertEqual(result["windows"][20]["eligible"],0)
        result=ma_participation(history,as_of=history[-1]["trading_date"])
        self.assertEqual(result["windows"][20]["eligible"],1)
        self.assertEqual(result["windows"][50]["eligible"],1)
        self.assertEqual(result["windows"][200]["eligible"],1)
        self.assertEqual(result["sector_participation"]["Tech"]["eligible"],1)
        stale=ma_participation(history,as_of="2026-12-31")
        self.assertIsNone(stale["windows"][20]["percentage"])
        # Multiple records for same date do not fabricate a session.
        dup=ma_participation([history[0]]*30)
        self.assertIsNone(dup["windows"][20]["percentage"])

    def test_csv_history_loader_no_sample_prices(self):
        with TemporaryDirectory() as temp:
            csv=Path(temp)/"real_history.csv"
            rows,error=read_daily_price_csv(csv)
            self.assertEqual(rows,[])
            self.assertIsNotNone(error)
            csv.write_text("trading_date,symbol,close_price,sector\n"
                           "2026-11-20,AAA,100,Tech\n",encoding="utf-8")
            rows,error=read_daily_price_csv(csv)
            self.assertIsNone(error)
            self.assertEqual(rows[0]["close_price"],"100")

    def test_rss_is_link_and_time_only(self):
        xml=(b"<rss><channel><item><title>Business update</title>"
             b"<link>https://vnexpress.net/news-123.html</link>"
             b"<pubDate>Mon, 23 Nov 2026 08:00:00 +0700</pubDate>"
             b"<description>Do not copy full article</description>"
             b"</item><item><title>Unsafe link</title>"
             b"<link>http://example.com/unsafe</link>"
             b"<pubDate>Mon, 23 Nov 2026 08:00:00 +0700</pubDate>"
             b"</item></channel></rss>")
        items=parse_feed(xml,"VnExpress")
        self.assertEqual(len(items),1)
        self.assertNotIn("description",items[0])
        near=contextual_headlines(items,datetime(2026,11,23,9,0,tzinfo=TZ))
        self.assertEqual(near[0]["relative_time"],"Trước tín hiệu")
        self.assertEqual(contextual_headlines(items,datetime(2026,11,22,9,0,tzinfo=TZ)),[])

    def test_telegram_event_is_opt_in_and_dedup_key_is_stable(self):
        rows=[record("09:08"),record("09:09")]
        now=datetime(2026,11,23,9,10,tzinfo=TZ)
        alerts=eligible_notifications(rows,"VNINDEX",now)
        self.assertEqual(len(alerts),1)
        self.assertTrue(alerts[0][0].startswith("event:VNINDEX"))
        self.assertIn("Không",build_alert_message(
            "VNINDEX",investigate_events(rows)[0],datetime(2026,11,23,9,9,tzinfo=TZ)
        ).replace("không", "Không"))
        self.assertEqual(eligible_notifications(rows,"VNINDEX",now+timedelta(hours=1)),[])
        self.assertEqual(len(eligible_notifications(rows,"VNINDEX",
            datetime(2026,11,23,15,20,tzinfo=TZ))),1)

    def test_telegram_transport_stub_never_calls_external_server(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self,*args):
                pass
            def read(self,count):
                return b'{"ok":true}'
        calls=[]
        def fake_open(request,timeout):
            calls.append((request.full_url,request.get_method(),request.data))
            return Response()
        self.assertTrue(send_telegram("123456789:abcdefghijklmnopqrst",
            "-12345678","Test",opener=fake_open))
        self.assertEqual(calls[0][1],"POST")
        with self.assertRaises(ValueError):
            send_telegram("bad token","12","Test",opener=fake_open)
