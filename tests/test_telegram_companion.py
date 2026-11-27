"""Market Companion tests: opted-in push only, isolation and clear explanations."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from src.alerts.telegram_assistant import (
    OffsetStore, command_response, handle_updates, welcome_keyboard,
)
from src.alerts.telegram_companion import (
    MAX_SUBSCRIBERS, SubscriptionStore, explain_last_signal,
    preference_reply, short_brief,
)
from src.alerts.telegram_notifier import (
    build_alert_message, run_once,
)
from src.alerts.telegram_web_bridge import public_dashboard_link
from src.data.ws_collector import init_db

TZ=ZoneInfo("Asia/Ho_Chi_Minh")
NOW=datetime(2026,11,23,9,3,tzinfo=TZ)
ADMIN="7890123456"
GUEST="3456789012"
STRANGER="4567890123"


def point(hhmm,code="VNINDEX",a=10,d=20,price=1234,change=.5):
    t=f"2026-11-23T{hhmm}+07:00"
    return {
        "trading_date":"2026-11-23","index_code":code,
        "minute_bucket":t,"source_ts":t,"received_at":t,
        "index_value":price,"index_percent_change":change,
        "advances":a,"declines":d,"no_change":5,
    }


def reader(code,now):
    points=[
        point("09:00",code),point("09:01",code),
        point("09:02",code),
    ]
    return "2026-11-23",points,len(points)


def incoming(update_id,chat=GUEST,text="/start",sender=None,kind="private"):
    return {
        "update_id":update_id,
        "message":{
            "date":1795430000,"text":text,
            "chat":{"id":int(chat),"type":kind},
            "from":{"id":int(sender or chat),"is_bot":False},
        },
    }


def fake_db(path):
    with sqlite3.connect(path) as con:
        init_db(con)
        for row in reader("VNINDEX",NOW)[1]:
            con.execute(
                """INSERT INTO ws_index_snapshots (
                    index_code,trading_date,minute_bucket,source_ts,received_at,
                    index_value,index_percent_change,advances,declines,no_change,raw_json
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (row["index_code"],row["trading_date"],row["minute_bucket"],
                 row["source_ts"],row["received_at"],row["index_value"],
                 row["index_percent_change"],row["advances"],
                 row["declines"],row["no_change"],"{}")
            )
        con.commit()


