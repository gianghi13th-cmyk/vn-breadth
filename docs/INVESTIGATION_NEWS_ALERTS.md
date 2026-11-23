# VN-Breadth — Evidence-first extensions

## 1. Shared filtering and chart evidence
Website and premium PDF use unique real source minutes within 08:55–11:30 and
13:00–15:10 Asia/Ho_Chi_Minh. They exclude lunch/out-of-window observations and
duplicate minute records. Figures use actual source-time x values, with breaks
across gaps longer than five minutes and across lunch.
These are collector observation windows, NOT a certification of exchange hours.

## 2. Investigation & Market Health
On page=investigation, select an observed divergence episode and see source
timestamp, A-D, Breadth, event span and conditional checks at +10/+15/+30
minutes. Follow-ups require actual source observations in the same session,
within +5 minutes tolerance. All findings are descriptive.
On page=overview, an evidence-backed health card reports actual counts, not
an unvalidated 0–100 financial risk score.

## 3. News Context
On page=news, the app reads public RSS metadata from:
- https://vnexpress.net/rss/kinh-doanh.rss
- https://vietstock.vn/830/chung-khoan/co-phieu.rss

Only title, original HTTPS URL, publisher and publication time are used.
RSS is cached for 900 seconds in Streamlit memory. No image, full article,
external AI processing or RSS SQLite tables. If RSS is down, core analytics
remain available. The Investigation page can request recent RSS published
within 120 minutes before / 60 minutes after an event, if the feed still
retains those entries. A matching timestamp NEVER establishes causality.

## 4. Optional Telegram notifier — OFF by default
Git pull does NOT enable notifications. Explicit operator actions on VPS:
1. Create /etc/vn-breadth/telegram.env with:
   VNBREADTH_TELEGRAM_TOKEN=TOKEN_FROM_BOTFATHER
   VNBREADTH_TELEGRAM_CHAT_ID=AUTHORIZED_CHAT_ID
2. Secure the file with chmod 600 /etc/vn-breadth/telegram.env.
3. Copy deploy/vn-breadth-telegram.service and .timer to /etc/systemd/system/.
4. Run sudo systemctl daemon-reload.
5. ONLY if desired: sudo systemctl enable --now vn-breadth-telegram.timer.
6. Inspect journalctl -u vn-breadth-telegram.service -n 50 --no-pager.
7. To disable: sudo systemctl disable --now vn-breadth-telegram.timer.

Every new divergence episode requires two actual adjacent source observations,
a current-day timestamp and a source observation no older than ten minutes.
Daily summaries occur at most once per index in the 15:15–16:00 window.
An isolated small SQLite ledger, data/telegram_alerts.db, stores dedup keys
and self-prunes delivery keys after 30 days. No buy/sell recommendations.

## 5. Real daily-price history for MA20/50/200 / sectors
On page=participation, use an authorized CSV with columns:
trading_date,symbol,close_price,sector
The sector column is optional. Default path is data/history_prices.csv,
overridden by VNBREADTH_HISTORY_CSV.
The repository ships NO fabricated daily prices. The analytics require
20, 50 or 200 distinct dates with valid, positive close prices per symbol
at/before the selected date. Missing data gives N/A. Sector groupings
depend on supplied classifications and are not automatically official.
Without time-specific index membership, never describe those results as
historical VNINDEX/VN30 membership.

## QA and deployment
From /root/neo-api-project after git pull:
  .venv/bin/python -m compileall -q src tests
  .venv/bin/python -m unittest discover -s tests -p "test_*.py" -q
Then restart Streamlit in the existing method (port 8502).
Test pages overview, market, investigation, news, participation and quality.
Compare eligible-minute and Breadth counts with the exported PDF.
Inspect plot breaks and PDF visually; check RSS network and timezone on VPS.
Telegram is inert unless credentials and timer are both configured.
