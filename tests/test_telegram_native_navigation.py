"""Telegram-native VN-Breadth navigation and genuine read-only stock analysis.

Uses a tiny ephemeral SQLite fixture, never any live NEO, Telegram or RSS API.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.alerts.telegram_assistant import (
    WELCOME, COMMANDS, HELP, bot_analysis_menu, command_response,
    read_stock_rows, stock_message, welcome_keyboard, website_message,
)
from src.alerts.telegram_companion import short_brief

NOW = datetime(2026, 11, 27, 19, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
URL = "https://private-demo.example.com/?token=DO_NOT_SHOW"


def index_row(t="13:00"):
    ts = f"2026-11-27T{t}+07:00"
    return dict(
        trading_date="2026-11-27", index_code="VNINDEX",
        minute_bucket=ts, source_ts=ts, received_at=ts,
        index_value=1653.9, index_percent_change=1.49,
        advances=217, declines=93, no_change=59,
    )


def stock_row(code="FPT", t="13:00", *, day="2026-11-27", price=110000):
    ts = f"{day}T{t}+07:00"
    return dict(
        symbol=code, observed_date=day,
        minute_bucket=ts, received_at=ts,
        close_price=price, ref_price=100000, percent_price_change=10.0,
        total_trading_volume=250000, total_trading_value=12000000000,
        foreign_net_value=None,
    )


def market_reader(code, now):
    rows = [index_row()] if code == "VNINDEX" else []
    return "2026-11-27", rows, len(rows)


class NativeBotTests(TestCase):
    def test_start_keyboard_and_slash_menu_have_no_fake_web_shortcut(self):
        self.assertNotIn("/open VNINDEX", WELCOME)
        self.assertNotIn("HTTPS", WELCOME)
        self.assertIn("/chart VNINDEX", WELCOME)
        self.assertIn("/stock FPT", WELCOME)
        self.assertIn("VPBankS NEO", WELCOME)
        keyboard = welcome_keyboard()["keyboard"]
        self.assertIn(["/chart VNINDEX", "/chart VN30"], keyboard)
        self.assertIn(["/alerts VNINDEX", "/alerts VN30"], keyboard)
        self.assertNotIn("/open VNINDEX", sum(keyboard, []))
        commands = {name for name, _ in COMMANDS}
        self.assertNotIn("open", commands)
        self.assertNotIn("website", commands)
        self.assertIn("stock", commands)
        self.assertIn("chart", commands)
        self.assertIn("/quality", HELP)

    def test_legacy_open_and_website_are_safe_bot_native_menus(self):
        with patch.dict(os.environ, {"VNBREADTH_PUBLIC_WEB_URL": URL}):
            for cmd in ("/open VNINDEX", "/open VN30", "/website"):
                msg = command_response(cmd, market_reader, None, NOW)
                self.assertIn("/chart", msg)
                self.assertIn("/stock FPT", msg)
                self.assertNotIn("http://", msg)
                self.assertNotIn("https://", msg)
                self.assertNotIn("localhost", msg)
            self.assertIn("/brief VN30", bot_analysis_menu("VN30"))
            self.assertIn("/quality", website_message())
            self.assertIn("/chart VNINDEX", command_response(
                "/brief VNINDEX", market_reader, None, NOW
            ))
        self.assertIn("Cách dùng", command_response(
            "/open VN100", market_reader, None, NOW
        ))

    def test_exact_readonly_sqlite_stock_observations_and_same_day_index(self):
        with TemporaryDirectory() as temp:
            db = Path(temp) / "vn_breadth.db"
            con = sqlite3.connect(db)
            try:
                con.execute(
                    """CREATE TABLE ws_stock_snapshots (
                        symbol TEXT, observed_date TEXT, minute_bucket TEXT,
                        received_at TEXT, close_price REAL, ref_price REAL,
                        percent_price_change REAL, total_trading_volume REAL,
                        total_trading_value REAL, foreign_net_value REAL
                    )"""
                )
                con.execute(
                    """CREATE TABLE ws_index_snapshots (
                        trading_date TEXT, index_code TEXT, minute_bucket TEXT,
                        source_ts TEXT, received_at TEXT, index_value REAL,
                        index_percent_change REAL, advances INTEGER,
                        declines INTEGER, no_change INTEGER
                    )"""
                )
                sr=stock_row()
                old=stock_row(day="2026-11-26",price=99999)
                other=stock_row("HPG",price=40000)
                future=stock_row(day="2026-11-30",price=123000)
                columns=tuple(sr)
                sql="INSERT INTO ws_stock_snapshots ("+",".join(columns)+") VALUES ("+(",".join("?" for _ in columns))+")"
                for item in (sr,old,other,future):
                    con.execute(sql,[item[k] for k in columns])
                idx=index_row()
                con.execute(
                    "INSERT INTO ws_index_snapshots ("+(",".join(idx))+") VALUES ("+
                    (",".join("?" for _ in idx))+")",tuple(idx.values())
                )
                con.commit()
            finally:
                con.close()
            day, stocks, index = read_stock_rows("FPT",NOW,db_path=db)
            self.assertEqual(day,"2026-11-27")
            self.assertEqual(len(stocks),1)
            self.assertEqual(stocks[0]["close_price"],110000)
            self.assertEqual(len(index),1)
            self.assertTrue(all(x["trading_date"]==day for x in index))
            msg=stock_message("FPT",NOW,db_path=db)
            self.assertIn("CỔ PHIẾU FPT",msg)
            self.assertIn("110.000 đồng/CP",msg)
            self.assertIn("SO SÁNH VỚI VNINDEX",msg)
            self.assertIn("PHẠM VI & GIỚI HẠN",msg)
            self.assertNotIn("123.000 đồng/CP",msg)
            self.assertNotIn("https://",msg)
            self.assertLess(len(msg),3900)
            with patch("src.alerts.telegram_assistant.read_stock_rows",
                       return_value=(day,stocks,index)):
                answer=command_response("/stock FPT",market_reader,None,NOW)
            self.assertIn("110.000 đồng/CP",answer)
            self.assertIn("Chưa có",stock_message("VCB",NOW,db_path=db))
            self.assertIn("Cách dùng",stock_message("../FPT",NOW,db_path=db))

    def test_no_db_no_stock_price_is_fabricated(self):
        with TemporaryDirectory() as tmp:
            msg=stock_message("FPT",NOW,db_path=Path(tmp)/"missing.db")
        self.assertIn("Chưa có bản tin",msg)
        self.assertNotIn("110.000",msg)
