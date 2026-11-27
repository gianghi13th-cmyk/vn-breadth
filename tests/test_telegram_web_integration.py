"""Offline cross-channel tests: browser deep links, safe identity and bot analytics."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zoneinfo import ZoneInfo

from src.alerts.telegram_web_bridge import (
    LINK_TARGETS, bot_deep_link, clean_bot_username, public_dashboard_link,
    read_public_identity, write_public_identity,
)
from src.alerts.telegram_assistant import (
    WELCOME, COMMANDS, HELP, welcome_keyboard, welcome_with_context,
    telegram_api, send_assistant_message, command_response,
    compare_message, status_message, quality_message,
)

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 23, 19, 0, tzinfo=TZ)
TOKEN = "123456789:abcdefghijklmnopqrstuvwxyz"


def minute(t, code="VNINDEX", *, change=.7, a=20, d=10, date="2026-11-23"):
    iso=f"{date}T{t}+07:00"
    return {
        "trading_date":date, "index_code":code,
        "minute_bucket":iso, "source_ts":iso, "received_at":iso,
        "index_value":1234.5, "index_percent_change":change,
        "advances":a, "declines":d, "no_change":3,
    }


def reader(code, now):
    if code=="VNINDEX":
        rows=[minute("09:00"),minute("09:10"),minute("13:00"),
              minute("13:01")]
    else:
        rows=[minute("09:00","VN30",change=.1,a=4,d=8),
              minute("13:00","VN30",change=-.2,a=3,d=9),
              minute("13:01","VN30",change=-.3,a=3,d=9)]
    return "2026-11-23",rows,len(rows)+2


class Cache:
    def get(self):
        return ([{"source":"Test RSS","published_at":NOW,
                  "title":"A <test> & high-level title",
                  "url":"https://vnexpress.net/test-123.html"}],[])


class TelegramWebIntegrationTests(TestCase):
    def test_public_bot_username_is_verified_and_private_metadata_excluded(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"public.json"
            name=write_public_identity({
                "is_bot":True,"username":"VN_Breadth_ChatBot",
                "token":"NEVER_SAVE_SECRET","id":1234567,
                "chat_id":987654321
            },path=path)
            self.assertEqual(name,"VN_Breadth_ChatBot")
            text=path.read_text(encoding="utf-8")
            self.assertNotIn("NEVER_SAVE_SECRET",text)
            self.assertNotIn("987654321",text)
            self.assertNotIn('"id"',text)
            self.assertEqual(read_public_identity(path=path)[0],
                             "VN_Breadth_ChatBot")
            self.assertEqual(json.loads(text)["username"],name)
            self.assertIn("verified_at",json.loads(text))
            self.assertEqual(oct(path.stat().st_mode & 0o777),"0o644")

    def test_username_allowlist_and_deep_link_security(self):
        for bad in ("",None,"t.me/Badbot","https://t.me/Testbot",
                    "not_a_bot.evil.com","@bad%0aBot","foo",
                    "../../stealBot","my token"):
            self.assertIsNone(clean_bot_username(bad))
        self.assertEqual(clean_bot_username("@Example_chat_bot"),"Example_chat_bot")
        for name in ("https://fake.com/Xbot","ab/../../XYZbot","bad%0abot",""):
            self.assertIsNone(bot_deep_link(name,"market"))
        for target in LINK_TARGETS:
            self.assertEqual(bot_deep_link("Example_chat_bot",target),
                             f"https://t.me/Example_chat_bot?start={target}")
        self.assertIsNone(bot_deep_link("Example_chat_bot","https://evil.com"))
        self.assertIsNone(bot_deep_link("Example_chat_bot","market&admin=1"))

    def test_no_metadata_graceful_manual_public_username_fallback(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"none.json"
            self.assertEqual(read_public_identity(path=path),(None,None))
            self.assertEqual(read_public_identity(
                path=path,env={"VNBREADTH_TELEGRAM_BOT_USERNAME":"@Bridge_chat_bot"}
            )[0],"Bridge_chat_bot")
            path.write_text('{"username":"INVALID/evilbot"}',encoding="utf-8")
            self.assertEqual(read_public_identity(path=path),(None,None))
            path.write_text("x"*1200,encoding="utf-8")
            self.assertEqual(read_public_identity(path=path),(None,None))
            with self.assertRaises(ValueError):
                write_public_identity({"is_bot":False,"username":"Safe_test_bot"},
                                      path=path)

    def test_telegram_start_deep_links_return_welcome_plus_real_context(self):
        for target in LINK_TARGETS:
            response=command_response(f"/start {target}",reader,Cache(),NOW)
            self.assertIn(WELCOME,response)
            self.assertLess(len(response),3900)
        response=command_response("/start market",reader,Cache(),NOW)
        self.assertIn("THÔNG TIN BẠN ĐÃ CHỌN: TÓM TẮT THỊ TRƯỜNG",response)
        self.assertIn("VNINDEX",response)
        self.assertIn("VN30",response)
        self.assertEqual(command_response("/start invalid",reader,Cache(),NOW),
                         WELCOME)
        # An RSS headline containing HTML must be escaped in rich welcome.
        news=command_response("/start news",reader,Cache(),NOW)
        self.assertIn("&lt;test&gt; &amp;",news)
        self.assertNotIn("A <test> & high-level",news)
        self.assertEqual(command_response("/start",reader,Cache(),NOW),WELCOME)

    def test_rich_deep_link_attaches_keyboard_but_plain_messages_do_not(self):
        sent=[]
        def fake_api(token,method,payload,*,timeout):
            sent.append((method,payload))
            return {"message_id":1}
        welcome=command_response("/start compare",reader,Cache(),NOW)
        self.assertTrue(send_assistant_message(TOKEN,"7890123456",welcome,
                                               api=fake_api))
        self.assertEqual(sent[0][0],"sendMessage")
        self.assertEqual(sent[0][1]["parse_mode"],"HTML")
        self.assertIn("reply_markup",sent[0][1])
        plain=command_response("/compare",reader,Cache(),NOW)
        self.assertTrue(send_assistant_message(TOKEN,"7890123456",plain,
                                               api=fake_api))
        self.assertNotIn("parse_mode",sent[1][1])
        self.assertNotIn("reply_markup",sent[1][1])

    def test_compare_only_shared_source_minute_and_explicit_timestamps(self):
        answer=compare_message(reader,NOW)
        self.assertIn("23/11/2026 13:01",answer)
        self.assertIn("3 ",answer)   # 09:00, 13:00, 13:01 paired
        self.assertIn("VN30",answer)
        self.assertIn("VNINDEX",answer)
        self.assertNotIn("09:10",answer)
        def no_pair(code,now):
            return ("2026-11-23",[
                minute("09:00" if code=="VNINDEX" else "09:01",code)],1)
        self.assertIn("Không có phút nguồn trùng nhau",
                      compare_message(no_pair,NOW))
        def different_dates(code,now):
            date="2026-11-20" if code=="VN30" else "2026-11-23"
            return (date,[minute("09:00",code,date=date)],1)
        self.assertIn("không so sánh lệch ngày",
                      compare_message(different_dates,NOW))

    def test_quality_and_status_are_descriptive_not_realtime(self):
        quality=quality_message(reader,NOW)
        self.assertIn("Khoảng cách giữa 2 mốc cùng buổi >5 phút: 1",quality)
        self.assertIn("Ngoài khung hoặc lặp phút: 2",quality)
        self.assertIn("không phải kiểm định",quality)
        status=status_message(reader,NOW)
        self.assertIn("VNINDEX",status)
        self.assertIn("VN30",status)
        self.assertIn("không phải server uptime",status.lower())
        self.assertIn("13:01",status)

    def test_keyboard_and_registered_commands_cover_all_supported_routes(self):
        buttons={b for row in welcome_keyboard()["keyboard"] for b in row}
        commands={c for c,_ in COMMANDS}
        for route in ("/watch VNINDEX","/watch VN30",
                      "/why VNINDEX","/why VN30","/brief VNINDEX",
                      "/brief VN30","/chart VNINDEX","/chart VN30",
                      "/alerts VNINDEX","/alerts VN30",
                      "/watchlist","/mute ALL","/help","/start"):
            self.assertIn(route,buttons)
            self.assertIn(route.split()[0].lstrip("/"),commands)
            self.assertIsInstance(command_response(route,reader,Cache(),NOW),str)
        self.assertEqual(welcome_keyboard()["keyboard"][0],
                         ["/watch VNINDEX","/watch VN30"])
        self.assertEqual(welcome_keyboard()["keyboard"][1],
                         ["/why VNINDEX","/why VN30"])
        self.assertEqual(welcome_keyboard()["keyboard"][2],
                         ["/brief VNINDEX","/brief VN30"])
        # Advanced commands remain available without requiring a website.
        for hidden in ("market","breadth","compare","news",
                       "quality","status","stock"):
            self.assertIn(hidden,commands)
        self.assertIn("/compare",HELP)

    def test_public_website_link_requires_real_https_site(self):
        self.assertEqual(public_dashboard_link("https://vnbreadth.example.com/"),
                         "https://vnbreadth.example.com/?page=overview")
        self.assertEqual(public_dashboard_link(
            "https://site.example.com/app?theme=dark",page="market"
        ),"https://site.example.com/app?page=market&theme=dark")
        self.assertEqual(public_dashboard_link(
            "https://site.example.com/app?access_token=never-echo&theme=dark",
            page="quality"
        ),"https://site.example.com/app?page=quality&theme=dark")
        self.assertIsNone(public_dashboard_link("https://172.18.0.1"))
        self.assertIsNone(public_dashboard_link("https://[::1]"))
        for bad in ("",None,"http://localhost:8502","http://example.com",
                    "https://user:pass@evil.com",
                    "https://127.0.0.1:8502",
                    "https://192.168.1.1", "https://example.com:8080"):
            self.assertIsNone(public_dashboard_link(bad))
        self.assertIsNone(public_dashboard_link(
            "https://example.com",page="rmall"))

    def test_getme_api_method_is_allowlisted_without_real_network(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): return None
            def read(self,count):
                return b'{"ok":true,"result":{"is_bot":true,"username":"Example_chat_bot"}}'
        calls=[]
        def fake_open(req,timeout):
            calls.append((req.full_url,req.get_method()))
            return Response()
        profile=telegram_api(TOKEN,"getMe",{},opener=fake_open)
        self.assertTrue(profile["is_bot"])
        self.assertIn("/getMe",calls[0][0])
        self.assertEqual(calls[0][1],"POST")

    def test_ui_and_dashboard_static_wiring(self):
        # Cross-page smoke check without starting Streamlit or a live dashboard.
        root=Path(__file__).resolve().parents[1]
        app=(root/"src/app/ws_dashboard.py").read_text(encoding="utf-8")
        theme=(root/"src/app/purple_theme.py").read_text(encoding="utf-8")
        page=(root/"src/app/telegram_page.py").read_text(encoding="utf-8")
        self.assertIn('if page == "telegram":',app)
        self.assertIn("render_telegram_page()",app)
        self.assertIn("render_telegram_teaser(mode)",app)
        self.assertIn('("telegram", "Telegram")',theme)
        self.assertIn("VN-Breadth Market Companion",page)
        self.assertIn("Bật theo dõi VNINDEX",page)
        self.assertIn("bot_deep_link(username",page)
        # The website's Telegram guide must not revive legacy /open links
        # or claim that /stock FPT merely redirects to the website.
        self.assertNotIn("/open VNINDEX",page)
        self.assertIn("/chart VNINDEX",page)
        self.assertIn("/stock FPT",page)
        self.assertIn("bot phân tích ngay trong chat",page)
        self.assertIn("Bot không phát link dẫn về website",page)
        self.assertNotIn("VNBREADTH_TELEGRAM_TOKEN",page)
        self.assertNotIn("VNBREADTH_TELEGRAM_CHAT_ID",page)
