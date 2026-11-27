"""Visual-pagination regressions using dense, synthetic observations.

The production PDFs dated 2026-11-27 had two nearly empty overflow
pages in the full report and a caveat-only third page in the brief.
Tests do not ship or invent exchange observations: every row here is
explicit synthetic test data and never inserted into the database.
"""
from __future__ import annotations

import re
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.analytics.ws_stock_insights import stock_story
from src.reports import premium_report
from src.reports.pdf_sections import build_section_pdf

TZ=ZoneInfo("Asia/Ho_Chi_Minh")
DAY="2026-11-27"


def report_fixture():
    start_am=datetime(2026,11,27,9,0,tzinfo=TZ)
    start_pm=datetime(2026,11,27,13,18,tzinfo=TZ)
    clocks=[start_am+timedelta(minutes=i) for i in range(151)]
    clocks += [start_pm+timedelta(minutes=i) for i in range(108)]
    assert len(clocks)==259 and clocks[-1].strftime("%H:%M")=="15:05"
    rows=[]
    for i,t in enumerate(clocks):
        valid=i>=15
        rows.append({
            "trading_date":DAY,"index_code":"VNINDEX",
            "minute_bucket":t.isoformat(timespec="minutes"),
            "source_ts":t.isoformat(timespec="seconds"),
            "received_at":(t+timedelta(seconds=5)).isoformat(),
            "index_value":1624.4 + 29.5*i/258,
            "index_percent_change":1.49,
            "advances":217 if valid else 0,
            "declines":93 if valid else 0,
            "no_change":59,
            "total_value":1_000_000_000_000+i*2_000_000_000,
        })
    dates=["2026-11-18","2026-11-19","2026-11-20",
           "2026-11-23","2026-11-25","2026-11-26",DAY]
    points=[1703.01,1689.62,1688.79,1697.14,1687.45,1629.68,1653.90]
    diffs=[-208,-100,-121,28,-154,-244,124]
    history=[]
    for i, (date, point, diff) in enumerate(zip(dates,points,diffs)):
        a=(369+diff)//2
        d=369-a
        history.append({
            "trading_date":date,"index_value":point,
            "advances":a,"declines":d,"no_change":0,
            "first_minute":f"{date}T"+("10:06" if i==0 else "09:00")+"+07:00",
            "last_minute":f"{date}T15:05+07:00",
            "snapshot_count":100 if i==0 else 259,
            "total_value":2_000_000_000_000+i*125_000_000_000,
        })
    stocks=[]
    for i in range(357):
        change=((i%25)-12)*.52
        stocks.append({
            "symbol":f"TK{i:03d}","close_price":10000+i*33,
            "percent_price_change":change,
            "total_trading_value":1_000_000_000+i*2_100_000_000,
            "foreign_net_value":(i%19-9)*43_000_000,
        })
    compared=[dict(r) for r in rows]
    compared += [dict(r,index_code="VN30",index_value=r["index_value"]+150,
                      index_percent_change=1.43,advances=26,declines=4,
                      no_change=0) for r in rows]
    return dict(
        index_code="VNINDEX",trading_date=DAY,
        index_rows=rows + [dict(rows[20]) for _ in range(89)],
        history_rows=history,stock_rows=stocks,
        membership={
            "group":"Toàn bộ VNINDEX","expected":400,
            "as_of":DAY,"source":"NEO",
        },
        compare_rows=compared,event_rows=[],
    )


def pages(pdf):
    return len(re.findall(rb"/Type\s*/Page\b",pdf))


class PDF20261127ReleaseTests(unittest.TestCase):
    def test_dense_brief_has_cover_plus_one_complete_body_page(self):
        result=build_section_pdf(section="brief",**report_fixture())
        self.assertEqual(pages(result),2)

    def test_dense_full_report_has_no_separate_remainder_pages(self):
        result=build_section_pdf(section="full",**report_fixture())
        # Cover + 12 intentionally paginated analytical sections, unlike
        # 15 pages where page 3 / 8 contained one orphan paragraph each.
        self.assertLessEqual(pages(result),13)
        self.assertGreaterEqual(pages(result),12)

    def test_cover_identifies_actual_stock_basket(self):
        captured=[]
        original=premium_report._cover
        def record(canvas,doc,metadata):
            captured.append(dict(metadata))
            return original(canvas,doc,metadata)
        args=report_fixture()
        args["membership"]["group"]="VNINDEX ngoài VN30"
        with patch.object(premium_report,"_cover",side_effect=record):
            result=build_section_pdf(section="full",**args)
        self.assertTrue(result.startswith(b"%PDF-"))
        self.assertEqual(captured[0]["group"],"VNINDEX ngoài VN30")

    def test_brief_headline_matches_index_direction(self):
        headings=[]
        original=premium_report._section
        def capture(*args,**kwargs):
            headings.append(args[3])
            return original(*args,**kwargs)
        data=report_fixture()
        data["index_rows"]=[
            dict(row,index_percent_change=-1.2) for row in data["index_rows"]
        ]
        with patch.object(premium_report,"_section",side_effect=capture):
            build_section_pdf(section="brief",**data)
        self.assertTrue(any("Chỉ số giảm" in t for t in headings))

    def test_stock_evolution_uses_correct_verb_for_down_move(self):
        day="2026-11-27"
        obs=[]
        for i,price in enumerate((14700,14200)):
            t=datetime(2026,11,27,9,0,tzinfo=TZ)+timedelta(minutes=5*i)
            obs.append({
                "symbol":"AAN","observed_date":day,
                "minute_bucket":t.isoformat(timespec="minutes"),
                "received_at":t.isoformat(timespec="seconds"),
                "close_price":price,"ref_price":14800,
                "percent_price_change":-4.05,
            })
        source=[{
            "index_code":"VNINDEX","source_ts":obs[-1]["received_at"],
            "index_percent_change":1.49,
        }]
        result=stock_story("AAN",obs,source,"VNINDEX")
        self.assertIn("14.700 giảm xuống 14.200",result["evolution"])
        self.assertNotIn("14.700 lên 14.200",result["evolution"])
