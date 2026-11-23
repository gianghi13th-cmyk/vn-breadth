"""Public, read-only bridge from the private Telegram bot to Streamlit.

The private bot token / chat ID NEVER cross into this module or the web app.
At bot startup getMe exposes only the bot's public username in a local JSON
file ignored by Git. Website links use only an allowlisted t.me URL/parameter.
"""
from __future__ import annotations

import json
import os
import re
import ipaddress
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_METADATA = ROOT / "data" / "telegram_bot_public.json"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
USERNAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{4,31}\Z")
# These are public navigation actions only, never arbitrary Telegram commands.
LINK_TARGETS = {
    "start": "start",
    "market": "market",
    "breadth": "breadth",
    "breadth_vn30": "breadth_vn30",
    "alerts": "alerts",
    "alerts_vn30": "alerts_vn30",
    "chart": "chart",
    "chart_vn30": "chart_vn30",
    "news": "news",
    "compare": "compare",
    "quality": "quality",
    "status": "status",
    "help": "help",
    "watch_vnindex": "watch_vnindex",
    "watch_vn30": "watch_vn30",
    "why_vnindex": "why_vnindex",
    "why_vn30": "why_vn30",
    "brief_vnindex": "brief_vnindex",
    "brief_vn30": "brief_vn30",
    "watchlist": "watchlist",
    "open_vnindex": "open_vnindex",
    "open_vn30": "open_vn30",
}


def clean_bot_username(value):
    """Accept only a plausible public Telegram bot username, without @ or URLs."""
    if not isinstance(value, str):
        return None
    username = value.strip().removeprefix("@")
    if USERNAME_RE.fullmatch(username) and username.lower().endswith("bot"):
        return username
    return None


def write_public_identity(bot_profile, *, path=PUBLIC_METADATA):
    """Write ONLY the public username, atomically; exclude id/token/chat."""
    if not isinstance(bot_profile, dict) or bot_profile.get("is_bot") is not True:
        raise ValueError("getMe did not return an authenticated bot profile")
    username = clean_bot_username(bot_profile.get("username"))
    if not username:
        raise ValueError("getMe returned an invalid bot username")
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_name(file.name + ".tmp")
    payload = {"username": username, "verified_at": datetime.now(TZ).isoformat()}
    # Public-only metadata; no token or user/chat identifiers are ever persisted.
    with open(tmp, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, file)
    return username


def read_public_identity(*, path=PUBLIC_METADATA, env=None):
    """Return (username, verified_at) or (None, None); never read secret env."""
    configured = clean_bot_username((env or {}).get("VNBREADTH_TELEGRAM_BOT_USERNAME"))
    file = Path(path)
    try:
        if file.is_file() and file.stat().st_size <= 1000:
            profile = json.loads(file.read_text(encoding="utf-8"))
            candidate = clean_bot_username(profile.get("username"))
            if candidate:
                # The profile was obtained from Telegram getMe by the bot process.
                return candidate, str(profile.get("verified_at") or "")
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    if configured:
        return configured, "Cấu hình thủ công"
    return None, None


def bot_deep_link(username, target="start"):
    """Validated native Telegram bot deep link. No secrets or user identifiers."""
    clean = clean_bot_username(username)
    if not clean or target not in LINK_TARGETS:
        return None
    return f"https://t.me/{clean}?start={LINK_TARGETS[target]}"


def public_dashboard_link(raw_url, page="overview", *,
                          trading_date=None, index_code=None, symbol=None):
    """Verified public HTTPS URL, fixed page, validated optional market filters.

    Never expose a localhost/privileged address or user-supplied redirect.
    The Telegram bot uses this for a contextual link to the web analysis.
    """
    from datetime import date
    from urllib.parse import urlencode, urlunparse, parse_qsl
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None
    try:
        value = urlparse(raw_url.strip())
        hostname = (value.hostname or "").lower()
        if (value.scheme != "https" or not hostname or value.username or
                value.password or value.port not in (None, 443) or
                hostname == "localhost" or hostname.endswith((".local", ".internal"))):
            return None
        try:
            if not ipaddress.ip_address(hostname).is_global:
                return None
        except ValueError:
            pass
        if page not in ("overview","market","news","events","quality",
                        "stocks","investigation","comparison"):
            return None
        provided = dict(parse_qsl(value.query,keep_blank_values=False))
        query = {"page":page}
        if provided.get("theme") in ("light","dark"):
            query["theme"]=provided["theme"]
        if trading_date is not None:
            if not isinstance(trading_date,str):
                return None
            if not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}",trading_date):
                return None
            if date.fromisoformat(trading_date).isoformat()!=trading_date:
                return None
            query["date"]=trading_date
        if index_code is not None:
            if index_code not in ("VNINDEX","VN30"):
                return None
            query["index"]=index_code
        if symbol is not None:
            from src.analytics.ws_stock_insights import clean_stock_symbol
            if page!="stocks" or clean_stock_symbol(symbol)!=symbol:
                return None
            query["symbol"]=symbol
        return urlunparse((value.scheme,value.netloc,value.path,"",
                           urlencode(query),""))
    except (ValueError,OverflowError):
        return None
