# VN-Breadth — Evidence-first extensions

> **Trạng thái triển khai hiện tại (29/11/2026):** File này giữ lại cả nhật ký
> các giai đoạn cũ bên dưới; những đoạn nói bot chỉ phục vụ admin,
> chỉ admin nhận thông báo, `/website` trả link web, hoặc `/market` tự gửi
> ảnh là **mô tả lịch sử, không còn đúng**. Hiện bot mặc định nhận lệnh
> từ các chat riêng hợp lệ (sender = chat), người dùng phải tự `/watch` để
> nhận thông báo (tối đa 20 người); timer gửi cho admin **và** người đã đăng ký.
> Chỉ `/chart VNINDEX` hoặc `/chart VN30` (kể cả deep link tương ứng)
> yêu cầu bot gửi ảnh; không có dữ liệu/Pillow/lỗi tải ảnh thì bot báo rõ.
> `/website` chỉ hướng dẫn lệnh Telegram, không phát link web.
> Website hiện có 8 mục chính và chỉ đọc dữ liệu NEO đã lưu.
> **Đối chiếu chức năng hiện hành ở README và code `src/`, không dùng các
> mục changelog bên dưới như hướng dẫn trạng thái mới nhất.**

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

## 5. MA Participation retired from the public website
The project currently lacks sufficient real daily closing prices spanning
20, 50 or 200 distinct sessions per stock. NEO stockInfo five-minute buckets
cannot be treated as true daily closing prices.

MA Participation was removed from the website's menu and route. The pure
analytics helper remains for backwards compatibility and offline tests,
not as a product feature. Old links with page=participation lead to the
existing historical index analysis and explain the deprecation.
VN-Breadth's active features use only observed NEO source records.

## QA and deployment
From /root/neo-api-project after git pull:
  .venv/bin/python -m compileall -q src tests
  .venv/bin/python -m unittest discover -s tests -p "test_*.py" -q
Then restart Streamlit in the existing method (port 8502).
Test pages home, overview, market, stocks, events, investigation, news and quality.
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

## 7. VN-Breadth ↔ Telegram website integration (2026-11-23)

### Website connection / browser experience
The top navigation now includes **Telegram** at /?page=telegram. Its dedicated
page is available even if market SQLite is missing. A small homepage panel
also points to the assistant, and buttons launch specific topics directly in
Telegram:
- market, breadth, breadth_vn30, compare, alerts, alerts_vn30, news,
  quality, status and help (all allowlisted start parameters).
- The user gets the **original full VN-Breadth welcome first**, followed
  within the same HTML message by an escaped, bounded, source-derived snippet
  for the selected topic. Persistent Telegram keyboard is included.
- The short, human-readable app page explains the difference between the
  website, one-way alerts and interactive queries, with clear privacy caveats.

### Automatic public username discovery, without ever serving a secret
Upon startup the Telegram Assistant fetches the public bot profile from the
official HTTPS Bot API **getMe** endpoint (outbound, same bot credentials as
before). It writes ONLY:
    data/telegram_bot_public.json
    {"username":"...", "verified_at":"..."}
This file is locally stored and ignored by Git via /data/, mode 0644, so the
dashboard can read the public username while neither Bot Token nor Chat ID
is loaded by the website. It is **not an uptime health-check**: a link may
continue to exist if polling or Telegram becomes unavailable.

If getMe fails at startup, the assistant still runs. Restart it later, or
optionally set **VNBREADTH_TELEGRAM_BOT_USERNAME=YourBotName** in the
**Streamlit process** environment (public username only). Do NOT configure
Bot Token or Chat ID in Streamlit.

Bot deep links follow Telegram's official start parameter convention,
https://t.me/<public_bot_username>?start=<allowlisted_topic>.
Usernames and topics are strictly validated; the browser cannot forge
a Telegram command, set a chat ID or send a private message by itself.

### Expanded bot commands
Original /market, /breadth, /alerts, /news, /help, /start remain working.
New read-only, user-initiated commands:
- /compare: VNINDEX vs VN30 at the **last common, same-session source
  minute**, also discloses paired sample size. Never compares different
  dates or interpolates unmatched minutes.
