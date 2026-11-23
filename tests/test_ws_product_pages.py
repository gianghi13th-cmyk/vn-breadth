"""Streamlit page smoke tests; no RSS, Telegram or historical-data I/O."""
from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pandas as pd

from src.app.ws_product_pages import (
    render_health_card, render_investigation,
    render_news_page,
)


def sample(minute, *, a=10, d=20, index=100):
    timestamp=f"2026-11-23T{minute}+07:00"
    return dict(trading_date="2026-11-23",index_code="VNINDEX",
                minute_bucket=timestamp,source_ts=timestamp,received_at=timestamp,
                index_value=index,index_percent_change=.5,
                advances=a,declines=d,no_change=5)


class ProductPagesSmokeTests(TestCase):
    def setUp(self):
        self.st=MagicMock()
        self.st.columns.side_effect=lambda n: [
            MagicMock() for _ in range(n if isinstance(n,int) else len(n))
        ]
        self.st.selectbox.return_value=0
        self.st.button.return_value=False
        self.patch=patch("src.app.ws_product_pages.st",self.st)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_health_cards_accept_source_rows(self):
        df=pd.DataFrame([sample("09:00"),sample("09:01",a=20,d=10)])
        render_health_card(df)
        self.assertTrue(self.st.columns.called)
        self.assertTrue(self.st.info.called)

    def test_investigation_evidence_and_export(self):
        df=pd.DataFrame([sample("09:00"),sample("09:01"),sample("09:10",a=20,d=10)])
        render_investigation(df,"VNINDEX")
        self.assertTrue(self.st.dataframe.called)
        self.assertTrue(self.st.download_button.called)

    def test_news_uses_stubbed_rss_only(self):
        article={"source":"VnExpress Kinh doanh","title":"Thị trường",
                 "url":"https://vnexpress.net/example.html",
                 "published_at":datetime(2026,11,23,9,tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))}
        self.st.selectbox.return_value="Tất cả"
        self.st.text_input.return_value=""
        with patch("src.app.ws_product_pages.recent_news",return_value=([article],[])):
            render_news_page()
        self.assertTrue(self.st.link_button.called)

    def test_retired_ma_screen_is_not_part_of_public_product_pages(self):
        from src.app import ws_product_pages
        self.assertFalse(hasattr(ws_product_pages, "render_ma_participation"))
        # Daily-price MA research math remains separately unit-testable,
        # but the app no longer requires historical CSV files to load.
        self.assertFalse(hasattr(ws_product_pages, "read_daily_price_csv"))
