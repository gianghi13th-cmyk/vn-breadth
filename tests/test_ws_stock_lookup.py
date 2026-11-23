"""Grounded single-stock analysis tests, no NEO network requests."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from unittest import TestCase

from src.analytics.ws_stock_insights import (
    clean_stock_symbol, matching_index, observed_stock_rows,
    stock_plot_segments, stock_story,
)


def stock(t, *, symbol="FPT",price=105000, change=2.0, volume=100000,
          foreign=-120000000,recv=None, date="2026-11-23"):
    bucket=f"{date}T{t}+07:00"
    return dict(symbol=symbol,observed_date=date,minute_bucket=bucket,
                received_at=f"{date}T{recv or t}+07:00",
                close_price=price,percent_price_change=change,
                ref_price=103000,total_trading_volume=volume,
                total_trading_value=10_500_000_000,
                foreign_net_value=foreign)


def index(t, *,change=.5, code="VNINDEX"):
    iso=f"2026-11-23T{t}+07:00"
    return dict(
        trading_date="2026-11-23",index_code=code,
        minute_bucket=iso,source_ts=iso,received_at=iso,
        index_value=1240,index_percent_change=change,
        advances=164,declines=136,no_change=68,
    )


class StockLookupTests(TestCase):
    def test_validate_only_simple_2_to_8_characters(self):
        for value in ("FPT","hpg"," VCB ","ACB","MBB","VCB1"):
            self.assertIsNotNone(clean_stock_symbol(value))
        for value in ("","A","SPY;DROP","%00","FPT X","../etc/passwd",
                      "<script>","A"*9,None,123):
            self.assertIsNone(clean_stock_symbol(value))

    def test_evidence_narrative_and_percentage_points(self):
        data=[stock("10:00",price=103500,change=.4),
              stock("10:05",price=105000,change=2.0,recv="10:05:20")]
        result=stock_story("FPT",data,
                           [index("10:04:55",change=.5)],"VNINDEX")
        self.assertTrue(result["available"])
        self.assertEqual(result["observations"],2)
        self.assertIn("105.000 đồng/CP",result["snapshot"])
        self.assertIn("giá khớp gần nhất",result["snapshot"])
        self.assertIn("2,00%",result["comparison"])
        self.assertIn("0,50%",result["comparison"])
        self.assertIn("+1,50 điểm phần trăm",result["comparison"])
        self.assertIn("25 giây",result["comparison"])
        self.assertIn("bán ròng",result["foreign_text"])
        self.assertIn("lũy kế",result["liquidity"])
        self.assertIn("không phải giá mở cửa",result["evolution"])
        self.assertNotIn("khuyến nghị mua",result["comparison"])

    def test_future_index_is_never_lookahead(self):
        obs=stock("10:05",recv="10:05:10")
        self.assertEqual(matching_index(obs,[index("10:05:11")]),(None,None))
        result=stock_story("FPT",[obs],[index("10:05:11")],"VNINDEX")
        self.assertIn("không ghép",result["comparison"])

    def test_stale_index_is_not_misrepresented_as_same_time(self):
        obs=stock("10:05",recv="10:05:30")
        self.assertEqual(matching_index(obs,[index("09:55:00")]),(None,None))
        self.assertIn("Chưa có bản tin",stock_story("FPT",[obs],
                                            [index("09:55:00")],"VNINDEX")["comparison"])

    def test_mixed_index_rows_never_mislabel_vn30_as_vnindex(self):
        observation=stock("10:05",recv="10:05:05")
        data=[index("10:05",change=.9,code="VN30")]
        self.assertEqual(matching_index(observation,data,"VNINDEX"),(None,None))
        result=stock_story("FPT",[observation],data,"VNINDEX")
        self.assertIn("Chưa có bản tin VNINDEX",result["comparison"])
        self.assertNotIn("0,90%",result["comparison"])

    def test_no_stock_obs_means_no_fabricated_values(self):
        result=stock_story("VCB",[],[index("10:05")],"VNINDEX")
        self.assertFalse(result["available"])
        self.assertIn("Chưa ghi nhận",result["message"])
        with self.assertRaises(ValueError):
            stock_story("FPT;DELETE",[],[],"VNINDEX")

    def test_mismatched_source_price_percent_is_flagged_not_hid(self):
        observation=stock("10:05",price=115000,change=1.0)
        result=stock_story("FPT",[observation],
                           [index("10:05")],"VNINDEX")
        self.assertIn("khác đáng kể",result["snapshot"])
        self.assertIn("kiểm tra bản tin gốc",result["snapshot"])

    def test_one_point_does_not_claim_intraday_trend(self):
        result=stock_story("HPG",[stock("10:05",symbol="HPG")],
                           [index("10:05")],"VNINDEX")
        self.assertIn("Mới có một mốc",result["evolution"])
        self.assertEqual(result["observations"],1)

    def test_source_5min_buckets_and_no_lines_over_lunch_or_missing_data(self):
        data=[stock("09:00"),stock("09:05"),stock("09:20"),
              stock("11:25"),stock("13:00"),stock("13:05")]
        groups=stock_plot_segments(data)
        self.assertEqual([len(g) for g in groups],[2,1,1,2])
        self.assertIn("không",stock_story("FPT",data,[],"VNINDEX")["caveat"])

    def test_dedupe_by_latest_received_and_bad_price_filter(self):
        points=[
            stock("09:05",price=100000,recv="09:05:01"),
            stock("09:05",price=101000,recv="09:05:35"),
            stock("09:10",price=-1),
            stock("09:15",price=float("nan")),
        ]
        kept=observed_stock_rows(points,"FPT")
        self.assertEqual(len(kept),1)
        self.assertEqual(kept[0]["close_price"],101000)

    def test_website_routes_to_parameterized_query_and_no_network_calls(self):
        root=Path(__file__).resolve().parents[1]
        page=(root/"src/app/ws_stock_lookup.py").read_text(encoding="utf-8")
        dashboard=(root/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        self.assertIn("WHERE observed_date=? AND symbol=?",page)
        self.assertIn("render_stock_lookup(",dashboard)
        self.assertIn("query,chosen_date,chosen_index,df,observed_stock_symbols",dashboard)
        self.assertIn('st.query_params.get("symbol")',page)
        self.assertNotIn("requests.get",page)
        self.assertNotIn("VPBANKS_PASSWORD",page)