- /quality: valid source minutes, stored rows, excluded duplicate/out-of-
  session rows and >5-minute gaps within the same observation session.
- /status: actual last saved source timestamp per index. Not guaranteed
  live market feed, socket heartbeat, official closing value or service uptime.
- /website: links back to configured HTTPS site if
  VNBREADTH_PUBLIC_WEB_URL is defined in /etc/vn-breadth/telegram.env.
  On VPS localhost Port Forward 8502 with no public hostname, bot instead
  explains how to access http://localhost:8502 from the operator's computer.
  This deliberately does not invent a public site URL.

### Access and deployment
**Existing security policy stays in effect:** bot only responds in the
operator-authorized private Telegram chat (both chat.id and sender.id match);
this is not a multi-user/public bot. Website visitors can view the public
bot landing page, but cannot receive private replies just by clicking links.
Do not put Bot Token, Chat ID or secret state into web page, URL or GitHub.
The scheduled notifier timer continues unaffected.

On VPS with working personal GitHub SSH key:

    cd /root/neo-api-project
    GIT_SSH_COMMAND="ssh -i /root/.ssh/id_ed25519_vn_breadth -o IdentitiesOnly=yes -o ConnectTimeout=10" git pull --ff-only origin main
    .venv/bin/python -m compileall -q src tests
    .venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q
    sudo systemctl restart vn-breadth-telegram-assistant.service
    sudo systemctl status vn-breadth-telegram-assistant.service --no-pager

The assistant will publish data/telegram_bot_public.json after a successful
getMe and the new Telegram commands appear in Telegram's native menu.
To verify the **public-only** metadata safely:

    .venv/bin/python -c "from src.alerts.telegram_web_bridge import read_public_identity; print('Public bot username:', read_public_identity()[0] or 'not verified')"

Reload http://localhost:8502/?page=telegram (or the actual configured
website URL). If the web process does not auto reload modules, restart
that existing Streamlit process; do not start a competing second server on
the same port. Full public HTTPS hosting is NOT required to open the
Telegram bot from a locally forwarded website; only /website requires a
genuinely public HTTPS URL.

If the bot replies on Telegram but the website shows no link, check
getMe connectivity, access to data/telegram_bot_public.json for the web
service user, and Streamlit process reload. If the assistant itself is not
responding, check the **Telegram Assistant** journal (not just timer status):
    sudo journalctl -u vn-breadth-telegram-assistant.service -n 40 --no-pager

Never claim functionality is validated on the live VPS until these
operator-side checks have passed.

## 8. Telegram VNINDEX/VN30 paired menu and public rollout gate

The Telegram native ReplyKeyboardMarkup now places two equal columns of
explicit index commands in the first two rows:

    /breadth VNINDEX  |  /breadth VN30
    /alerts VNINDEX   |  /alerts VN30
    /market           |  /compare
    /news             |  /quality
    /status           |  /website
    /help             |  /start

These are real slash commands, with matching command parser routes.
Original /breadth and /alerts still default to VNINDEX for backwards
compatibility but are no longer ambiguous keyboard labels. The /start and
/help text shows both explicit index variants.

**Public launch readiness: not yet.** The bot's public username and website
t.me deep links allow others to locate it, but the interactive service's
authorized_message requires both a private chat ID and sender ID to
match VNBREADTH_TELEGRAM_CHAT_ID. The send handler always targets that
same configured private chat ID. Unknown users receive no replies, and the
existing push notifier targets only the operator account. Do not claim this
is a public multi-user market bot, even if the website has public links.

Before enabling responses to arbitrary visitors, a separate reviewed
implementation must include: per-user private-chat routing (without
exposing existing admin conversation), opt-in/opt-out notification
subscriptions, per-user rate limits and bounded resource consumption,
abuse controls and privacy/data retention; allowlist of commands;
telemetry without leaking tokens or personal chat IDs; error handling and
safe multi-user Telegram offset storage. Verify the VPBankS NEO data
redistribution/license terms before offering raw or derived observations
to the public. Test on VPS with multiple real Telegram accounts. Never
simply remove authorization protection or send a stranger's
message to the configured admin chat.

