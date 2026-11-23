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

## 6. Telegram interactive assistant (new, explicitly enabled)

An additional **independent systemd service** supports user-initiated commands
with outbound Telegram Bot API long polling. It does **not** replace or disable
the original scheduled alert timer. Both services may use the same token:
the old timer only calls sendMessage; the assistant alone calls getUpdates.

### First-run Telegram /start UX

When the authorized private chat presses Start (or sends /start again),
the bot now sends a detailed, formatted Vietnamese welcome message:
project's academic motivation, VPBankS NEO WebSocket and stored SQLite
source, breadth/A-D semantics, all supported commands with examples,
auto-push notifications, caveats, and the first recommended action.
It attaches a Telegram-native **persistent reply keyboard** with:
- Row 1: /market | /breadth
- Row 2: /breadth VN30 | /alerts
- Row 3: /alerts VN30 | /news
- Row 4: /help | /start

These are functional slash-command buttons, not decorative text.
Other bot replies remain plain text so RSS headlines and market fields
are never interpreted as Telegram HTML. /help stays concise.
Telegram bot preview text (long and short descriptions) is also
registered if the upstream Bot API permits it, without blocking the
interactive service on profile configuration errors.

**To deploy this change on a VPS where the assistant already runs:**

    cd /root/neo-api-project
    GIT_SSH_COMMAND="ssh -i /root/.ssh/id_ed25519_vn_breadth -o IdentitiesOnly=yes -o ConnectTimeout=10" git pull --ff-only origin main
    .venv/bin/python -m unittest discover -s tests -p "test_*.py" -q
    sudo systemctl restart vn-breadth-telegram-assistant.service
    sudo systemctl status vn-breadth-telegram-assistant.service --no-pager

No recopy of the unit file is necessary if the service is already installed
and its ExecStart still points to src.alerts.telegram_assistant.
After restart **send /start anew** in the authorized private Telegram chat.
If the bot doesn't respond, inspect:
    sudo journalctl -u vn-breadth-telegram-assistant.service -n 40 --no-pager
The systemd active (running) status alone does not guarantee Telegram
getUpdates connectivity or successful sendMessage.

Commands:
- /start and /help: instructions.
- /market: newest actual, persisted market minute from VNINDEX AND VN30,
  with value, reference percent change, advances/declines/unchanged, A-D,
  last-source timestamp and in-session eligible-minute count.
- /breadth [VNINDEX|VN30]: last Breadth Ratio, status, mean Breadth, and
  observed counts (default VNINDEX).
- /alerts [VNINDEX|VN30]: up to five newest episodes with >=2 source points
  from the most recent saved session. This is a retrospective **event log**,
  not a log of delivered Telegram pushes.
- /news [optional keyword]: at most five recent RSS headlines with publication
  timestamp, source and original link. Reuses src.news.rss_context; caches
  15 minutes in the assistant process; not an AI forecast.

All source minute calculations match the website/PDF; no lunch filling,
and no inferred last official closing price. If the last session is from
a prior date, the bot marks it as such. Headlines are unverified RSS
metadata and do not establish that news caused price changes.

**Security:** only the private chat whose chat.id **and from.id** both match
VNBREADTH_TELEGRAM_CHAT_ID is answered; all other/group chats are silently
ignored. No inbound web server, no new firewall port, no NEO write operations,
no secrets or message text in service logs. Telegram offset is recorded
in data/telegram_assistant_state.db, separate from the market database.
The first launch skips very old backlogged requests to avoid replaying /start.
The existing chat ID and token in /etc/vn-breadth/telegram.env are reused
automatically via systemd EnvironmentFile. Never paste a real bot token
or chat ID into GitHub.

**Deployment from VS Code SSH Terminal (after git pull and tests):**

    cd /root/neo-api-project
    sudo cp deploy/vn-breadth-telegram-assistant.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now vn-breadth-telegram-assistant.service
    sudo systemctl status vn-breadth-telegram-assistant.service --no-pager
    sudo journalctl -u vn-breadth-telegram-assistant.service -n 30 --no-pager

Expected status for this **long-running** process: active (running).
The old notification timer continues with status active (waiting):
    sudo systemctl status vn-breadth-telegram.timer --no-pager

Inside the bot's **private** Telegram chat, send /start then /market,
/breadth VN30, /alerts and /news. When the market is closed, /market
reports the last saved observations and DOES NOT claim a current quote.
No data produces an explicit "not available" message rather than fictitious
numbers.

To stop only interactive commands (not automatic pushes):
    sudo systemctl disable --now vn-breadth-telegram-assistant.service

**Troubleshooting:** A Telegram webhook and getUpdates long polling cannot
operate simultaneously; check any existing webhook/integration before
enabling this service. Never run a second getUpdates consumer for the same bot.
If you have a webhook, coordinate removing it through your own authorized
Bot API management process; the service intentionally does not delete it.
If the service reports network errors, inspect outbound HTTPS access and
Telegram reachability. If the app says no data, check persisted NEO collector
and SQLite health separately: this assistant does not start the collector.

Optional local smoke and regression suite:
    .venv/bin/python -m unittest tests.test_telegram_assistant -v
    .venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q
