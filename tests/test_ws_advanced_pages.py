"""Offline component smoke tests: construct real Plotly figures for every feature.

Streamlit UI methods are mocked, but no financial calculations are mocked.
This catches trace/layout validation errors before the user opens the website.
"""
from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock, patch

import pandas as pd

from src.app.ws_advanced_pages import (
    render_comparison, render_event_validation, render_market_insight,
    render_quality_hub, render_stock_distribution, render_timeline,
)


def sample_row(minute, code="VNINDEX", *, index=100, change=.5, a=20, d=10):
    timestamp=f"2026-11-20T{minute}+07:00"
    return {
        "index_code":code, "trading_date":"2026-11-20",
        "minute_bucket":timestamp, "source_ts":timestamp, "received_at":timestamp,
        "index_percent_change":change, "index_value":index,
        "advances":a,"declines":d,"no_change":2,
    }


def mocked_streamlit():
    st = MagicMock()
    st.columns.side_effect=lambda value: [
        MagicMock() for _ in range(value if isinstance(value,int) else len(value))
    ]
    st.tabs.side_effect=lambda labels: [MagicMock() for _ in labels]
    st.radio.side_effect=lambda title,options,**kwargs: options[0]
    st.selectbox.side_effect=lambda title,options,**kwargs: (
        15 if "Mốc quan sát" in title else options[0]
    )
    st.slider.return_value=(datetime(2026,11,20,9).time(),
                            datetime(2026,11,20,15,10).time())
    return st


class AdvancedPagesSmokeTests(TestCase):
    def setUp(self):
        self.df=pd.DataFrame([
            sample_row("09:00",index=100,change=.5,a=10,d=20),
            sample_row("09:01",index=100.2,change=.7,a=10,d=20),
            sample_row("09:15",index=99.4,change=-.2,a=12,d=18),
            sample_row("09:30",index=100.8,change=.2,a=22,d=12),
        ])
        self.st=mocked_streamlit()
        self.patch=patch("src.app.ws_advanced_pages.st",self.st)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_brief_component(self):
        render_market_insight(self.df,self.df.iloc[-1])
        self.assertTrue(self.st.metric.called or self.st.columns.called)

    def test_timeline_component(self):
        render_timeline(self.df,mode="dark")
        self.assertTrue(self.st.plotly_chart.called)
        self.assertTrue(self.st.download_button.called)

    def test_stock_distribution_all_three_internal_tabs(self):
        stock=pd.DataFrame([
            dict(symbol="FPT",percent_price_change=1.2,total_trading_value=4e11,
                 foreign_net_value=1e9),
            dict(symbol="HPG",percent_price_change=-1.8,total_trading_value=2e11,
                 foreign_net_value=-2e9),
            dict(symbol="VPB",percent_price_change=0,total_trading_value=1e11,
                 foreign_net_value=0),
        ])
        render_stock_distribution(stock,"VNINDEX",mode="dark")
        self.assertGreaterEqual(self.st.plotly_chart.call_count,3)
        self.assertTrue(self.st.tabs.called)

    def test_compare_component_and_csv(self):
        mixed=pd.DataFrame([
            sample_row("09:00",code="VNINDEX"),
            sample_row("09:00",code="VN30",change=.2,a=12,d=10),
            sample_row("09:01",code="VNINDEX",index=100.1),
            sample_row("09:01",code="VN30",change=.4,a=14,d=9),
        ])
        def query(sql,params=()):
            return mixed
        render_comparison(query,"2026-11-20","dark")
        self.assertEqual(self.st.plotly_chart.call_count,2)
        self.assertTrue(self.st.download_button.called)

    def test_quality_component(self):
        daily=pd.DataFrame([
            dict(trading_date="2026-11-20",index_code="VNINDEX",snapshots=3,
                 first_minute="2026-11-20T09:00+07:00",
                 last_minute="2026-11-20T09:30+07:00",
                 last_received="2026-11-20T09:30+07:00"),
            dict(trading_date="2026-11-20",index_code="VN30",snapshots=1,
                 first_minute="2026-11-20T09:00+07:00",
                 last_minute="2026-11-20T09:00+07:00",
                 last_received="2026-11-20T09:00+07:00"),
        ])
        both=self.df.copy()
        both=pd.concat([both,pd.DataFrame([sample_row("09:00",code="VN30")])],
                       ignore_index=True)
        def query(sql,params=()):
            return daily if "GROUP BY trading_date,index_code" in sql else both
        render_quality_hub(query,["2026-11-20"],mode="light")
        self.assertTrue(self.st.plotly_chart.called)
        self.assertTrue(self.st.download_button.called)

    def test_event_validation_and_csv(self):
        render_event_validation(lambda *a,**kw:self.df,self.df,
                                "VNINDEX","2026-11-20",mode="light")
        self.assertTrue(self.st.download_button.called)


if __name__ == "__main__":
    import unittest
    unittest.main()