Deployment after merge: git pull, run all offline tests, restart
vn-breadth-telegram-assistant.service, then send /start anew to
replace/refresh the keyboard. No change to the original notifier timer.

## 9. Public Telegram bot read-only access (2026-11-23)

The user requested an anyone-can-Start bot for sharing with the lecturer.
Interactive command handling is now available in public mode by default
after deploying/restarting the new bot code. Only one-to-one private chats
are accepted: the incoming Telegram chat.id MUST exactly match from.id
and be a valid positive integer. Every response uses that individual
recipient. The bot never copies guest messages or results to the admin chat.
All existing VN-Breadth analytics still use the same read-only SQLite data.

**Resource / privacy protections:**
- Limit: 10 incoming commands/user per rolling 60 seconds, 90 total per
  rolling 60 seconds, and at most 512 active chat IDs in process memory.
- Rejections are quietly acknowledged, preventing notification floods.
- The in-memory quota history is bounded and expires automatically; no
  new chat/account database or durable user-registration table is added.
- Groups/channels, bot senders, mismatched from.id and edited messages
  receive no bot response. Unknown commands return only /help guidance.
- Telegram 400/403 send errors (blocked or unreachable users) cannot block
  further delivery for other users; transient failures keep the cursor for
  retry. No log includes user identifiers or tokens.
- Existing systemd notifier TIMER remains ADMIN-ONLY, still using
  VNBREADTH_TELEGRAM_CHAT_ID in /etc/vn-breadth/telegram.env.
- Public users do not subscribe to push; there is no broadcast or trading.

### Deployment and immediate rollback

Once changes are merged, on VPS use your configured GitHub SSH identity
(replace the example identity filename if your key is named differently):

    cd /root/neo-api-project
    GIT_SSH_COMMAND="ssh -i /root/.ssh/id_ed25519_vn_breadth -o IdentitiesOnly=yes" git pull --ff-only origin main
    .venv/bin/python -m unittest discover -s tests -p 'test_*.py' -q
    sudo systemctl restart vn-breadth-telegram-assistant.service
    sudo systemctl status vn-breadth-telegram-assistant.service --no-pager

PUBLIC is the default for the INTERACTIVE service in this revision.
To switch back to single-account private immediately, add:

    VNBREADTH_TELEGRAM_ACCESS_MODE=private

