"""Public Telegram private-chat isolation and bounded in-memory request quotas.

No chat identifiers are persisted here. A single long-poll worker routes each
private message only back to its sender; groups/channels/forwards as unrelated
senders are not eligible. Unknown input never reaches the SQL/query layer.
"""
from __future__ import annotations

import time
from collections import deque


def public_private_message(update):
    """Return (chat_id, text) only for a direct, genuine private chat message."""
    if not isinstance(update, dict):
        return None
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    sender = message.get("from")
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return None
    chat_id, sender_id = chat.get("id"), sender.get("id")
    if (chat.get("type") != "private"
            or type(chat_id) is not int or type(sender_id) is not int
            or not (0 < chat_id < 2**63)
            or chat_id != sender_id
            or sender.get("is_bot") is True):
        return None
    content = message.get("text")
    if not isinstance(content, str):
        return None
    return str(chat_id), content


class RequestLimiter:
    """Max 10 commands/user/minute, 90 commands total/minute, 512 active users.

    Quotas are process-local and reset on restart. No chat IDs are written to
    disk or logs. Rejected requests are silently acknowledged to avoid turning
    throttling into a second Telegram spam channel.
    """

    def __init__(self, *, clock=time.monotonic, window=60.0,
                 per_user=10, global_limit=90, max_users=512):
        self.clock = clock
        self.window = window
        self.per_user = per_user
        self.global_limit = global_limit
        self.max_users = max_users
        self.users = {}
        self.global_hits = deque()

    def allow(self, chat_id):
        current = self.clock()
        cutoff = current - self.window
        while self.global_hits and self.global_hits[0] <= cutoff:
            self.global_hits.popleft()

        # Prune expired users before an active-user cap check. This cache only
        # holds numeric Telegram IDs in RAM; it has no unbounded growth.
        for key, history in list(self.users.items()):
            while history and history[0] <= cutoff:
                history.popleft()
            if not history:
                del self.users[key]

        if len(self.global_hits) >= self.global_limit:
            return False
        if chat_id not in self.users and len(self.users) >= self.max_users:
            return False
        history = self.users.setdefault(chat_id, deque())
        if len(history) >= self.per_user:
            return False
        history.append(current)
        self.global_hits.append(current)
        return True
