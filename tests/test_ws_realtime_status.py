"""Offline checks of near-realtime freshness without claiming socket uptime."""
from __future__ import annotations

from datetime import datetime
from unittest import TestCase
from zoneinfo import ZoneInfo

import pandas as pd

from src.analytics.ws_realtime_status import (
    source_age_label, observation_phase, source_freshness,
)
from src.alerts.telegram_assistant import status_message
from src.data.ws_collector import FLUSH_SECONDS, WS_URL

TZ=ZoneInfo("Asia/Ho_Chi_Minh")


def time_vn(value):
    return datetime.fromisoformat(value).replace(tzinfo=TZ)


def row(at):
    return {
        "trading_date":at[:10], "index_code":"VNINDEX",
        "minute_bucket":at[:16]+"+07:00",
        "source_ts":at+"+07:00",
        "received_at":at+"+07:00",
        "index_value":1250.5,"index_percent_change":.49,
        "advances":164,"declines":136,"no_change":68,
    }


class RealtimeStatusTests(TestCase):
    def test_collector_is_actual_neo_websocket_and_flushes_regularly(self):
        self.assertTrue(WS_URL.startswith("wss://"))
        self.assertIn("neoapi.vpbanks.com.vn", WS_URL)
        self.assertEqual(FLUSH_SECONDS,10)

    def test_streamlit_dataframe_last_row_series_is_supported(self):
        """Regression: the Overview passes df.iloc[-1], which is a Series."""
        record=row("2026-11-23T15:05:00")
        last=pd.DataFrame([record]).iloc[-1]
        result=source_freshness(last,time_vn("2026-11-23T22:25:00"))
        self.assertEqual(result["state"],"paused")
        self.assertEqual(result["source_label"],"23/11/2026 15:05:00")
        self.assertEqual(result["lag_seconds"],7*3600+20*60)

    def test_series_missing_source_falls_back_to_minute_bucket(self):
        record=row("2026-11-23T10:05:00")
        record["source_ts"]=None
        result=source_freshness(
            pd.DataFrame([record]).iloc[-1],
            time_vn("2026-11-23T10:05:30"),
        )
        self.assertEqual(result["state"],"fresh")
        self.assertEqual(result["source_label"],"23/11/2026 10:05:00")

    def test_missing_or_empty_rows_are_safe(self):
        now=time_vn("2026-11-23T10:05:30")
        self.assertEqual(source_freshness(None,now)["state"],"missing")
        self.assertEqual(source_freshness(pd.Series(dtype=object),now)["state"],"missing")

    def test_active_session_recent_sqlite_row_is_fresh_but_not_socket_health(self):
        now=time_vn("2026-11-23T10:05:30")
        info=source_freshness(row("2026-11-23T10:05:00"),now)
        self.assertEqual(info["phase"],"watching")
        self.assertEqual(info["state"],"fresh")
        self.assertEqual(info["lag_seconds"],30)
        self.assertIn("không xác nhận",info["detail"])
        self.assertEqual(source_age_label(info),"30 giây trước")

    def test_active_session_stalled_latest_row_is_warned(self):
        now=time_vn("2026-11-23T10:08:00")
        info=source_freshness(row("2026-11-23T10:05:00"),now)
        self.assertEqual(info["state"],"stale")
        self.assertIn("chậm",info["title"])
        self.assertEqual(source_age_label(info),"3 phút trước")

    def test_monday_night_stored_1505_is_expected_not_broken(self):
        now=time_vn("2026-11-23T21:21:00")
        info=source_freshness(row("2026-11-23T15:05:00"),now)
        self.assertEqual(info["phase"],"off_session")
        self.assertEqual(info["state"],"paused")
        self.assertIn("Ngoài khung",info["title"])
        self.assertIn("không tự nó là lỗi realtime",info["detail"])
        self.assertEqual(source_age_label(info),"6 giờ 16 phút trước")

    def test_lunch_and_weekend_not_classified_as_live_outage(self):
        lunch=source_freshness(row("2026-11-23T11:30:00"),
                               time_vn("2026-11-23T12:00:00"))
        self.assertEqual(lunch["state"],"paused")
        self.assertEqual(lunch["phase"],"lunch")
        self.assertEqual(observation_phase(time_vn("2026-11-28T10:30:00")),"off_session")

    def test_missing_and_future_timestamps_are_never_marked_fresh(self):
        invalid=source_freshness({"source_ts":"bad"},time_vn("2026-11-23T10:05:00"))
        self.assertEqual(invalid["state"],"missing")
        future=source_freshness(row("2026-11-23T10:10:00"),
                                time_vn("2026-11-23T10:05:00"))
        self.assertEqual(future["state"],"invalid")
        with self.assertRaises(ValueError):
            source_freshness(row("2026-11-23T10:05:00"),
                             datetime(2026,11,23,10,5))

    def test_bot_status_explains_neo_websocket_vs_saved_data_and_closed_hours(self):
        dataset=[row("2026-11-23T15:05:00")]
        def reader(code, now):
            return "2026-11-23",dataset,348
        msg=status_message(reader,time_vn("2026-11-23T21:21:00"))
        self.assertIn("VNINDEX",msg)
        self.assertIn("VN30",msg)
        self.assertIn("15:05:00",msg)
        self.assertIn("Ngoài khung",msg)
        self.assertIn("NEO",msg)
        self.assertIn("WebSocket",msg)
        self.assertIn("SQLite",msg)
        self.assertIn("vn-breadth-ws.service",msg)
        self.assertIn("không phải server uptime",msg)
        self.assertIn("không tự nó là lỗi realtime",msg)
        self.assertLess(len(msg),3900)

    def test_bot_status_stale_during_market_hours_is_explained(self):
        def reader(code, now):
            dataset=[row("2026-11-23T10:02:00")]
            return "2026-11-23",dataset,len(dataset)
        msg=status_message(reader,time_vn("2026-11-23T10:12:00"))
        self.assertIn("Bản tin đang chậm",msg)
        self.assertIn("10 phút trước",msg)
