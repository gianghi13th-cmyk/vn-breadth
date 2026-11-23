"""Low-footprint RSS headlines and event-time context for VN-Breadth.

Only title, publication time, publisher and source link are used. No article
body, images, sentiment assertions or assumptions of market causality.
No SQLite writes: Streamlit caches the small feed payload for 15 minutes.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FEEDS = (
    ("VnExpress Kinh doanh", "https://vnexpress.net/rss/kinh-doanh.rss"),
    ("Vietstock Cổ phiếu", "https://vietstock.vn/830/chung-khoan/co-phieu.rss"),
    ("CafeF Chứng khoán", "https://cafef.vn/thi-truong-chung-khoan.rss"),
    ("VnEconomy Chứng khoán", "https://vneconomy.vn/chung-khoan.rss"),
    ("BNEWS Chứng khoán (TTXVN)", "https://bnews.vn/rss/chung-khoan-33.rss"),
)
ALLOWED_ARTICLE_HOSTS = (
    "vnexpress.net", "vietstock.vn", "cafef.vn", "vneconomy.vn", "bnews.vn",
)


def _safe_article_url(value):
    url = str(value or "").strip()
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not any(
        host == domain or host.endswith("." + domain)
        for domain in ALLOWED_ARTICLE_HOSTS
    ):
        return None
    try:
        invalid_port = parsed.port not in (None, 443)
    except ValueError:
        return None
    if parsed.username or parsed.password or invalid_port:
        return None
    return url


def parse_feed(xml_bytes, source, *, limit=40):
    """Parse RSS XML with strict limits and no unsafe external document fetch."""
    if len(xml_bytes) > 512_000:
        raise ValueError("RSS exceeds size limit")
    root = ET.fromstring(xml_bytes)
    articles = []
    for node in root.findall(".//item")[:limit]:
        link = _safe_article_url(node.findtext("link"))
        title = " ".join(unescape(node.findtext("title") or "").split())[:220]
        raw_date = node.findtext("pubDate")
        if not link or not title or not raw_date:
            continue
        try:
            pub = parsedate_to_datetime(raw_date)
            if pub.tzinfo is None:
                continue
            pub = pub.astimezone(TZ)
        except (TypeError, ValueError, OverflowError):
            continue
        articles.append({
            "source": source, "title": title, "url": link,
            "published_at": pub, "published_date": pub.date().isoformat(),
        })
    return articles


def fetch_headlines(timeout=7, max_items_per_feed=40):
    """Fetch only the configured approved HTTPS RSS URLs, independently.

    Network errors are surfaced as source notices without breaking the website.
    """
    items, errors = [], []
    for source, url in FEEDS:
        try:
            req = Request(url, headers={
                "User-Agent": "VN-Breadth-AcademicRSS/1.0",
                "Accept": "application/rss+xml, application/xml, text/xml, */*",
            })
            with urlopen(req, timeout=timeout) as response:
                payload = response.read(512_001)
            items.extend(parse_feed(payload, source, limit=max_items_per_feed))
        except Exception as exc:
            errors.append(f"{source}: {type(exc).__name__}")
    by_url = {item["url"]: item for item in items}
    return sorted(by_url.values(), key=lambda r: r["published_at"], reverse=True), errors


def contextual_headlines(items, event_time, *, before_minutes=120, after_minutes=60, limit=8):
    """Nearby published headlines: no claim of causal impact."""
    if not isinstance(event_time, datetime) or event_time.tzinfo is None:
        return []
    if min(before_minutes, after_minutes) < 0:
        raise ValueError("Context windows cannot be negative")
    start = event_time - timedelta(minutes=before_minutes)
    end = event_time + timedelta(minutes=after_minutes)
    return [
        dict(item, relative_time=(
            "Trước tín hiệu" if item["published_at"] <= event_time
            else "Sau tín hiệu"
        ))
        for item in items
        if start <= item["published_at"] <= end
    ][:limit]
