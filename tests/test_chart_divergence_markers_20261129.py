"""Regression tests: historical divergence markers on existing Plotly charts.

Synthetic source rows only: no real-market claims, Telegram, NEO or VPS access.
These check chart metadata and playback synchronization with source observations.
"""
from __future__ import annotations

from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from src.app import ws_dashboard as web


def source_row(day, hm, *, change=0.6, advancing=10, declining=20,
               index_value=1200.0):
    stamp=f"{day}T{hm}+07:00"
    ratio=(advancing/(advancing+declining)*100
           if advancing+declining else None)
    return {
        "trading_date":day, "index_code":"VNINDEX",
        "minute_bucket":stamp, "source_ts":stamp, "received_at":stamp,
        "index_value":index_value, "index_percent_change":change,
        "advances":advancing, "declines":declining, "no_change":5,
        "breadth_ratio":ratio, "net_breadth":0.0,
        "total_volume":100000, "total_value":1_000_000_000,
        "plot_time":pd.Timestamp(stamp),
    }


def historical_session():
    day="2026-11-27"
    return pd.DataFrame([
        source_row(day,"09:00",change=0.5,advancing=10,declining=20,index_value=1000),
        source_row(day,"09:01",change=0.8,advancing=11,declining=19,index_value=1001),
        source_row(day,"09:02",change=0.4,advancing=25,declining=5,index_value=1002),
        # Large within-session gap; never draw a line through missing minutes.
        source_row(day,"11:30",change=-0.3,advancing=23,declining=7,index_value=999),
        # Lunch break must not be connected even with unchanged state.
        source_row(day,"13:00",change=-0.2,advancing=21,declining=9,index_value=998),
        source_row(day,"13:01",change=-0.2,advancing=0,declining=0,index_value=998),
        source_row(day,"13:02",change=-0.3,advancing=7,declining=23,index_value=997),
        # Out-of-session snapshot must not create a real chart mark.
        source_row(day,"12:05",change=1.2,advancing=4,declining=30,index_value=9999),
    ])


def marked_points(fig):
    trace=fig.data[0]
    return [
        (stamp.strftime("%H:%M"),symbol,color,label)
        for stamp,symbol,color,label in zip(
            trace.x,trace.marker.symbol,trace.marker.color,trace.text
        )
        if stamp is not None and symbol!="circle"
    ]


class ChartDivergenceMarkersTests(TestCase):
    def test_index_and_breadth_show_only_real_classified_divergence_minutes(self):
        data=historical_session()
        with patch.object(web.st,"query_params",{"theme":"light"}):
            index=web.plot_line(data,"index_value","Điểm","Điểm")
            breadth=web.plot_line(data,"breadth_ratio","Breadth Ratio","%")
        expected=[
            ("09:00","diamond","#FF853A"),
            ("09:01","diamond","#FF853A"),
            ("11:30","square","#E4B14B"),
            ("13:00","square","#E4B14B"),
        ]
        for fig in (index,breadth):
            marked=marked_points(fig)
            self.assertEqual([(t,s,c) for t,s,c,_ in marked],expected)
            self.assertTrue(all("A−D:" in label for *_,label in marked))
            self.assertTrue(all("không phải lịch sử gửi cảnh báo" in label
                                for *_,label in marked))
            self.assertEqual(len(fig.data),1)  # No extra chart/overlay trace
            trace=fig.data[0]
            self.assertFalse(trace.connectgaps)
            self.assertEqual(len(trace.x),len(trace.marker.color))
            self.assertEqual(len(trace.y),len(trace.marker.symbol))
            self.assertEqual(list(trace.x).count(None),2)
            self.assertTrue(all(stamp.date().isoformat()=="2026-11-27"
                                for stamp in trace.x if stamp is not None))

    def test_playback_does_not_reveal_future_signal_marks(self):
        with patch.object(web.st,"query_params",{"theme":"dark"}):
            fig=web.plot_line(historical_session(),"index_value","Điểm","Điểm")
        self.assertGreater(len(fig.frames),2)
        self.assertLessEqual(len(fig.frames),26)
        first=fig.frames[0].data[0]
        self.assertEqual(len(first.x),1)
        self.assertEqual(len(first.marker.symbol),1)
        self.assertEqual(len(first.text),1)
        self.assertNotIn("11:30",repr(first.x))
        for frame in fig.frames:
            source=frame.data[0]
            n=len(source.x)
            self.assertEqual(len(source.y),n)
            self.assertEqual(len(source.marker.color),n)
            self.assertEqual(len(source.marker.size),n)
            self.assertEqual(len(source.marker.symbol),n)
            self.assertEqual(len(source.text),n)
            self.assertEqual(list(source.x),list(fig.data[0].x)[:n])
        final=fig.frames[-1].data[0]
        self.assertEqual(len(final.x),len(fig.data[0].x))
        self.assertIn("Thiếu dữ liệu",list(final.text))
        self.assertEqual(fig.layout.paper_bgcolor,"#281936")

    def test_unknown_or_non_divergent_samples_are_not_falsely_highlighted(self):
        day="2026-11-25"
        rows=pd.DataFrame([
            source_row(day,"09:00",change=0.5,advancing=20,declining=10),
            source_row(day,"09:01",change=-0.5,advancing=10,declining=20),
            source_row(day,"09:02",change=0.2,advancing=0,declining=0),
        ])
        with patch.object(web.st,"query_params",{"theme":"light"}):
            for column in ("index_value","breadth_ratio"):
                fig=web.plot_line(rows,column,"test","%")
                self.assertEqual(marked_points(fig),[])
                self.assertTrue(all(symbol=="circle" for symbol in fig.data[0].marker.symbol))
            net=web.plot_line(rows,"net_breadth","Net Breadth","%")
        self.assertIsNone(net.data[0].marker.symbol)
        self.assertEqual(len(net.data),1)

    def test_old_stored_session_requires_no_api_no_new_database_fields(self):
        old=pd.DataFrame([
            source_row("2026-11-20","09:00",change=-0.5,advancing=21,declining=9),
            source_row("2026-11-20","09:01",change=-0.4,advancing=20,declining=10),
        ])
        with patch.object(web.st,"query_params",{"theme":"light"}):
            chart=web.plot_line(old,"index_value","Điểm","Điểm")
        self.assertEqual([t for t,_,_,_ in marked_points(chart)],
                         ["09:00","09:01"])
        self.assertEqual({date.date().isoformat()
                          for date in chart.data[0].x if date is not None},
                         {"2026-11-20"})

    def test_market_page_reuses_both_charts_and_explains_not_sent_alerts(self):
        df=historical_session()
        df=df.loc[df.minute_bucket.str.contains("T12:05")==False].copy()
        fake=MagicMock()
        fake.query_params={"theme":"light"}
        fake.columns.side_effect=lambda n:[MagicMock() for _ in range(n)]
        with patch.object(web,"st",fake),patch.object(web,"render_timeline"):
            web.render_market(df,df.iloc[-1])
        self.assertGreaterEqual(fake.plotly_chart.call_count,4)
        first,second=[c.args[0] for c in fake.plotly_chart.call_args_list[:2]]
        self.assertEqual(len(marked_points(first)),4)
        self.assertEqual(len(marked_points(second)),4)
        captions=" ".join(str(call.args[0]) for call in fake.caption.call_args_list)
        self.assertIn("không",captions.lower())
        self.assertIn("ít nhất 2 mốc liên tiếp",captions)
