"""Homepage regression: factual brief, no duplicate MA feature, usable links."""
from __future__ import annotations

from pathlib import Path
from unittest import TestCase

from src.analytics.ws_home_highlights import home_takeaway
from src.app.purple_theme import NAV_CHILDREN, PAGE_INFO, VALID_PAGES, PAGES


def index_row(code,time="13:00",*,date="2026-11-23",value=1250,
              change=.49,advances=164,declines=136):
    ts=f"{date}T{time}+07:00"
    return {
        "index_code":code,"trading_date":date,
        "minute_bucket":ts,"source_ts":ts,"received_at":ts,
        "index_value":value,"index_percent_change":change,
        "advances":advances,"declines":declines,"no_change":68,
    }


class HomeClarityTests(TestCase):
    def test_home_highlights_are_source_based_and_readable(self):
        item=home_takeaway([index_row("VNINDEX")],"VNINDEX")
        self.assertEqual(item["label"],"Tăng đồng thuận")
        self.assertIn("1.250,00 điểm",item["value"])
        self.assertIn("0,49%",item["change"])
        self.assertIn("164 mã tăng, 136 mã giảm",item["breadth"])
        self.assertIn("+28 mã",item["breadth"])
        self.assertIn("23/11/2026 13:00",item["source_time"])
        self.assertIn("mốc lệch pha",item["observations"])

    def test_homepage_explains_last_observation_vs_session_majority(self):
        from src.analytics.ws_editorial_insights import market_story
        data=[
            index_row("VNINDEX","13:00",advances=10,declines=90),
            index_row("VNINDEX","13:01",advances=20,declines=80),
            index_row("VNINDEX","13:05",advances=164,declines=136),
        ]
        site=home_takeaway(data,"VNINDEX")
        self.assertEqual(site["label"],"Tăng đồng thuận")
        self.assertEqual(
            site["key_finding"],market_story(data,"VNINDEX")["key_finding"]
        )
        self.assertIn("đa số mốc đã quan sát",site["key_finding"])
        self.assertEqual(site["source_rows"],3)

    def test_two_indices_never_overwrite_each_other_at_the_same_time(self):
        rows=[
            index_row("VNINDEX",change=.49,advances=164,declines=136),
            index_row("VN30",change=.8,advances=8,declines=20),
            index_row("VNINDEX","13:01",change=.5,advances=160,declines=140),
            index_row("VN30","13:01",change=.7,advances=9,declines=21),
        ]
        vni=home_takeaway(rows,"VNINDEX")
        vn30=home_takeaway(rows,"VN30")
        self.assertEqual(vni["label"],"Tăng đồng thuận")
        self.assertEqual(vn30["label"],"Chỉ số tăng, độ rộng âm")
        self.assertEqual(vni["source_rows"],2)
        self.assertEqual(vn30["source_rows"],2)
        self.assertIn("160 mã tăng",vni["breadth"])
        self.assertIn("9 mã tăng",vn30["breadth"])

    def test_last_session_does_not_mix_prior_days(self):
        rows=[
            index_row("VNINDEX","13:00",date="2026-11-20",
                      advances=10,declines=20),
            index_row("VNINDEX","13:00",date="2026-11-23",
                      advances=164,declines=136),
        ]
        result=home_takeaway(rows,"VNINDEX")
        self.assertEqual(result["day"],"2026-11-23")
        self.assertEqual(result["source_rows"],1)

    def test_no_data_or_wrong_index_never_creates_fictional_summary(self):
        self.assertIsNone(home_takeaway([],"VNINDEX"))
        self.assertIsNone(home_takeaway([index_row("VN30")],"VNINDEX"))
        with self.assertRaises(ValueError):
            home_takeaway([index_row("VNINDEX")],"HOSE")

    def test_ma_page_removed_from_navigation_and_dashboard(self):
        self.assertNotIn("participation",VALID_PAGES)
        self.assertNotIn("participation",PAGE_INFO)
        self.assertNotIn("participation",dict(PAGES))
        self.assertNotIn("participation",
                         [p for group in NAV_CHILDREN.values() for p,_ in group])
        root=Path(__file__).resolve().parents[1]
        dashboard=(root/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        self.assertIn('was_ma_link = requested == "participation"',dashboard)
        self.assertIn('render_home_snapshot(query)',dashboard)
        self.assertNotIn("render_ma_participation(",dashboard)
        product=(root/"src/app/ws_product_pages.py").read_text(encoding="utf-8")
        self.assertNotIn("def render_ma_participation",product)

    def test_home_explains_real_problem_and_existing_user_journeys(self):
        root=Path(__file__).resolve().parents[1]
        s=(root/"src/app/purple_theme.py").read_text(encoding="utf-8")
        for phrase in (
            "VNINDEX xanh, nhưng nhiều cổ phiếu vẫn đỏ?",
            "TẠI SAO CÓ VN-BREADTH?",
            "WEBSITE GIÚP BẠN LÀM GÌ?",
            "TÌM MỘT MÃ CỔ PHIẾU",
            "SAU CẢNH BÁO THÌ SAO?",
            "không phải lệnh bán hay dự báo giá sẽ giảm",
        ):
            self.assertIn(phrase,s)

    def test_existing_heatmap_enhanced_not_replaced_with_fake_market_map(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/"src/app/ws_advanced_pages.py").read_text(encoding="utf-8")
        self.assertIn('st.plotly_chart(figure,width="stretch")',source)
        self.assertNotIn("use_container_width=",source)
        self.assertNotIn("select_stock_from_heatmap(",source)
        self.assertNotIn("ws_heatmap_lookup_",source)
        self.assertNotIn("ws_heatmap_open_",source)
        self.assertNotIn("render_stock_analysis(",source)
        self.assertIn("slice_heatmap_page(items,int(page))",source)
        self.assertIn("mỗi trang nhiều nhất",source)
        self.assertNotIn("st.query_params[\"symbol\"]=selected",source)
        self.assertIn("Điểm nhấn cổ phiếu từ mẫu đã lưu",source)