class CompanionTests(TestCase):
    def test_isolated_preferences_and_idempotency(self):
        with TemporaryDirectory() as tmp:
            store=SubscriptionStore(Path(tmp)/"subscriptions.db")
            self.assertEqual(store.enable(GUEST,"VNINDEX"),"added")
            self.assertEqual(store.enable(GUEST,"VNINDEX"),"already")
            self.assertEqual(store.enable(STRANGER,"VN30"),"added")
            self.assertEqual(store.list_user(GUEST),["VNINDEX"])
            self.assertEqual(store.list_user(STRANGER),["VN30"])
            self.assertEqual(store.list_watchers("VNINDEX"),[GUEST])
            self.assertEqual(store.disable(GUEST,"VNINDEX"),1)
            self.assertEqual(store.list_user(GUEST),[])
            self.assertEqual(store.list_watchers("VN30"),[STRANGER])
            self.assertEqual(oct(store.path.stat().st_mode&0o777),"0o600")

    def test_subscription_cap_is_bound_and_no_usernames_are_recorded(self):
        with TemporaryDirectory() as tmp:
            store=SubscriptionStore(Path(tmp)/"prefs.db")
            for i in range(MAX_SUBSCRIBERS):
                self.assertEqual(store.enable(str(1000000000+i),"VNINDEX"),"added")
            self.assertEqual(store.enable(GUEST,"VNINDEX"),"full")
            self.assertEqual(store.enable("1000000000","VN30"),"added")
            self.assertEqual(store.disable("1000000000"),2)
            self.assertEqual(store.enable(GUEST,"VNINDEX"),"added")
            self.assertNotIn("telegram_token",store.path.read_bytes().decode(
                "latin1",errors="ignore"
            ))
            with self.assertRaises(ValueError):
                store.enable("-100","VNINDEX")

    def test_why_and_brief_explain_real_observation_not_future_price(self):
        why=command_response("/why VNINDEX",reader,None,NOW)
        self.assertIn("TẠI SAO BOT",why)
        self.assertIn("nhiều hơn",why.lower())
        self.assertIn("33,3%.",why)
        self.assertIn("09:00",why)
        self.assertIn("33,3%",why)
        self.assertIn("mốc nguồn cuối",why)
        self.assertIn("A−D",why)
        self.assertIn("không",why.lower())
        brief=short_brief(reader,NOW,"VNINDEX")
        self.assertIn("ĐỌC NHANH",brief)
        self.assertIn("ĐIỂM ĐÁNG CHÚ Ý",brief)
        self.assertIn("khuyến nghị",brief)
        self.assertIn("Cách dùng",command_response("/why INVALID",reader,None,NOW))

    def test_untrusted_sender_cannot_subscribe_another_private_chat(self):
        with TemporaryDirectory() as tmp:
            subs=SubscriptionStore(Path(tmp)/"prefs.db")
            offset=OffsetStore(Path(tmp)/"offset.db")
            self.addCleanup(offset.close)
            responses=[]
            n=handle_updates(
                [incoming(1,GUEST,"/watch VNINDEX",sender=ADMIN),
                 incoming(2,GUEST,"/watch VNINDEX",kind="group"),
                 incoming(3,GUEST,"/watch VNINDEX"),
                 incoming(4,ADMIN,"/watch VN30"),
                 incoming(5,GUEST,"/watchlist"),
                 incoming(6,GUEST,"/mute VNINDEX"),
                 incoming(7,GUEST,"/watchlist")],
                cursor=offset,allowed_chat_id=ADMIN,
                send=lambda msg,*,recipient:responses.append((recipient,msg)) or True,
                reader=reader,cache=None,now=NOW,public_mode=True,
                subscriptions=subs,
            )
            self.assertEqual(n,5)
            self.assertEqual(subs.list_user(ADMIN),["VN30"])
            self.assertEqual(subs.list_user(GUEST),[])
            self.assertEqual(offset.get(),7)
            self.assertEqual([chat for chat,_ in responses],
                             [GUEST,ADMIN,GUEST,GUEST,GUEST])
            self.assertIn("Đã đăng ký",responses[0][1])
            self.assertIn("chưa đăng ký",responses[-1][1])

    def test_deep_link_opt_in_requires_private_same_sender(self):
        with TemporaryDirectory() as tmp:
            subs=SubscriptionStore(Path(tmp)/"prefs.db")
            offset=OffsetStore(Path(tmp)/"offset.db")
            self.addCleanup(offset.close)
            sent=[]
            n=handle_updates(
                [incoming(1,GUEST,"/start watch_vn30"),
                 incoming(2,ADMIN,"/start watch_vnindex",sender=GUEST)],
                cursor=offset,allowed_chat_id=ADMIN,
                send=lambda msg,*,recipient:sent.append((recipient,msg)) or True,
                reader=reader,cache=None,now=NOW,public_mode=True,
                subscriptions=subs,
            )
            self.assertEqual(n,1)
            self.assertEqual(subs.list_user(GUEST),["VN30"])
            self.assertEqual(subs.list_user(ADMIN),[])
            self.assertIn("ĐĂNG KÝ TỪ WEBSITE",sent[0][1])
            self.assertIn("/watch VNINDEX",sent[0][1])
            self.assertLess(len(sent[0][1]),3900)

    def test_subscriber_gets_push_only_after_opt_in_and_never_duplicates(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            source=p/"index.db"; ledger=p/"ledger.db"; prefs=p/"subs.db"
            fake_db(source)
            subscriptions=SubscriptionStore(prefs)
            subscriptions.enable(GUEST,"VNINDEX")
            subscriptions.enable(STRANGER,"VN30")
            deliveries=[]
            def send(token,recipient,message):
                deliveries.append((recipient,message))
                return True
            with patch.dict(os.environ,{
                "VNBREADTH_TELEGRAM_TOKEN":"FAKE_TOKEN_NOT_REAL",
                "VNBREADTH_TELEGRAM_CHAT_ID":ADMIN
            }),patch("src.alerts.telegram_notifier.send_telegram",side_effect=send):
                first=run_once(now=NOW,source_db=source,ledger_db=ledger,
                               subscriber_db=prefs)
                self.assertIn("Đã gửi 2",first)
                self.assertEqual([i for i,_ in deliveries],[ADMIN,GUEST])
                self.assertTrue(all("lệch pha" in msg.lower() for _,msg in deliveries))
                again=run_once(now=NOW,source_db=source,ledger_db=ledger,
                               subscriber_db=prefs)
                self.assertIn("Đã gửi 0",again)
                self.assertEqual(len(deliveries),2)

    def test_user_who_blocks_bot_is_removed_and_other_people_continue(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/"index.db";ledger=p/"ledger.db";prefs=p/"subs.db"
            fake_db(source)
            subscriptions=SubscriptionStore(prefs)
            subscriptions.enable(GUEST,"VNINDEX")
            subscriptions.enable(STRANGER,"VNINDEX")
            successful=[]
            def send(token,recipient,message):
                if recipient==GUEST:
                    raise HTTPError("https://api.telegram.org/redacted",403,
                                    "blocked",{},None)
                successful.append(recipient)
                return True
            with patch.dict(os.environ,{
                "VNBREADTH_TELEGRAM_TOKEN":"FAKE_TOKEN_NOT_REAL",
                "VNBREADTH_TELEGRAM_CHAT_ID":ADMIN,
            }),patch("src.alerts.telegram_notifier.send_telegram",side_effect=send):
                result=run_once(now=NOW,source_db=source,ledger_db=ledger,
                                subscriber_db=prefs)
            self.assertIn("Đã gửi 2",result)
            self.assertEqual(successful,[ADMIN,STRANGER])
            self.assertEqual(subscriptions.list_user(GUEST),[])
            self.assertEqual(subscriptions.list_user(STRANGER),["VNINDEX"])

    def test_safe_deep_links_preserve_date_index_and_never_echo_secrets(self):
        url=public_dashboard_link(
            "https://vnbreadth.example.com/app?theme=dark&token=SECRET",
            "stocks",trading_date="2026-11-23",
            index_code="VNINDEX",symbol="FPT",
        )
        self.assertEqual(url,(
            "https://vnbreadth.example.com/app?page=stocks&theme=dark"
            "&date=2026-11-23&index=VNINDEX&symbol=FPT"
        ))
        self.assertNotIn("SECRET",url)
        self.assertIsNone(public_dashboard_link(
            "https://vnbreadth.example.com","stocks",symbol="../FPT",
        ))
        self.assertIsNone(public_dashboard_link(
            "https://vnbreadth.example.com","events",
            trading_date="2026-02-30",index_code="VNINDEX",
        ))
        self.assertIsNone(public_dashboard_link(
            "http://localhost:8502","stocks",symbol="FPT"
        ))

    def test_chat_stock_command_does_not_invent_price_or_depend_on_site(self):
        with patch.dict(os.environ,{
            "VNBREADTH_PUBLIC_WEB_URL":"https://vnbreadth.example.com/"
        }):
            response=command_response("/stock FPT",reader,None,NOW)
            self.assertIn("FPT",response)
            self.assertNotIn("vnbreadth.example.com",response)
            self.assertNotIn("page=stocks",response)
            self.assertNotIn("105000",response)
        self.assertIn("Cách dùng",command_response("/stock /etc/passwd",
                                                   reader,None,NOW))
