"""Heatmap browsing regression: no 72-stock data loss or fake quotes."""
from __future__ import annotations

from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from src.analytics.ws_heatmap_pagination import (
    HEATMAP_PAGE_SIZE,heatmap_page_count,ordered_heatmap_items,
    slice_heatmap_page,
)
from src.app.ws_advanced_pages import render_stock_distribution


def mocked_streamlit():
    st=MagicMock()
    st.columns.side_effect=lambda value:[
        MagicMock() for _ in range(value if isinstance(value,int) else len(value))
    ]
    st.tabs.side_effect=lambda labels:[MagicMock() for _ in labels]
    st.selectbox.side_effect=lambda title,options,**kwargs:options[0]
    return st


def sample(size=356):
    return [
        dict(
            symbol=f"X{i+1000}",
            percent_price_change=(i-178)/20,
            total_trading_value=1_000_000_000*(i+1),
            foreign_net_value=10_000*(i-178),
        )
        for i in range(size)
    ]


def items_for_analytics(size=356):
    return [
        dict(symbol=r["symbol"],_change=r["percent_price_change"])
        for r in sample(size)
    ]


class HeatmapBrowsingTests(TestCase):
    def test_356_valid_stocks_are_all_accessible_across_five_pages(self):
        ordered=ordered_heatmap_items(items_for_analytics())
        self.assertEqual(len(ordered),356)
        self.assertEqual(heatmap_page_count(ordered),5)
        self.assertEqual(len(slice_heatmap_page(ordered,1)),HEATMAP_PAGE_SIZE)
        self.assertEqual(len(slice_heatmap_page(ordered,5)),68)
        flat=[
            row["symbol"]
            for page in range(1,6)
            for row in slice_heatmap_page(ordered,page)
        ]
        self.assertEqual(len(flat),len(set(flat)))
        self.assertEqual(set(flat),{f"X{i+1000}" for i in range(356)})
        self.assertEqual(
            [abs(x["_change"]) for x in ordered],
            sorted((abs(x["_change"]) for x in ordered),reverse=True),
        )

    def test_no_nan_invalid_symbol_duplicates_or_missing_returns(self):
        rows=[
            {"symbol":"FPT","_change":-6.98},
            {"symbol":"HPG","_change":6.90},
            {"symbol":"FPT","_change":-6.98},
            {"symbol":"MBB","_change":None},
            {"symbol":"VCB","_change":float("nan")},
            {"symbol":"../../secret","_change":4.2},
            {"symbol":"GOOD","_change":float("inf")},
        ]
        ordered=ordered_heatmap_items(rows)
        self.assertEqual([r["symbol"] for r in ordered],["FPT","HPG"])
        self.assertEqual(heatmap_page_count([]),0)
        for page in (0,3,-1):
            with self.assertRaises(ValueError):
                slice_heatmap_page(ordered,page)
        with self.assertRaises(ValueError):
            heatmap_page_count(ordered,page_size=0)

    def test_heatmap_button_selects_shared_detail_panel_without_duplicate(self):
        st=mocked_streamlit()
        st.session_state={}
        st.query_params={"page":"stocks","date":"2026-11-23",
                         "index":"VNINDEX","theme":"dark"}
        st.button.return_value=True
        codes=sample(77)
        codes.append(dict(
            symbol="FPT",percent_price_change=3.25,
            total_trading_value=900_000_000,
            foreign_net_value=0,
        ))
        def choose(title,options,**kw):
            if title.startswith("Chọn trang bản đồ"):
                return 2
            if title.startswith("Chọn một mã bất kỳ"):
                self.assertIn("FPT",options)
                self.assertEqual(len(options),78)
                return "FPT"
            return options[0]
        st.selectbox.side_effect=choose
        with patch("src.app.ws_advanced_pages.st",st),patch(
            "src.app.ws_stock_lookup.st",st
        ):
            render_stock_distribution(
                pd.DataFrame(codes),"Toàn bộ VNINDEX","light",
                chosen_date="2026-11-23",
            )
        self.assertEqual(st.session_state["vb_stock_lookup_2026-11-23"],"FPT")
        self.assertEqual(st.session_state["vb_stock_requested_2026-11-23"],"FPT")
        self.assertEqual(st.query_params["symbol"],"FPT")
        self.assertEqual(st.query_params["page"],"stocks")
        self.assertEqual(st.query_params["date"],"2026-11-23")
        self.assertTrue(any(
            "phân tích bên dưới" in call.args[0]
            for call in st.button.call_args_list
        ))

    def test_no_unrequested_detail_render(self):
        st=mocked_streamlit()
        st.session_state={}
        st.query_params={}
        st.button.return_value=False
        with patch("src.app.ws_advanced_pages.st",st),patch(
            "src.app.ws_stock_lookup.st",st
        ):
            render_stock_distribution(
                pd.DataFrame(sample(5)),"Riêng VN30","light",
                chosen_date="2026-11-23",
            )
        self.assertEqual(st.session_state,{})
        self.assertNotIn("symbol",st.query_params)

    def test_only_one_research_panel_after_heatmap_in_stocks_page(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        dashboard=(root/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        stock_block=dashboard[
            dashboard.index("def render_stocks_or_report"):
            dashboard.index("def dashboard()")
        ]
        self.assertEqual(stock_block.count("render_stock_lookup("),1)
        self.assertLess(stock_block.index("render_stock_distribution("),
                        stock_block.index("render_stock_lookup("))
        heatmap=(root/"src/app/ws_advanced_pages.py").read_text(encoding="utf-8")
        self.assertNotIn("render_stock_analysis(",heatmap)
        self.assertIn("select_stock_from_heatmap(selected,chosen_date)",heatmap)

    def test_shared_lookup_renders_requested_or_heatmap_symbol_once(self):
        from src.app.ws_stock_lookup import (
            render_stock_lookup, select_stock_from_heatmap,
        )
        st=mocked_streamlit()
        st.session_state={}
        st.query_params={"page":"stocks","symbol":"FPT","theme":"light"}
        with patch("src.app.ws_stock_lookup.st",st),patch(
            "src.app.ws_stock_lookup.render_stock_analysis"
        ) as details:
            render_stock_lookup(lambda *_:None,"2026-11-23","VNINDEX",
                                pd.DataFrame(),["FPT","CCC"])
            details.assert_called_once()
            self.assertEqual(details.call_args.args[-1],"FPT")
            self.assertEqual(st.session_state["vb_stock_lookup_2026-11-23"],"FPT")

            # A click above the single widget changes the same lookup.
            details.reset_mock()
            self.assertTrue(select_stock_from_heatmap("CCC","2026-11-23"))
            render_stock_lookup(lambda *_:None,"2026-11-23","VNINDEX",
                                pd.DataFrame(),["FPT","CCC"])
            details.assert_called_once()
            self.assertEqual(details.call_args.args[-1],"CCC")
            self.assertEqual(st.query_params["symbol"],"CCC")
            self.assertEqual(st.query_params["theme"],"light")
            self.assertFalse(select_stock_from_heatmap("../token","2026-11-23"))
            self.assertEqual(st.query_params["symbol"],"CCC")
