"""Evidence-based Vietnamese analysis and five-source RSS regression tests."""
from __future__ import annotations

from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

from src.analytics.ws_editorial_insights import market_story
from src.news.rss_context import FEEDS, _safe_article_url, fetch_headlines, parse_feed


def row(t, *, a=164,d=136,flat=68,pct=.49,index=1250.5):
    stamp=f"2026-11-23T{t}+07:00"
    return {
        "trading_date":"2026-11-23", "index_code":"VNINDEX",
        "minute_bucket":stamp,"source_ts":stamp,"received_at":stamp,
        "index_value":index,"index_percent_change":pct,
        "advances":a,"declines":d,"no_change":flat,
    }


def xml_for(url,title="Tin thị trường chứng khoán"):
    return (
        '<rss><channel><item><title>'+title+'</title>'
        '<link>'+url+'</link>'
        '<pubDate>Mon, 23 Nov 2026 09:30:00 +0700</pubDate>'
        '</item></channel></rss>'
    ).encode("utf-8")


class EditorialAndNewsTests(TestCase):
    def test_example_164_vs_136_is_explained_correctly(self):
        result=market_story([row("15:05")],"VNINDEX")
        self.assertIn("164 mã tăng",result["snapshot"])
        self.assertIn("136 mã giảm",result["snapshot"])
        self.assertIn("68 mã đứng giá",result["snapshot"])
        self.assertIn("+28",result["snapshot"])
        self.assertIn("54,7%",result["snapshot"])
        self.assertIn("0,49%",result["snapshot"])
        self.assertEqual(result["label"],"Tăng đồng thuận")
        self.assertIn("không tính mã đứng giá",result["snapshot"])
        self.assertIn("không phải",result["caveat"])

    def test_late_confirmation_does_not_erase_earlier_divergence(self):
        data=[
            row("13:00",a=10,d=20,pct=.5,index=1200),
            row("13:01",a=10,d=20,pct=.6,index=1201),
            row("13:20",a=164,d=136,pct=.49,index=1202),
        ]
        result=market_story(data,"VNINDEX")
        self.assertEqual(result["label"],"Tăng đồng thuận")
        self.assertEqual(result["divergent_count"],2)
        self.assertEqual(result["episode_count"],1)
        self.assertEqual(result["gap_count"],1)
        self.assertIn("13:00",result["episodes"])
        self.assertIn("13:01",result["episodes"])
        self.assertIn("không chứng minh",result["episodes"])
        self.assertIn("2 mốc lệch pha",result["session"])

    def test_missing_fields_are_not_fabricated(self):
        data=row("13:00")
        data["advances"]=None
        result=market_story([data],"VNINDEX")
        self.assertEqual(result["label"],"Thiếu dữ liệu")
        self.assertIn("Chưa có đủ số liệu",result["snapshot"])
        self.assertIn("không tự suy diễn",result["meaning"])
        self.assertEqual(market_story([],"VN30")["total"],0)

    def test_five_distinct_approved_rss_feeds(self):
        self.assertEqual(len(FEEDS),5)
        urls=[url for _,url in FEEDS]
        self.assertTrue(all(url.startswith("https://") for url in urls))
        self.assertEqual(len(set(urls)),5)
        for domain in ("vnexpress.net","vietstock.vn","cafef.vn",
                       "vneconomy.vn","bnews.vn"):
            self.assertTrue(any(domain in url for url in urls))

    def test_new_hosts_accept_real_articles_but_reject_lookalikes(self):
        for url in (
            "https://cafef.vn/chung-khoan-news.chn",
            "https://vneconomy.vn/thi-truong-123.htm",
            "https://bnews.vn/thi-truong-123.htm",
        ):
            self.assertEqual(_safe_article_url(url),url)
            self.assertEqual(len(parse_feed(xml_for(url),"Thử")),1)
        for url in (
            "http://cafef.vn/x", "https://cafef.vn.evil.com/x",
            "https://evil.com/fake", "https://user:password@bnews.vn/x",
            "https://bnews.vn:8443/path", "javascript:alert(1)",
        ):
            self.assertIsNone(_safe_article_url(url))
            self.assertEqual(parse_feed(xml_for(url),"Thử"),[])

    def test_rss_outage_is_independent_per_source(self):
        class FakeResponse:
            def __init__(self,data):
                self.data=data
            def __enter__(self):
                return self
            def __exit__(self,*args):
                return None
            def read(self,size):
                return self.data[:size]
        def fetch(request,timeout):
            if "bnews.vn" in request.full_url:
                raise TimeoutError("stubbed outage")
            domain = request.full_url.split("/")[2]
            return FakeResponse(xml_for(f"https://{domain}/news-123.html",domain))
        with patch("src.news.rss_context.urlopen",side_effect=fetch):
            news, errors=fetch_headlines()
        self.assertEqual(len(news),4)
        self.assertEqual(len(errors),1)
        self.assertIn("BNEWS",errors[0])
        self.assertEqual(len({r["source"] for r in news}),4)
