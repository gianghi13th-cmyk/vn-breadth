"""Deterministic offline tests for all six advanced VN-Breadth features.

No socket, data writes, token, time-dependent assertions or external data.
"""
from datetime import time
import unittest

from src.analytics.ws_deep_analysis import (
    DIVERGENT, compare_at_shared_minutes, event_followups,
    events_to_records, market_explanation, market_state,
    quality_by_index, stock_distribution, timeline_segments,
)


def row(minute, *, change=0.2, a=20, d=10, n=2, index=100.0,
        code="VNINDEX", date="2026-11-20", source=None):
    stamp=f"{date}T{minute}+07:00"
    return {
        "trading_date":date,"index_code":code,
        "minute_bucket":stamp,"source_ts":source or stamp,
        "received_at":stamp,"index_percent_change":change,
        "index_value":index,"advances":a,"declines":d,"no_change":n,
    }


class DeepAnalysisTests(unittest.TestCase):
    def test_market_classification_all_signs(self):
        self.assertEqual(market_state(row("09:00",change=1,a=20,d=10)),
                         "up_confirmed")
        self.assertEqual(market_state(row("09:00",change=-1,a=10,d=20)),
                         "down_confirmed")
        self.assertEqual(market_state(row("09:00",change=1,a=10,d=20)),
                         "up_divergent")
        self.assertEqual(market_state(row("09:00",change=-1,a=20,d=10)),
                         "down_divergent")
        self.assertEqual(market_state(row("09:00",change=-.09,a=13,d=13)),
                         "neutral")

    def test_missing_and_invalid_count_not_a_signal(self):
        self.assertEqual(market_state(row("09:00",change=None)),
                         "unknown")
        self.assertEqual(market_state(row("09:00",a=-1)),
                         "unknown")
        self.assertEqual(market_state(row("09:00",a=1.5)),
                         "unknown")
        self.assertEqual(market_state(row("09:00",change=float("nan"))),
                         "unknown")
        self.assertEqual(market_state(row("09:00",a=True)),
                         "unknown")

    def test_explanation_uses_real_numbers_and_caveats(self):
        record=row("15:05",change=-.09,a=13,d=13,n=4)
        explanation=market_explanation(record,330)
        self.assertEqual(explanation["label"],"Trung tính / phân hóa")
        self.assertEqual(explanation["breadth_ratio"],50.0)
        self.assertEqual(explanation["net_breadth"],0.0)
        self.assertIn("13/13",explanation["evidence"])
        self.assertIn("không",explanation["caveat"].lower())

    def test_timeline_separates_statuses_and_intraday_gaps(self):
        rows=[
            row("09:00",change=1,a=10,d=20),
            row("09:01",change=1,a=10,d=20),
            row("09:12",change=1,a=10,d=20),
            row("09:13",change=1,a=20,d=10),
        ]
        segments=timeline_segments(rows)
        self.assertEqual([s["points"] for s in segments],[2,1,1])
        self.assertEqual([s["span_minutes"] for s in segments],[1,0,0])
        self.assertEqual(segments[0]["state"],"up_divergent")

    def test_lunch_break_not_counted_as_event_duration(self):
        segments=timeline_segments([
            row("11:29",change=1,a=10,d=20),
            row("13:01",change=1,a=10,d=20),
        ])
        self.assertEqual(len(segments),2)
        self.assertTrue(all(s["span_minutes"]==0 for s in segments))

    def test_duplicate_minutes_deduplicated(self):
        rows=[row("09:01",change=1,a=10,d=20),
              row("09:01",change=-1,a=10,d=20)]
        self.assertEqual(len(timeline_segments(rows)),1)
        self.assertEqual(timeline_segments(rows)[0]["state"],"down_confirmed")

    def test_no_fabricated_signal_duration_without_second_point(self):
        events=events_to_records(timeline_segments([row("09:10",change=1,a=10,d=20)]),True)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["Số mốc"],1)
        self.assertEqual(events[0]["Khoảng từ mốc đầu đến cuối (phút)"],0)

    def test_followup_matches_real_source_minute_not_interpolation(self):
        rows=[
            row("09:00",change=1,a=10,d=20,index=100),
            row("09:01",change=1,a=10,d=20,index=100.3),
            row("09:15",change=-1,a=10,d=20,index=98),
        ]
        res=event_followups(rows,timeline_segments(rows),horizon_minutes=15)
        self.assertEqual(res[0]["Mốc kiểm chứng"],"09:15")
        self.assertEqual(res[0]["Thay đổi điểm chỉ số"],-2.0)
        self.assertEqual(res[0]["Kết quả mô tả"],"Đi theo chiều độ rộng")

    def test_followup_never_jumps_over_lunch_break(self):
        rows=[
            row("11:20",change=1,a=10,d=20,index=100),
            row("13:00",change=-1,a=10,d=20,index=96),
        ]
        res=event_followups(rows,timeline_segments(rows),horizon_minutes=15)
        self.assertFalse(res[0]["observed"])
        self.assertIsNone(res[0]["Thay đổi điểm chỉ số"])

    def test_followup_missing_future_is_pending_not_correct(self):
        rows=[row("09:00",change=1,a=10,d=20,index=100)]
        res=event_followups(rows,timeline_segments(rows),horizon_minutes=15)
        self.assertFalse(res[0]["observed"])
        self.assertEqual(res[0]["Kết quả mô tả"],"Chưa đủ quan sát tiếp theo")

    def test_followup_rejects_late_observation(self):
        rows=[row("09:00",change=1,a=10,d=20,index=100),
              row("09:22",change=-1,a=10,d=20,index=99)]
        result=event_followups(rows,timeline_segments(rows),horizon_minutes=15,
                               tolerance_minutes=5)
        self.assertIsNone(result[0]["Thay đổi điểm chỉ số"])

    def test_stock_buckets_and_missing_fields(self):
        stocks=[dict(symbol=f"S{i}",percent_price_change=value)
                for i,value in enumerate([-4,-2,-.5,0,.5,2,4,None])]
        a=stock_distribution(stocks)
        self.assertEqual(a["total"],8)
        self.assertEqual(a["valid_returns"],7)
        self.assertEqual([n for _,n in a["bins"]],[1]*7)
        self.assertEqual((a["positive"],a["negative"],a["flat"]),(3,3,1))
        self.assertEqual(a["median"],0.0)
        self.assertEqual(a["foreign_count"],0)
        self.assertIsNone(a["foreign_total"])

    def test_stock_gainer_loser_never_mix(self):
        stocks=[
            dict(symbol="G",percent_price_change=2,total_trading_value=200,
                 foreign_net_value=50),
            dict(symbol="L",percent_price_change=-3,total_trading_value=100,
                 foreign_net_value=-60),
            dict(symbol="F",percent_price_change=0,total_trading_value=None),
        ]
        a=stock_distribution(stocks)
        self.assertEqual([r["symbol"] for r in a["gainers"]],["G"])
        self.assertEqual([r["symbol"] for r in a["losers"]],["L"])
        self.assertEqual([r["symbol"] for r in a["liquid"]],["G","L"])
        self.assertEqual(a["foreign_total"],-10)

    def test_quality_per_index_and_gap_excludes_lunch(self):
        rows=[
            row("09:00"),
            row("09:01"),
            row("09:13"),
            row("11:30"),
            row("13:00"),
            row("15:05"),
            row("09:00",code="VN30"),
            row("15:05",code="VN30"),
        ]
        a=quality_by_index(rows,"2026-11-20")
        self.assertEqual(len(a),2)
        self.assertEqual(a[0]["snapshots"],6)
        self.assertEqual(a[0]["gap_count"],3)
        self.assertEqual(a[1]["snapshots"],2)
        self.assertFalse(a[0]["covered"])
        self.assertFalse(a[1]["covered"])

    def test_quality_reports_raw_and_eligible_minute_counts(self):
        rows = [row("11:30"), row("12:00"), row("13:00")]
        q = quality_by_index(rows, "2026-11-20")
        self.assertEqual(q[0]["stored_rows"], 3)
        self.assertEqual(q[0]["snapshots"], 2)
        self.assertEqual(q[0]["excluded_rows"], 1)
        self.assertEqual(q[1]["stored_rows"], 0)
        self.assertEqual(q[1]["excluded_rows"], 0)

    def test_quality_cannot_label_full_session_from_five_records(self):
        rows=[row("09:00"),row("14:50")]
        q=quality_by_index(rows,"2026-11-20")
        self.assertFalse(q[0]["covered"])

    def test_compare_only_shared_minutes_no_forward_fill(self):
        rows=[
            row("09:00",code="VNINDEX",change=1,a=20,d=10),
            row("09:00",code="VN30",change=.5,a=15,d=15),
            row("09:01",code="VNINDEX",change=1.2,a=19,d=11),
            row("09:02",code="VN30",change=.6,a=16,d=14),
        ]
        paired=compare_at_shared_minutes(rows,time(9,0),time(9,5))
        self.assertEqual(len(paired),1)
        self.assertAlmostEqual(paired[0]["breadth_gap_pp"],(20/30*100)-50)
        self.assertEqual(paired[0]["vnindex_index_percent_change"],1.0)
        self.assertEqual(paired[0]["vn30_index_percent_change"],.5)

    def test_compare_time_filter_and_invalid_input(self):
        rows=[
            row("09:00",code="VNINDEX"),
            row("09:00",code="VN30"),
            row("14:00",code="VNINDEX"),
            row("14:00",code="VN30"),
        ]
        data=compare_at_shared_minutes(rows,time(13,0),time(15,0))
        self.assertEqual(len(data),1)
        self.assertTrue(data[0]["minute_bucket"].endswith("14:00+07:00"))
        with self.assertRaises(ValueError):
            compare_at_shared_minutes(rows,time(15,0),time(9,0))

    def test_no_market_prediction_claim_in_analytics_source(self):
        import inspect
        import src.analytics.ws_deep_analysis as module
        text=inspect.getsource(module)
        self.assertIn("NOT assumed to be continuous signal duration",text)
        self.assertIn("not predictive accuracy",text)


if __name__ == "__main__":
    unittest.main()
