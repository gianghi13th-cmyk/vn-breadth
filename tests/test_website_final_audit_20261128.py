"""Final website audit regressions for source integrity and visitor flows.

No VPS, database credentials, NEO access or network calls required.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from src.app.purple_theme import PAGE_INFO
from src.app.ws_advanced_pages import (
    render_comparison, render_market_insight, render_timeline,
)


ROOT=Path(__file__).resolve().parents[1]


def index_row(hhmm, code="VNINDEX", a=18, d=12):
    stamp="2026-11-27T"+hhmm+"+07:00"
    return {
        "index_code":code, "trading_date":"2026-11-27",
        "minute_bucket":stamp, "source_ts":stamp, "received_at":stamp,
        "index_percent_change":1.49 if code=="VNINDEX" else 1.43,
        "index_value":1653.90 if code=="VNINDEX" else 1800,
        "advances":a, "declines":d, "no_change":5,
    }


def mock_streamlit():
    st=MagicMock()
    groups=[]
    def columns(n):
        widgets=[MagicMock() for _ in range(n if isinstance(n,int) else len(n))]
        groups.append(widgets)
        return widgets
    st.columns.side_effect=columns
    st.radio.side_effect=lambda _title,options,**kwargs: options[0]
    st.selectbox.side_effect=lambda _title,options,**kwargs: options[0]
    return st,groups


class WebsiteFinalAuditTests(TestCase):
    def test_unknown_minutes_are_not_called_classified_in_timeline(self):
        rows=[
            index_row("09:00",a=10,d=20),
            index_row("09:01",a=0,d=0),
            index_row("09:02",a=22,d=8),
        ]
        fake,groups=mock_streamlit()
        with patch("src.app.ws_advanced_pages.st",fake):
            render_timeline(pd.DataFrame(rows),mode="dark")
        self.assertGreaterEqual(len(groups),1)
        # 3 source observations, but only 2 are financially classifiable.
        groups[0][2].metric.assert_called_once_with("Mốc phân loại được",2)

    def test_shared_minute_charts_break_over_lunch_and_missing_intervals(self):
        rows=[]
        for stamp in ("09:00","09:01","11:30","13:00","13:01"):
            rows.extend((index_row(stamp),index_row(stamp,"VN30",a=25,d=5)))
        fake,_=mock_streamlit()
        with patch("src.app.ws_advanced_pages.st",fake):
            render_comparison(lambda *_args,**_kwargs: pd.DataFrame(rows),
                              "2026-11-27",mode="dark")
        self.assertEqual(fake.plotly_chart.call_count,2)
        for call in fake.plotly_chart.call_args_list:
            fig=call.args[0]
            self.assertEqual(len(fig.data),2)
            for trace in fig.data:
                self.assertFalse(trace.connectgaps)
                # 09:01 → 11:30 and 11:30 → 13:00 must not connect.
                self.assertGreaterEqual(list(trace.x).count(None),2)
                self.assertEqual(len(trace.x),len(trace.y))

    def test_market_state_chart_uses_actual_dark_theme(self):
        fake,_=mock_streamlit()
        df=pd.DataFrame([index_row("09:00"),index_row("09:01")])
        with patch("src.app.ws_advanced_pages.st",fake):
            render_market_insight(df,df.iloc[-1],mode="dark")
        self.assertTrue(fake.plotly_chart.called)
        fig=fake.plotly_chart.call_args[0][0]
        self.assertEqual(str(fig.layout.paper_bgcolor),"#281936")

    def test_news_route_is_reachable_without_market_database(self):
        source=(ROOT/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        fn=source[source.index("def dashboard():"):]
        self.assertLess(fn.index('if page == "news":'),
                        fn.index("if not DB_PATH.is_file():"))
        self.assertIn("render_news_page()",fn)

    def test_telegram_intro_describes_standalone_bot(self):
        desc=PAGE_INFO["telegram"][2]
        self.assertIn("ngay trong Telegram",desc)
        self.assertNotIn("mở website để kiểm chứng",desc)

    def test_ticker_pdf_download_name_contains_actual_symbol(self):
        source=(ROOT/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        self.assertIn('if report_section == "ticker" and selected_pdf_symbol',source)
        self.assertIn('f"_{selected_pdf_symbol}"',source)

    def test_streamlit_minimum_supports_fragment_and_modern_width_widgets(self):
        source=(ROOT/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        requirements=(ROOT/"requirements_full_market.txt").read_text(encoding="utf-8")
        self.assertIn('@st.fragment(run_every="30s")',source)
        self.assertIn('width="stretch"',source)
        self.assertIn("streamlit>=1.53",requirements)