as a new line in /etc/vn-breadth/telegram.env (admin only; never paste
the file's token or chat ID into chat or GitHub) and restart the assistant.
Use VNBREADTH_TELEGRAM_ACCESS_MODE=public to explicitly opt back in.

After restart, every individual can open the bot's public t.me username,
press Start or send /start, and use the read-only commands. Test with a
SECOND Telegram account (not an admin session) to confirm guest routing.
Bot Start keyboard has explicit paired VNINDEX / VN30 commands.
Website /?page=telegram has public open-bot links via getMe username.

### External-market-data rights

NEO API's published pages confirm market streaming API capabilities and
access for eligible accounts. We did NOT find an explicit authorization
for redistribution of raw or derived NEO observations to the general
public in the retrieved official pages. Confirm applicable VPBankS
license/data redistribution terms before broad promotion or public
distribution of any NEO-dependent financial data. For private course
demonstrations, disclose source, as-of time, lag and academic purpose.
Bot availability, source accuracy and license compliance must be
validated on VPS; CI is only offline regression coverage.

## 10. Readable deep market commentary, RSS sources and Telegram charts

Updated shared pure analytics module: src/analytics/ws_editorial_insights.py.
Both Streamlit and Telegram explain the latest source observation, intraday
breadth participation, divergence episodes with count and observation span,
data gaps, what to check next and limitations. They never turn this into
an investment recommendation, forecast or artificial health score.

Key principles:
- A last observation labeled tang dong thuan DOES NOT erase earlier
  divergence events recorded during the same session.
- A−D is the count difference, NOT change in index points; Breadth Ratio
  excludes unchanged stocks; changes since the first stored point differ
  from % vs the exchange reference price.
- Event span across source observations is not guaranteed signal duration.
- Source data availability and missing intervals are shown visibly.

### Approved RSS (five publishers)

Existing: VnExpress Kinh doanh, Vietstock Co phieu.
New: CafeF Thi truong chung khoan
(https://cafef.vn/thi-truong-chung-khoan.rss);
VnEconomy Chung khoan (https://vneconomy.vn/chung-khoan.rss);
BNEWS / TTXVN Chung khoan (https://bnews.vn/rss/chung-khoan-33.rss).
Official RSS directories: https://cafef.vn/index.rss ;
https://vneconomy.vn/rss.html ; https://bnews.vn/rss.html .
Only publisher headlines, publication times, source names and approved
HTTPS original-article links are shown. RSS outages are independent,
TTL remains 15 minutes, titles are never used as proof of price causation.
Respect publisher attribution/reuse conditions. RSS does not substitute
for NEO streaming market data or the publisher's original article.

### Telegram chart UX

Reply keyboard includes /chart VNINDEX | /chart VN30. Bot sends a PNG
with two panels (% index vs reference, % stocks up), from the same
read-only SQLite source-minute records as the web. The line is explicitly
broken across gaps >5 minutes and across morning/afternoon sessions.
/market sends both index charts after its commentary. /breadth and
/alerts requests automatically receive their requested index chart after
their detailed explanatory text. Website's Telegram page has deep-linked
chart cards. Each photo is sent only to the requesting private chat.
PNG rendering uses Pillow, which must be available in the VPS venv.
A missing Pillow or unavailable RSS must not stop text analytics.
Manual fallback: .venv/bin/python -m pip install Pillow

Changes are deployment-independent until git pull and service restart.
After update: run full offline test suite, restart the Assistant service,
and send /breadth VNINDEX, /alerts VNINDEX, /chart VN30 on Telegram;
check the screenshot of both the long text and new PNG. Also reload
the Streamlit Overview page and the News page (cache refreshed after TTL).
Live financial source accuracy, RSS reachability and Telegram image delivery
must still be checked on the real VPS; tests are offline only.

## 11. Deep stock lookup + Telegram Companion, not duplicate dashboards

### Stock data facts and interpretation

- Stock lookup is a read-only, parameterized query against
  ws_stock_snapshots for the date selected on the Streamlit site.
- Each source record is a stockInfo latest-observed event stored into the
  collector's five-minute bucket. It is NOT a five-minute OHLC candlestick;
  received_at is collector receipt time, not an exchange trade timestamp.
- NEO market-stream documentation names closePrice 'gia dong cua /
  khop gan nhat' and supports percentPriceChange, totalTradingVolume,
  totalTradingValue and foreignNetValue. Explain units with the original
  NEO values and never invent true close price or per-minute net flow.
- A comparison with VNINDEX or VN30 is made only to the latest observed
  index **source_ts <= actual stock received_at**, age <= 5 minutes.
  No future index reading or distant sample is used. Display source
  timing difference and report percentage points, not portfolio alpha.
- The entire available daily ticker universe is 'actually observed stock
  symbols', not a complete guarantee of all HOSE listings or index names.
  Missing ticker returns a no-data message, not fake API response.
- Full narrative covers snapshot, aligned market context, cumulative
  liquidity, foreigners, session observation evolution and limitations.

### Bot as a separate companion product

- Website handles interactive lookup, charts, history, market validation
  and PDF; bot now focuses on alert subscription, explaining alerts,
  concise briefings, and an optional contextual HTTPS web link.
- /watch CODE opt-in is stored per authenticated private chat. /mute CODE
  or /mute ALL removes it, and /watchlist reads only that user's choices.
- Telegram /start watch_vnindex and /start watch_vn30 deep links from web
  explicitly register *only after the owner presses Start*. Other deep
  links never mutate preferences. Chat ID and sender ID must agree.
- The existing scheduled notifier keeps admin's original delivery and
  adds per-user, per-notice delivery deduplication for opt-in users only.
  No group/channel push, no sending user A's update to chat B. 20
  unique subscriber cap guards an academic VPS; request limiter remains.
  Telegram HTTP 400/403 from a blocked subscriber removes that subscriber.
- /why CODE explains the most recent recorded qualifying divergence
  with A−D, Breadth and source observation interval, including explicit
  caution that old episodes are not current market signals.
- /brief CODE gives a short, plain-language source-grounded recap.
- /open CODE links to the web events page, carrying date and index.
  /stock FPT links to a validated web ticker lookup if the site has real
  HTTPS. Without HTTPS it provides truthful operator-only instructions.
- /market, /breadth, /alerts, /chart, /news, /quality etc remain
  compatible for expert/legacy use but no longer fill the main keyboard.
  Charts are delivered only for explicit /chart commands.

### Acceptance evidence

1. Confirm VPS source DB contains at least one actual stockInfo symbol
   and its received_at, ref_price, close_price and total_trading_value.
2. Open web Stocks, search an observed symbol and an absent symbol.
   Verify the absent one shows no data; review chart breaks and context.
3. With two private Telegram accounts, /start, /watch VNINDEX, /watchlist,
   /mute VNINDEX; confirm their preferences remain distinct.
4. During market hours with an eligible source event and timer enabled,
   confirm only opted-in accounts receive a proactive alert; check ledger
   deduplication and admin behavior. Verify /why and /open links.
5. Telegram images must not be sent during ordinary /brief and /watch
   interactions; /chart VNINDEX should still send a deliberately requested PNG.
6. Check Chinese/font/number formatting and source timestamps against SQLite;
   CI is offline and does not prove real market-data completeness.

References: https://neoinvest.vpbanks.com.vn/neo-openapi/docs/streaming/market-stream
and https://core.telegram.org/bots/api.

## 12. Homepage clarity + existing stock heatmap upgrade

The landing page opens with the problem "VNINDEX xanh, nhưng nhiều cổ
phiếu vẫn đỏ?". A brief, readable explanation defines the practical
purpose: compare index direction with stock participation, examine
observations, trace divergence events, and understand uncertainty.
Navigation describes actual user tasks, not unexplained technical jargon.

Homepage source panel reads the most recently saved trading date from
read-only SQLite and makes independent VNINDEX/VN30 summaries. Filter
index **before** collapsing duplicate source-minute records. Each card
includes index level at the last observation, change vs reference,
advances/declines, source timestamp, descriptive state, and divergence
occurrences in the observed sample. Never call it a live quote, a verified
closing price, a full intraday record or a buy/sell signal.

The EXISTING stock heatmap, not a second chart component, now displays
ticker plus signed reference-return percentage in each cell (max 72
per page). Pagination covers **all** eligible observed symbols, sorted by
absolute percentage change, without a hard cutoff after 72. The searchable
stock chooser covers the entire valid sample; clicking the action renders
the existing read-only stock analysis **directly beneath the heatmap**, not
in a distant section above.
Three extra real-sample highlights show the strongest up/down ticker
and highest cumulative trading value ONLY within the observed, filtered
stock list, never market-wide leaders or capital-flow inference.
Equal-sized cells do not represent market-cap weights.

MA Participation is no longer a user-facing route; pure MA research
calculations are dormant to avoid deleting old offline test coverage.

### Practical acceptance after deployment

1. Restart Streamlit after pulling main; inspect homepage on light/dark.
2. Check both index source times/price deltas against actual SQLite rows.
3. Check Stocks heatmap labels, sample-only leader cards and open-ticker.
4. Open an old page=participation bookmark and verify useful redirect.
5. Confirm overview/market/events/quality/PDF still work and Telegram
   continues running separately (the bot code was not changed).

## 13. Heatmap paging and inline stock lookup fix

Regression root cause: the old button set `st.query_params["symbol"]`
and called `st.rerun()`, but the stock detail renderer lived **above**
the heatmap in the same Streamlit page. Users at the bottom saw no visible
reaction. The initial fix added an extra stock analysis renderer immediately under
the heatmap, which duplicated the full ticker research panel already at
the top of the same Stocks page. The reconciled version has exactly **ONE**
stock research panel AFTER the heatmap. The heatmap button sets validated
symbol state plus the URL `symbol` parameter, then the single shared
`render_stock_lookup()` panel reads it on the same Streamlit run. Visitors
can also type a ticker manually, or follow `?page=stocks&symbol=FPT`
from Telegram. The same query and stock_story() are used in all paths.
No separate full chart/metrics/narrative are generated inside the heatmap.

Previously the heatmap silently selected only the 72 tickers with the
largest absolute percentage change. Pagination keeps 72 **per page**
and displays the full eligible set of saved symbols (e.g. 356 stored
symbols become five pages of 72/72/72/72/68). Counts are based on actual
`stockInfo` last-observation rows, filtered by selected trading date and
index membership list; symbols without valid returns are excluded and
must not be described as non-trading or delisted. Default ordering is
absolute return magnitude; equal-size cells do not encode market
capitalization.

Manual acceptance: select Stocks → find and open a symbol from any
heatmap page, confirm it fills the single "Tra cứu và phân tích một mã"
section BELOW the map, without duplicate price cards/charts. Type a
different symbol there; verify it replaces the previous chart rather
than adding one. Confirm Telegram/direct link `?page=stocks&symbol=CODE`
uses that same section, and paging through all observed symbols works.

## 14. Telegram after-session explanation (27/11/2026)

The existing 15:15–16:00 one-per-index daily notice is a scheduled
session recap, not a market anomaly alert. The old message showed only
last state, mean breadth, and divergent point counts; it did not
explain what a recipient could do with those figures.

The updated notifier reuses the website's observed-minute market_story
to show the last NEO source point, its meaning, and how it compares
with all eligible observations, including reversals of the sample
majority. Mean breadth is an average across valid source records,
not a percentage of shares that rose throughout the entire session.
The message now gives concrete /why and /open next steps and explains
why zero divergence does not imply a complete or risk-free session.

Existing opt-in, deduplication ledger, read-only source use and
5-minute scheduled notifier remain unchanged. The optional /brief
command shares the session takeaway without duplicating the web
dashboard. For validation use offline tests; DO NOT manually call
the live notifier with credentials just to preview the message,
because that could send actual messages to subscribers.

## 15. Telegram divergence-alert wording (2026-11-27)

The screenshot from 25 November 10:31–10:32 illustrates an automatic
**intraday divergence alert**, distinct from the 15:15 daily recap.

The alert now uses a consistent, readable progression:

- **What happened**: the INDEX was up with more declining than advancing
  stocks, or down with more advancing than declining stocks; this is
  a breadth/price-direction discrepancy, **not** a stock BUY/SELL signal.
- **Evidence**: date, start and last recorded event source stamps,
  advancing-minus-declining count (A−D) and participation ratio at
  the event's starting source minute, and the actual number of observed
  source messages in the event. Do not claim those messages prove an
  uninterrupted trend.
- **Why it matters**: observing the index alone can hide whether a
  movement is shared across the constituents. The alert helps a
  recipient decide what to investigate, not what to buy or sell.
- **What to inspect next**: later breadth points, the gap-aware chart,
  the divergence journal (`/alerts CODE`), explanations (`/why CODE`),
  and a scoped public HTTPS website link if configured; otherwise
  `/open CODE` explicitly notes the HTTPS prerequisite.
- **Freshness**: the event reached the latest stored source record when
  sent, but this does NOT confirm it still holds at the time the
  Telegram recipient reads the message.

Only `build_alert_message()` text was revised. Event detection logic
(`investigate_events` and minimum 2 source records), eligible freshness
window, subscriptions, send-time cooldown and per-recipient delivery
ledger have intentionally NOT changed. Existing alerts already sent
will not be edited or resent. Verify output by running offline tests;
do not invoke the live notifier to preview messages or expose secrets.
