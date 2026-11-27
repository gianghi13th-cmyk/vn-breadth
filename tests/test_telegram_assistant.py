"""Offline Telegram assistant tests. Never contact Telegram, RSS or real market API."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from src.alerts.telegram_assistant import (
    CHAT_RE, TOKEN_RE, OffsetStore, NewsCache, authorized_message,
    handle_updates, command_response, read_index_rows, telegram_api,
    HELP, WELCOME, BOT_DESCRIPTION, BOT_SHORT_DESCRIPTION, welcome_keyboard,
    send_assistant_message, market_message, breadth_message, alerts_message,
)

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 23, 18, 50, tzinfo=TZ)
CHAT = "7890123456"
FAKE_TOKEN = "123456:abcdefghijklmnopqrstuvwxyz"


def point(minute, *, code="VNINDEX", a=10, d=20, index=100,
          change=.5, date="2026-11-23"):
    stamp = f"{date}T{minute}+07:00"
    return {
        "trading_date": date, "index_code": code,
        "minute_bucket": stamp, "source_ts": stamp, "received_at": stamp,
        "index_value": index, "index_percent_change": change,
        "advances": a, "declines": d, "no_change": 5,
    }


def reader(code, now):
    base = 100 if code == "VNINDEX" else 50
    rows = [
        point("09:00", code=code, index=base),
        point("09:01", code=code, index=base+.5),
        point("13:00", code=code, index=base+1, a=30, d=15),
        point("13:01", code=code, index=base+1.5, a=30, d=15)
    ]
    return "2026-11-23", rows, len(rows)


def update(update_id, chat=CHAT, sender=CHAT, text="/market",
           kind="private", published=1795430000):
    return {"update_id":update_id,"message":{
        "date":published,"text":text,
        "chat":{"id":int(chat),"type":kind},
        "from":{"id":int(sender)}
    }}


class FakeCache:
    def __init__(self):
        self.calls=0
    def get(self):
        self.calls+=1
        return ([{
            "title":"Tin tức thị trường chứng khoán",
            "url":"https://vnexpress.net/tin-123.html",
            "source":"VnExpress Kinh doanh",
            "published_at":datetime(2026,11,23,9,5,tzinfo=TZ)
        }], [])


class TelegramAssistantTests(TestCase):
    def test_market_has_both_indices_real_numbers_and_source_times(self):
        answer=command_response("/market",reader,FakeCache(),NOW)
        self.assertIn("VNINDEX:",answer)
        self.assertIn("VN30:",answer)
        self.assertIn("101.50",answer)
        self.assertIn("51.50",answer)
        self.assertIn("13:01",answer)
        self.assertIn("không phải",answer.lower())
        self.assertIn("4 phút hợp lệ",answer)

    def test_breadth_explains_valid_denominators(self):
        msg=command_response("/breadth VN30",reader,FakeCache(),NOW)
        self.assertIn("VN30 · Độ rộng",msg)
        self.assertIn("2/4",msg)
        self.assertIn("4 phút hợp lệ",msg)
        self.assertIn("mốc",msg.lower())
        self.assertIn("không dự báo",msg)
        self.assertIn("66.7%",msg)
        self.assertNotIn("VNINDEX",msg)
        self.assertIn("Cú pháp",command_response("/breadth HACK",reader,FakeCache(),NOW))

    def test_alerts_only_real_divergent_episodes_and_not_push_history(self):
        msg=command_response("/alerts",reader,FakeCache(),NOW)
        self.assertIn("09:00–09:01",msg)
        self.assertIn("2 mốc",msg)
        self.assertIn("không phải lịch sử thông báo",msg.lower())
        self.assertNotIn("13:00–13:01:",msg)
        self.assertIn("Cú pháp",command_response("/alerts VN100",reader,FakeCache(),NOW))

    def test_news_real_links_and_optional_keyword(self):
        cache=FakeCache()
        msg=command_response("/news thị trường",reader,cache,NOW)
        self.assertIn("https://vnexpress.net/tin-123.html",msg)
        self.assertIn("23/11 09:05",msg)
        self.assertNotIn("nguyên nhân làm",msg)
        msg=command_response("/news dầu khí",reader,cache,NOW)
        self.assertIn("Chưa có tiêu đề khớp",msg)
        self.assertIn("Từ khóa quá dài",command_response(
            "/news " + "z"*50,reader,cache,NOW))

    def test_help_start_unknown_and_invalid_argument(self):
        cache=FakeCache()
        self.assertEqual(command_response("/help",reader,cache,NOW),HELP)
        welcome=command_response("/start",reader,cache,NOW)
        self.assertEqual(welcome,WELCOME)
        self.assertIn("CHÀO MỪNG ĐẾN VN-BREADTH",welcome)
        self.assertIn("VPBankS NEO Market Stream",welcome)
        self.assertIn("BẢNG LỆNH",welcome)
        self.assertIn("CẢNH BÁO TỰ ĐỘNG",welcome)
        self.assertIn("không phải khuyến nghị",welcome)
        self.assertLess(len(welcome),3900)
        self.assertLessEqual(len(BOT_DESCRIPTION),512)
        self.assertLessEqual(len(BOT_SHORT_DESCRIPTION),120)
        self.assertEqual(command_response("/market@vn_breadth_bot",reader,cache,NOW),
                         market_message(reader,NOW))
        self.assertIn("/help",command_response("hello",reader,cache,NOW))
        self.assertIn("/help",command_response("/unknown",reader,cache,NOW))
        self.assertIn("/help",command_response("/market ignore",reader,cache,NOW))

    def test_start_has_real_tappable_shortcuts_not_text_only(self):
        keyboard=welcome_keyboard()
        self.assertTrue(keyboard["resize_keyboard"])
        self.assertTrue(keyboard["is_persistent"])
        buttons=sum(keyboard["keyboard"],[])
        self.assertEqual(set(buttons),{
            "/watch VNINDEX","/watch VN30","/why VNINDEX","/why VN30",
            "/brief VNINDEX","/brief VN30",
            "/chart VNINDEX","/chart VN30",
            "/alerts VNINDEX","/alerts VN30",
            "/watchlist","/mute ALL","/help","/start"
        })
        self.assertEqual(keyboard["keyboard"][0],
                         ["/watch VNINDEX", "/watch VN30"])
        self.assertEqual(keyboard["keyboard"][1],
                         ["/why VNINDEX", "/why VN30"])
        self.assertEqual(keyboard["keyboard"][2],
                         ["/brief VNINDEX", "/brief VN30"])
        self.assertIn("VNINDEX", command_response("/breadth VNINDEX",reader,FakeCache(),NOW))
        self.assertIn("VN30", command_response("/alerts VN30",reader,FakeCache(),NOW))
        self.assertIn("BẢNG LỆNH", WELCOME)
        self.assertIn("/breadth VNINDEX",WELCOME)
        self.assertIn("/watch VNINDEX",WELCOME)
        self.assertIn("/why VNINDEX",WELCOME)
        self.assertIn("/brief VNINDEX",WELCOME)
        for button in buttons:
            self.assertIsInstance(
                command_response(button,reader,FakeCache(),NOW),str
            )

    def test_start_send_payload_has_html_and_persistent_keyboard(self):
        calls=[]
        def fake_api(token,method,payload,*,timeout):
            calls.append((token,method,payload,timeout))
            return {"message_id":1234}
        self.assertTrue(send_assistant_message(
            FAKE_TOKEN,CHAT,WELCOME,api=fake_api))
        token,method,payload,timeout=calls[-1]
        self.assertEqual((token,method),(FAKE_TOKEN,"sendMessage"))
        self.assertEqual(payload["chat_id"],CHAT)
        self.assertEqual(payload["text"],WELCOME)
        self.assertEqual(payload["parse_mode"],"HTML")
        self.assertEqual(payload["reply_markup"],welcome_keyboard())
        # Market data stays plain text; no external strings parsed as HTML.
        self.assertTrue(send_assistant_message(
            FAKE_TOKEN,CHAT,"Index <abc> & raw",api=fake_api))
        payload=calls[-1][2]
        self.assertEqual(payload["text"],"Index <abc> & raw")
        self.assertNotIn("parse_mode",payload)
        self.assertNotIn("reply_markup",payload)

    def test_actual_private_start_update_is_responded_to_and_acked(self):
        with TemporaryDirectory() as tmp:
            store=OffsetStore(Path(tmp)/"state.db")
            self.addCleanup(store.close)
            sent=[]
            count=handle_updates(
                [update(81,text="/start")], cursor=store, allowed_chat_id=CHAT,
                send=lambda msg: sent.append(msg) or True,
                reader=reader,cache=FakeCache(),now=NOW
            )
            self.assertEqual(count,1)
            self.assertEqual(sent,[WELCOME])
            self.assertEqual(store.get(),81)

    def test_denied_chat_must_not_receive_welcome_or_reply_keyboard(self):
        with TemporaryDirectory() as tmp:
            store=OffsetStore(Path(tmp)/"state.db")
            self.addCleanup(store.close)
            sent=[]
            count=handle_updates(
                [update(82,chat="1234567890",text="/start"),
                 update(83,sender="1234567890",text="/start")],
                cursor=store,allowed_chat_id=CHAT,
                send=lambda msg:sent.append(msg) or True,
                reader=reader,cache=FakeCache(),now=NOW
            )
            self.assertEqual(count,0)
            self.assertEqual(sent,[])
            self.assertEqual(store.get(),83)

    def test_no_data_and_stale_sessions(self):
        def no_data(code,now):
            return None,[],0
        self.assertIn("Chưa có",market_message(no_data,NOW))
        self.assertIn("Chưa có",breadth_message(no_data,NOW))
        self.assertIn("Chưa có",alerts_message(no_data,NOW))
        def old_reader(code,now):
            rows=[point("15:05",code=code,date="2026-11-20")]
            return "2026-11-20",rows,1
        self.assertIn("(phiên trước)", market_message(old_reader,NOW))

    def test_strict_private_chat_auth_for_all_commands(self):
        for candidate in (
            update(1,chat="1234567890"),
            update(2,sender="1234567890"),
            update(3,kind="group"),
            {"update_id":4,"edited_message":{"text":"/market"}},
        ):
            self.assertIsNone(authorized_message(candidate,CHAT))
        self.assertEqual(authorized_message(update(5,text="/breadth"),CHAT),
                         "/breadth")
        self.assertIsNone(authorized_message(
            {"message":{"chat":{"id":int(CHAT),"type":"private"},
                        "from":{"id":int(CHAT)},"photo":[{}]}},CHAT))

    def test_offset_store_survives_restart_and_prevents_duplicate_replies(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"state.db"
            cache=FakeCache()
            messages=[]
            def send(text):
                messages.append(text)
                return True
            store=OffsetStore(path)
            self.assertEqual(store.get(),-1)
            updates=[update(5,chat="1234567890"),update(6,text="/market"),
                     update(7,text="/help")]
            processed=handle_updates(updates,cursor=store,allowed_chat_id=CHAT,
                                     send=send,reader=reader,cache=cache,now=NOW)
            self.assertEqual(processed,2)
            self.assertEqual(store.get(),7)
            self.assertEqual(len(messages),2)
            store.close()
            second=OffsetStore(path)
            processed=handle_updates(updates,cursor=second,allowed_chat_id=CHAT,
                                     send=send,reader=reader,cache=cache,now=NOW)
            self.assertEqual(processed,0)
            self.assertEqual(len(messages),2)
            second.close()

    def test_failed_send_does_not_ack_update(self):
        with TemporaryDirectory() as tmp:
            store=OffsetStore(Path(tmp)/"state.db")
            self.addCleanup(store.close)
            self.assertEqual(handle_updates(
                [update(10,text="/help")],cursor=store,allowed_chat_id=CHAT,
                send=lambda *_:False,reader=reader,cache=FakeCache(),now=NOW
            ),0)
            self.assertEqual(store.get(),-1)

    def test_old_backlog_skipped_without_reply_on_first_start(self):
        with TemporaryDirectory() as tmp:
            store=OffsetStore(Path(tmp)/"state.db")
            self.addCleanup(store.close)
            fresh=1_795_430_000
            updates=[update(11,text="/help",published=fresh-1000),
                     update(12,text="/breadth",published=fresh)]
            sent=[]
            n=handle_updates(updates,cursor=store,allowed_chat_id=CHAT,
                             send=lambda txt:sent.append(txt) or True,
                             reader=reader,cache=FakeCache(),now=NOW,
                             first_started_at=fresh)
            self.assertEqual(n,1)
            self.assertEqual(store.get(),12)
            self.assertEqual(len(sent),1)

    def test_rss_caches_for_15_min_and_retries_when_due(self):
        ticks=[50.0]
        calls=[]
        def fetcher():
            calls.append(1)
            return [],["No connection"]
        cache=NewsCache(fetcher=fetcher,clock=lambda:ticks[0])
        cache.get();cache.get()
        self.assertEqual(len(calls),1)
        ticks[0]+=901
        cache.get()
        self.assertEqual(len(calls),2)

    def test_real_sqlite_read_only_latest_valid_source_minutes(self):
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/"breadth.db"
            with sqlite3.connect(file) as db:
                db.execute("""CREATE TABLE ws_index_snapshots(
                    trading_date TEXT,index_code TEXT,minute_bucket TEXT,
                    source_ts TEXT,received_at TEXT,index_value REAL,
                    index_percent_change REAL,advances INTEGER,
                    declines INTEGER,no_change INTEGER
                )""")
                for row in (point("09:00"),point("09:00",index=101),
                            point("12:00"),point("13:00"),
                            point("15:05",date="2026-11-20")):
                    db.execute("INSERT INTO ws_index_snapshots VALUES (?,?,?,?,?,?,?,?,?,?)",
                               tuple(row.values()))
                db.commit()
            date,rows,count=read_index_rows("VNINDEX",NOW,db_path=file)
            self.assertEqual(date,"2026-11-23")
            self.assertEqual(count,4)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]["index_value"],101)
            with self.assertRaises(ValueError):
                read_index_rows("VNINDEX'; DROP TABLE ws_index_snapshots",
                                NOW,db_path=file)
            with sqlite3.connect(file) as db:
                self.assertEqual(db.execute(
                    "SELECT COUNT(*) FROM ws_index_snapshots").fetchone()[0],5)
            self.assertEqual(read_index_rows("VNINDEX",NOW,db_path=Path(tmp)/"missing.db"),
                             (None,[],0))

    def test_api_post_and_menu_are_mocked_and_never_use_live_network(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self,*args):
                return None
            def read(self,count):
                return b'{"ok":true,"result":[]}'
        calls=[]
        def open_stub(request,timeout):
            calls.append((request.full_url,request.get_method(),
                          json.loads(request.data),timeout))
            return Response()
        data=telegram_api(FAKE_TOKEN,"getUpdates",{
            "offset":5,"timeout":25,"limit":20,"allowed_updates":["message"]
        },opener=open_stub)
        self.assertEqual(data,[])
        self.assertEqual(calls[0][1],"POST")
        self.assertEqual(calls[0][2]["offset"],5)
        with self.assertRaises(ValueError):
            telegram_api(FAKE_TOKEN,"deleteWebhook",{},opener=open_stub)
        with self.assertRaises(ValueError):
            telegram_api("bad token","getUpdates",{},opener=open_stub)
        self.assertTrue(TOKEN_RE.fullmatch(FAKE_TOKEN))
        self.assertTrue(CHAT_RE.fullmatch(CHAT))
