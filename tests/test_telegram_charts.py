"""Offline graph PNG and Telegram per-request photo delivery tests."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zoneinfo import ZoneInfo
from datetime import datetime
from urllib.error import HTTPError

from src.alerts.telegram_chart import render_market_png, send_market_photo
from src.alerts.telegram_assistant import (
    OffsetStore, command_response, handle_updates, WELCOME,
)

NOW=datetime(2026,11,23,20,0,tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
TOKEN="12345:abcdefghijklmnopqrstuvwxyz"
ADMIN="7890123456"
GUEST="3456789012"


def row(t, code="VNINDEX", a=164, d=136,change=.49):
    stamp=f"2026-11-23T{t}+07:00"
    return dict(index_code=code,trading_date="2026-11-23",minute_bucket=stamp,
                source_ts=stamp,received_at=stamp,index_value=1250,
                index_percent_change=change,advances=a,declines=d,no_change=20)


def reader(code,now):
    points=[row("09:00",code,a=10,d=20),
            row("09:01",code,a=10,d=20),
            row("13:00",code),
            row("13:06",code)]
    return "2026-11-23",points,len(points)


def incoming(update_id,chat=GUEST,command="/breadth VN30",kind="private"):
    return {"update_id":update_id,
            "message":{"date":1795430000,"text":command,
                       "chat":{"id":int(chat),"type":kind},
                       "from":{"id":int(chat),"is_bot":False}}}


class TelegramChartTests(TestCase):
    @skipUnless(importlib.util.find_spec("PIL"),"Pillow not installed in CI")
    def test_png_from_real_source_observations_and_no_data(self):
        points=reader("VNINDEX",NOW)[1]
        png=render_market_png(points,"VNINDEX")
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertLess(len(png),3_000_000)
        self.assertGreater(len(png),2500)
        self.assertIsNone(render_market_png([],"VNINDEX"))
        with self.assertRaises(ValueError):
            render_market_png(points,"HACK")

    def test_photo_upload_is_multipart_safe_and_chat_specific(self):
        calls=[]
        class Reply:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,n): return b'{"ok":true,"result":{"message_id":1}}'
        def fake_opener(req,timeout):
            calls.append(req)
            self.assertEqual(timeout,20)
            return Reply()
        # Function validates a PNG signature but deliberately does not decode it.
        png=b"\x89PNG\r\n\x1a\n"+b"stub-image"
        self.assertTrue(send_market_photo(TOKEN,GUEST,"VN30",png,opener=fake_opener))
        request=calls[0]
        self.assertIn("/sendPhoto",request.full_url)
        self.assertIn(b'3456789012',request.data)
        self.assertNotIn(b'7890123456',request.data)
        self.assertIn(b'filename="vnbreadth_VN30.png"',request.data)
        self.assertIn(png,request.data)
        self.assertIn("multipart/form-data",request.get_header("Content-type"))
        with self.assertRaises(ValueError):
            send_market_photo(TOKEN,GUEST,"BAD",png,opener=fake_opener)

    def test_public_breadth_alerts_chart_commands_and_deep_link_send_correct_photo(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            sent=[]
            photos=[]
            updates=[
                incoming(1,GUEST,"/breadth VN30"),
                incoming(2,ADMIN,"/alerts VNINDEX"),
                incoming(3,GUEST,"/chart VNINDEX"),
                incoming(4,GUEST,"/start chart_vn30"),
                incoming(5,GUEST,"/start help"),
                incoming(6,GUEST,"/chart WRONG"),
                incoming(7,GUEST,"/breadth VN30",kind="group"),
                incoming(8,ADMIN,"/market"),
            ]
            result=handle_updates(
                updates,cursor=cursor,allowed_chat_id=ADMIN,
                send=lambda m,*,recipient:sent.append((recipient,m)) or True,
                send_chart=lambda code,*,recipient:photos.append((recipient,code)) or True,
                reader=reader,cache=None,now=NOW,public_mode=True,
            )
            self.assertEqual(result,7)
            self.assertEqual(photos,[
                (GUEST,"VN30"),(ADMIN,"VNINDEX"),
                (GUEST,"VNINDEX"),(GUEST,"VN30"),
                (ADMIN,"VNINDEX"),(ADMIN,"VN30"),
            ])
            self.assertEqual(cursor.get(),8)
            self.assertTrue(all(recipient in (ADMIN,GUEST) for recipient,_ in sent))
            self.assertEqual(len(sent),7)
            self.assertTrue(any("ĐỌC NHANH BẢN TIN" in text for _,text in sent))
            self.assertTrue(any("NHẬN ĐỊNH THỊ TRƯỜNG" in text for _,text in sent))

    def test_chart_message_is_read_only_and_has_source_time(self):
        value=command_response("/chart VN30",reader,None,NOW)
        self.assertIn("VN30",value)
        self.assertIn("13:06",value)
        self.assertIn("Cú pháp",command_response("/chart VN100",reader,None,NOW))
        self.assertIn("/chart",command_response("/help",reader,None,NOW))
