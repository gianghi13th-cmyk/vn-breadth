"""Refresh VNINDEX/VN30 member symbols from authenticated NEO REST (read-only).

This module does NOT place orders. It never logs JWT, username, password, or
Authorization headers. No API calls are made until refresh_memberships() runs.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import requests
from dotenv import dotenv_values
from zoneinfo import ZoneInfo

LOG = logging.getLogger('vn_breadth_universe')
TZ = ZoneInfo('Asia/Ho_Chi_Minh')
TOKEN_URL = 'https://external.vpbanks.com.vn/auth/token'
INDEX_URL = 'https://neoapi.vpbanks.com.vn/neo-api/stock/stockDetailByIndex'
VALID_SYMBOL = re.compile(r'[A-Z0-9]{2,8}\Z')


class UniverseError(RuntimeError):
    pass


def env_credentials(env_file: Path) -> tuple[str, str]:
    """Match the previously working get_token.py: python-dotenv + requests.

    dotenv_values handles quoted secrets, escapes, interpolation, and BOM.
    Never log or return credentials outside the in-memory login call.
    """
    try:
        values = dotenv_values(env_file, encoding='utf-8-sig') if env_file.is_file() else {}
    except (OSError, UnicodeError) as exc:
        raise UniverseError(f'Cannot read NEO credentials: {type(exc).__name__}') from None
    return (
        os.environ.get('VPBANKS_USERNAME') or values.get('VPBANKS_USERNAME') or '',
        os.environ.get('VPBANKS_PASSWORD') or values.get('VPBANKS_PASSWORD') or '',
    )


def request_json(url: str, *, method: str = 'GET', payload: dict | None = None,
                 token: str | None = None, opener=None) -> dict:
    """Same requests-based REST client as original successful authentication.

    No retry of HTTP 400/401/403 (avoids account locks); no leaking secrets.
    Injected opener, when provided, must behave like requests.request.
    """
    headers = {'x-device': 'neo-uel-project', 'x-devicetype': 'chrome',
               'Accept': 'application/json'}
    if payload is not None:
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    sender = opener if opener is not None else requests.request
    try:
        response = sender(method.upper(), url, json=payload, headers=headers, timeout=18)
    except requests.RequestException as exc:
        raise UniverseError(f'NEO connectivity error: {type(exc).__name__}') from None
    if response.status_code != 200:
        # Do not echo HTML response or user-specific server response content.
        code = ''
        try:
            body = response.json()
            if isinstance(body, dict):
                value = body.get('code')
                if isinstance(value, (str, int)) and re.fullmatch(r'[A-Za-z0-9_\-]{1,40}', str(value)):
                    code = f' / code {value}'
        except (ValueError, TypeError):
            pass
        raise UniverseError(f'NEO HTTP {response.status_code}{code}')
    try:
        doc = response.json()
    except (ValueError, TypeError):
        raise UniverseError('NEO response is not valid JSON') from None
    if not isinstance(doc, dict) or doc.get('status') != 1 or not isinstance(doc.get('data'), dict):
        # Some providers return HTTP 200 with an error body: retain only generic code.
        code = doc.get('code') if isinstance(doc, dict) else None
        suffix = (f' / code {code}' if isinstance(code, str)
                  and re.fullmatch(r'[A-Za-z0-9_\-]{1,40}', code) else '')
        raise UniverseError(f'NEO request unsuccessful or unexpected response{suffix}')
    return doc['data']


def get_token(env_file: Path, requester=request_json) -> str:
    username, password = env_credentials(env_file)
    if not username or not password:
        raise UniverseError('VPBANKS_USERNAME/VPBANKS_PASSWORD missing from .env')
    result = requester(TOKEN_URL, method='POST', payload={'username': username, 'password': password})
    token = result.get('access_token')
    if not isinstance(token, str) or not token:
        raise UniverseError('NEO authentication response missing access_token')
    return token


def parse_page(data: dict, index_code: str) -> tuple[set[str], int, int | None]:
    """Filter to ordinary HOSE stocks; returns (symbols, totalPages, totalElements)."""
    content = data.get('content')
    if not isinstance(content, list):
        raise UniverseError(f'{index_code}: missing content list')
    found = set()
    for item in content:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get('symbol') or '').strip().upper()
        if (VALID_SYMBOL.fullmatch(symbol) and item.get('stockType') == 'ST'
                and (item.get('marketCode') == 'HOSE' or item.get('exchangeCode') == 'HOSE')):
            found.add(symbol)
    try:
        pages = int(data.get('totalPages', 1))
        total = data.get('totalElements')
        total = int(total) if total is not None else None
    except (TypeError, ValueError):
        raise UniverseError(f'{index_code}: invalid pagination metadata') from None
    if pages < 1 or pages > 30 or (total is not None and total < 0):
        raise UniverseError(f'{index_code}: unreasonable page count')
    return found, pages, total


def fetch_index(index_code: str, token: str, requester=request_json, page_size: int = 250) -> set[str]:
    if index_code not in ('VNINDEX', 'VN30'):
        raise ValueError('Unsupported index code')
    symbols = set()
    expected_pages = None
    expected_total = None
    raw_rows_received = 0
    for page in range(1, 31):
        # Keep REST call frequency far below 5 RPS even when used with another client.
        if page > 1:
            time.sleep(0.4)
        url = INDEX_URL + '?' + urlencode({'indexCode': index_code, 'pageNo': page, 'pageSize': page_size})
        result = requester(url, token=token)
        members, pages, total = parse_page(result, index_code)
        # totalElements counts every REST result, including non-ST securities.
        # Count raw rows to detect incomplete pagination without falsely
        # rejecting valid ordinary stocks because 2 records are non-ST.
        raw_rows_received += len(result['content'])
        if expected_pages is None:
            expected_pages, expected_total = pages, total
        if pages != expected_pages or (expected_total is not None and total != expected_total):
            raise UniverseError(f'{index_code}: pagination changed during read')
        symbols.update(members)
        if page >= expected_pages:
            break
    else:
        raise UniverseError(f'{index_code}: pagination limit exceeded')
    # Do not treat a truncated / partial response as the whole universe.
    min_expected = 50 if index_code == 'VNINDEX' else 25
    if len(symbols) < min_expected or (index_code == 'VN30' and len(symbols) > 35):
        raise UniverseError(f'{index_code}: implausible member count {len(symbols)}')
    if expected_total is not None and raw_rows_received != expected_total:
        raise UniverseError(
            f'{index_code}: incomplete pagination ({raw_rows_received} received / {expected_total} reported records)'
        )
    if expected_total is not None and len(symbols) != expected_total:
        LOG.info(
            '%s: %d distinct ordinary HOSE stocks from %d REST records (other instruments filtered)',
            index_code, len(symbols), expected_total
        )
    return symbols


def validate_universe(vnindex: set[str], vn30: set[str]) -> None:
    if len(vnindex) < 50 or not 25 <= len(vn30) <= 35:
        raise UniverseError('Incomplete index universe')
    if not vn30.issubset(vnindex):
        raise UniverseError('VN30 members not contained in VNINDEX response; refusing partial update')


def write_cache(path: Path, vnindex: set[str], vn30: set[str], now: datetime) -> None:
    """Atomic update only after complete validated network response."""
    data = {'as_of': now.date().isoformat(), 'fetched_at': now.isoformat(timespec='seconds'),
            'source': 'VPBankS NEO /stock/stockDetailByIndex',
            'vnindex': sorted(vnindex), 'vn30': sorted(vn30)}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def read_cache(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        obj = json.loads(path.read_text(encoding='utf-8'))
        vi, v30 = set(obj['vnindex']), set(obj['vn30'])
        validate_universe(vi, v30)
        if not all(VALID_SYMBOL.fullmatch(s) for s in vi | v30):
            raise ValueError('Invalid cached symbols')
        return obj
    except (OSError, ValueError, KeyError, TypeError, UniverseError):
        return None


def ensure_membership_table(conn: sqlite3.Connection) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS ws_universe_membership (
        as_of_date TEXT NOT NULL, symbol TEXT NOT NULL,
        in_vnindex INTEGER NOT NULL, in_vn30 INTEGER NOT NULL,
        source TEXT NOT NULL, refreshed_at TEXT NOT NULL,
        PRIMARY KEY (as_of_date, symbol)
    )''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_universe_day ON ws_universe_membership(as_of_date, in_vn30)')
    conn.commit()


def save_membership(conn: sqlite3.Connection, obj: dict) -> None:
    validate_universe(set(obj['vnindex']), set(obj['vn30']))
    day = obj['as_of']
    now = obj['fetched_at']
    vi = set(obj['vnindex'])
    v30 = set(obj['vn30'])
    with conn:
        conn.executemany('''INSERT INTO ws_universe_membership
            (as_of_date, symbol, in_vnindex, in_vn30, source, refreshed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(as_of_date,symbol) DO UPDATE SET
              in_vnindex=excluded.in_vnindex, in_vn30=excluded.in_vn30,
              source=excluded.source, refreshed_at=excluded.refreshed_at''',
            ((day, s, 1, int(s in v30), obj['source'], now) for s in sorted(vi)))


def refresh_memberships(root: Path, conn: sqlite3.Connection, requester=request_json,
                        now: datetime | None = None) -> dict | None:
    """Try live NEO lists; fall back to previously validated cached list.

    Never overwrite good cache on partial REST/auth/network failures.
    """
    now = now or datetime.now(TZ)
    cache_path = root / 'data' / 'ws_universe_cache.json'
    cached = read_cache(cache_path)
    try:
        token = get_token(root / '.env', requester)
        vi = fetch_index('VNINDEX', token, requester)
        time.sleep(0.4)
        vn30 = fetch_index('VN30', token, requester)
        validate_universe(vi, vn30)
        write_cache(cache_path, vi, vn30, now)
        cached = read_cache(cache_path)
        LOG.info('NEO universe refreshed: VNINDEX=%d, VN30=%d, as_of=%s',
                 len(vi), len(vn30), now.date().isoformat())
    except (UniverseError, OSError, RuntimeError) as exc:
        LOG.warning('Universe refresh unavailable (%s); keeping last good list', str(exc)[:150])
    if cached:
        ensure_membership_table(conn)
        save_membership(conn, cached)
    return cached
