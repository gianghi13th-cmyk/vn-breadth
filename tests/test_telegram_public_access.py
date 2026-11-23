"""Offline regression tests for read-only public Telegram private chats.

No real Bot API, RSS, market connection or admin credentials are used.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from src.alerts.telegram_access import RequestLimiter, public_private_message
from src.alerts.telegram_assistant import (
    OffsetStore, WELCOME, command_response, handle_updates,
    send_assistant_message,
)

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 23, 20, 15, tzinfo=TZ)
ADMIN = "7890123456"
GUEST = "3456789012"
TOKEN = "123456:abcdefghijklmnopqrstuvwxyz"


def incoming(update_id, chat=GUEST, sender=None, content="/start", *, kind="private"):
    sender = chat if sender is None else sender
    return {
        "update_id": update_id,
        "message": {
            "date": 1795430000, "text": content,
            "chat": {"id": int(chat), "type": kind},
            "from": {"id": int(sender), "is_bot": False},
        },
    }


def no_market(code, at):
    return None, [], 0


class Cache:
    def get(self):
        return [], []


class PublicTelegramTests(TestCase):
    def test_public_route_requires_direct_private_user_chat_and_text(self):
        self.assertEqual(public_private_message(incoming(1)), (GUEST, "/start"))
        self.assertEqual(public_private_message(incoming(2, ADMIN)), (ADMIN, "/start"))
        self.assertIsNone(public_private_message(incoming(3, kind="group")))
        self.assertIsNone(public_private_message(incoming(4, sender=ADMIN)))
        self.assertIsNone(public_private_message({"message":{"chat":{"type":"private","id":42},"from":{"id":42}}}))
        self.assertIsNone(public_private_message({"message":{"chat":{"type":"private","id":True},"from":{"id":True},"text":"/start"}}))
        self.assertIsNone(public_private_message({"message":{"chat":{"type":"private","id":42},"from":{"id":42,"is_bot":True},"text":"/start"}}))
        self.assertIsNone(public_private_message({"message":{"chat":{"type":"private","id":-12},"from":{"id":-12},"text":"/start"}}))
        self.assertIsNone(public_private_message({"edited_message":{"text":"/start"}}))
        self.assertIsNone(public_private_message(None))
        self.assertIsNone(public_private_message({"message":"invalid"}))

    def test_public_users_get_only_own_responses(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            replies=[]
            def send(message, *, recipient):
                replies.append((recipient,message))
                return True
            updates=[
                incoming(11,ADMIN,content="/help"),
                incoming(12,GUEST,content="/start"),
                incoming(13,GUEST,content="/market"),
                incoming(14,GUEST,sender=ADMIN,content="/start"),
                incoming(15,GUEST,kind="group",content="/start"),
            ]
            count=handle_updates(
                updates,cursor=cursor,allowed_chat_id=ADMIN,
                send=send,reader=no_market,cache=Cache(),now=NOW,
                public_mode=True,limiter=RequestLimiter()
            )
            self.assertEqual(count,3)
            self.assertEqual([chat for chat,_ in replies],[ADMIN,GUEST,GUEST])
            self.assertEqual(replies[1][1],WELCOME)
            self.assertIn("Chưa có",replies[2][1])
            self.assertEqual(cursor.get(),15)
            self.assertEqual(handle_updates(
                updates,cursor=cursor,allowed_chat_id=ADMIN,
                send=send,reader=no_market,cache=Cache(),now=NOW,
                public_mode=True,limiter=RequestLimiter()
            ),0)
            self.assertEqual(len(replies),3)

    def test_new_user_never_receives_admin_message(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            seen=[]
            def send(text, *, recipient):
                self.assertEqual(recipient,GUEST)
                self.assertNotEqual(recipient,ADMIN)
                seen.append(text)
                return True
            self.assertEqual(handle_updates(
                [incoming(20,GUEST,content="/breadth VN30")],
                cursor=cursor,allowed_chat_id=ADMIN,send=send,reader=no_market,
                cache=Cache(),now=NOW,public_mode=True,limiter=RequestLimiter()
            ),1)
            self.assertIn("VN30",seen[0])

    def test_private_fallback_rejects_other_users(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            received=[]
            self.assertEqual(handle_updates(
                [incoming(31,GUEST,content="/start"),
                 incoming(32,ADMIN,content="/start")],
                cursor=cursor,allowed_chat_id=ADMIN,
                send=lambda text: received.append(text) or True,
                reader=no_market,cache=Cache(),now=NOW,
                public_mode=False,
            ),1)
            self.assertEqual(received,[WELCOME])

    def test_rate_limit_per_user_global_and_expiry(self):
        now=[1000.]
        limiter=RequestLimiter(clock=lambda:now[0],
                               per_user=2,global_limit=3,max_users=2)
        self.assertTrue(limiter.allow(ADMIN))
        self.assertTrue(limiter.allow(ADMIN))
        self.assertFalse(limiter.allow(ADMIN))
        self.assertTrue(limiter.allow(GUEST))
        self.assertFalse(limiter.allow("111222333"))
        self.assertFalse(limiter.allow(GUEST))
        now[0]+=61
        self.assertTrue(limiter.allow("111222333"))
        self.assertEqual(len(limiter.users),1)

    def test_rate_limited_requests_acknowledged_without_leaking(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            sent=[]
            limiter=RequestLimiter(per_user=1)
            count=handle_updates(
                [incoming(40,GUEST,content="/help"),
                 incoming(41,GUEST,content="/start")],
                cursor=cursor,allowed_chat_id=ADMIN,
                send=lambda text,*,recipient: sent.append((recipient,text)) or True,
                reader=no_market,cache=Cache(),now=NOW,
                public_mode=True,limiter=limiter
            )
            self.assertEqual(count,1)
            self.assertEqual(len(sent),1)
            self.assertEqual(sent[0][0],GUEST)
            self.assertEqual(cursor.get(),41)

    def test_temporary_send_failure_keeps_cursor_for_retry(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            calls=[]
            def send(text, *, recipient):
                calls.append(recipient)
                return len(calls)>1
            update=incoming(50,GUEST,content="/start")
            n=handle_updates(
                [update],cursor=cursor,allowed_chat_id=ADMIN,
                send=send,reader=no_market,cache=Cache(),now=NOW,
                public_mode=True,
            )
            self.assertEqual(n,0)
            self.assertEqual(cursor.get(),-1)
            n=handle_updates(
                [update],cursor=cursor,allowed_chat_id=ADMIN,
                send=send,reader=no_market,cache=Cache(),now=NOW,
                public_mode=True,
            )
            self.assertEqual(n,1)
            self.assertEqual(cursor.get(),50)
            self.assertEqual(calls,[GUEST,GUEST])

    def test_blocked_user_skipped_other_users_continue(self):
        with TemporaryDirectory() as tmp:
            cursor=OffsetStore(Path(tmp)/"cursor.db")
            self.addCleanup(cursor.close)
            seen=[]
            def send(text, *, recipient):
                seen.append(recipient)
                return None if recipient==GUEST else True
            n=handle_updates(
                [incoming(60,GUEST,content="/start"),
                 incoming(61,ADMIN,content="/start")],
                cursor=cursor,allowed_chat_id=ADMIN,
                send=send,reader=no_market,cache=Cache(),now=NOW,
                public_mode=True,
            )
            self.assertEqual(n,1)
            self.assertEqual(seen,[GUEST,ADMIN])
            self.assertEqual(cursor.get(),61)

    def test_http_403_and_400_are_permanent_but_429_retries(self):
        def error(code):
            def api(*args,**kwargs):
                raise HTTPError("https://api.telegram.org/redacted",code,
                                "failed",{},None)
            return api
        self.assertIsNone(send_assistant_message(TOKEN,GUEST,WELCOME,api=error(403)))
        self.assertIsNone(send_assistant_message(TOKEN,GUEST,WELCOME,api=error(400)))
        with self.assertRaises(HTTPError):
            send_assistant_message(TOKEN,GUEST,WELCOME,api=error(429))
