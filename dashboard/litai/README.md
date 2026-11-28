# Litai — a private briefing for Mount Olympus

Litai is a tab at `/#litai`, with an authenticated `/api/litai/` API. It shares
Mount Olympus's Python service, private Tailscale HTTPS address, Basic login,
host checks, same-origin POST checks and Funnel rejection. It does not create
a listener, open a port, change Tailscale, register a hosted website, or enable trading. Robinhood account access is limited in Litai to explicit read operations. **The user approved the focused deployment, read-only Robinhood monitoring of all active accounts, and a daily 6:00 a.m. Eastern notification.**


## Mount Olympus app and NJIT classes (November 18 update)

The iPhone app is named **Mount Olympus** on the Home Screen. It has Home,
Server, Litai, Classes, and Settings tabs. Litai contains Today, inbox, market,
holdings, news, and traffic. Server shows native host/workload status; service
administration and Clio publishing still open the existing private dashboard.
The project path and bundle/Keychain identity remain `ios/Litai/Litai.xcodeproj`
and `com.mountolympus.Litai` to preserve the prepared app and existing login.
The connection-repair build was signed, installed, and launched on the iPhone. Later builds require a new install; preparing a build does not update the phone.

Native provider connections use an authenticated, single-use ten-minute launch
link, the existing Basic login in the system browser, and the same state/PKCE /
HttpOnly cookie checks as the web flow. The completion scheme
`mountolympus://oauth-complete?result=success` carries no credentials or codes.
The launch endpoint does not bypass dashboard authentication. Gmail/Microsoft
buttons display setup requirements until a server OAuth client is configured.
No Codex connector credential is transferred to the server.

Robinhood watch quotes default to **300 seconds**. The native Connections page
can save that interval for an existing installation. Full holdings use a separate
**900-second** interval; the daily rundown is generated after 6 a.m. Eastern.
Current nine-item watch polling uses about eight MCP calls each cycle; holdings
use about fifteen for the current selected accounts. At five-minute quotes and
15-minute holdings, the estimated 3,806 calls/day including daily filings fit
under the local 4,000/day cap. Larger lists/holdings, retries, or changed account
capabilities can reach the cap: show deferred/stale state and retain source
prices. Do not lower to three minutes without reassessing the budget. Twelve
Data keeps its independent minimum 15-minute, list-size-adjusted cache TTL.
Automatic broker polling still requires the separate server Robinhood consent.

### Connect Canvas

1. Open Mount Olympus → Classes → Connect / manage NJIT Canvas. The web equivalent
   is Litai → Classes. The prefilled origin is `https://njit.instructure.com`;
   the supplied `/courses` URL is normalized to that origin.
2. For this single-owner personal app, generate an access token from Canvas
   Account → Settings → Approved Integrations → New Access Token, if NJIT allows
   it. Set a short expiry and purpose such as `Mount Olympus assignments`.
3. Enter it in the secure app form, never in chat, a URL, Git, logs, or the README.
   It is sent over private HTTPS, cleared from the form, and encrypted using the
   separate server key. The phone never persists the Canvas token.
4. A fixed GET courses request verifies access before replacing an old connection.
   Then the independent worker refreshes active courses and assignments every
   15 minutes. Use manual refresh to queue a due poll; it does not bypass caching.
5. An expired token or NJIT denial produces an error with last-good timestamps.
   Generate a replacement and reconnect. Disconnect removes the local encrypted
   connection and coursework; revoke the token in Canvas to invalidate it there.

A personal token can inherit broader account permissions than Litai needs. This
adapter only permits `GET /api/v1/courses` and
`GET /api/v1/courses/:course_id/assignments`, with bearer credentials in headers.
No submissions, grading, messaging or file download routes exist. Provider-level
read-only enforcement requires an NJIT-issued scoped OAuth developer key for
those two GET scopes; that flow is not implemented here. Manual token connection
is for the owner only, not distribution to other users. See
[Canvas OAuth and token guidance](https://developerdocs.instructure.com/services/canvas/oauth2/file.oauth).

Pagination uses Canvas Link headers, validating the exact HTTPS tenant and API
path before forwarding a bearer token. Redirects/private DNS are rejected by the
shared transport. Ten pages per resource, twenty active courses, 2,000 assignments total, fifty calls per
minute and 3,000/day bound the integration. Any failed/over-limit page retains the
previous complete snapshot with an error; partial results never replace it.
The cache and token are encrypted. Retention follows the existing 1–30 day
setting, default seven; back up the SQLite database and matching token key using
the encrypted backup/recovery procedure below. See
[Canvas pagination](https://developerdocs.instructure.com/services/canvas/basics/file.pagination).

### What daily class briefings can say

The factual class briefing shows unsubmitted work due in the next fourteen days,
past-due items from the last thirty days, tasks with no published due date, and
new/changed assignment titles, dates or submission status since the baseline.
Quizzes/discussions appear when exposed as graded Canvas assignments; ungraded
calendar events, instructor messages, hidden work and tasks outside Canvas are
not covered. Published Canvas submission status is not proof of offline work.
The first complete sync establishes a baseline. Change day boundaries follow
the configured timezone. Verify deadlines against original Canvas links.

For a deeper explanation of today's classes, provide the syllabus, weekly/course
schedule, lecture slides/notes, assigned readings and assignment rubrics. This
release syncs assignment metadata and short plain-text instruction excerpts; it
does not download lecture files or summarize unseen materials. Course text is
untrusted data, cannot trigger actions, and is never sent to external AI.
The existing 6 a.m. Codex notification now includes only sanitized assignment
names, courses, due dates and links plus the factual briefing and status; it
omits instruction excerpts and lecture text. No duplicate daily job was created.

### Validate this update

Verified November 18: **86 dashboard tests** and **four Swift core tests** pass.
Unsigned iPhone and Simulator builds succeed. Mount Olympus Home, Classes,
Canvas setup and Gmail connection states were visually checked in a disposable
Simulator, which was removed afterward. The live revision retained nine watch
entries, 64 positions and five selected accounts. Gmail/Canvas and unattended
Robinhood remain disconnected pending owner setup/consent. Authentication,
exact Origin, host and Funnel checks passed against the live service.


```sh
PYTHONPATH=.:dashboard /tmp/litai-venv/bin/python -m unittest discover -s dashboard -p 'test_*.py'
node --check dashboard/litai.js
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --package-path ios/Litai
```

The first path is the verification venv on this Mac; on the server use its Python
with the documented `cryptography` prerequisite. Canvas tests cover complete
pagination, credential destination checks, encrypted cache/token storage, cache
coalescing, error retention, disconnect races, due/submitted/undated semantics,
no model calls, fixed read-only routes, and native OAuth replay/origin protection.


## Daily calendar agenda and email read status (deployed November 18)

The latest source adds **What’s coming up today** to web Today and native Litai
Today, plus a Calendar page and calendar connection/selection screens. It combines
Google events for the configured local day with unsubmitted Canvas assignments
due that day. Times use the configured IANA timezone (America/New_York initially),
including DST days; all-day end dates are exclusive. Ongoing/ended events stay
visible, declined/cancelled invitations are omitted, recurring events expand on
the provider, and shared invitations deduplicate by UID and occurrence time.
Calendar and Canvas freshness/errors are separate. At midnight or a timezone
change, an old calendar day's events are hidden until a current sync succeeds.
An empty/disconnected/error agenda never claims the day is free.

### Google Calendar setup

1. Reuse the existing Mount Olympus Google project and **existing** OAuth web
   client/secret. Enable **Google Calendar API** in Google Cloud → APIs & Services
   → Library. No billing, paid subscription, new server port or public host is needed.
2. Add these exact authorized Web redirect URIs to that same client:
   - `https://homeserver.tail7acae5.ts.net/api/litai/oauth/google_calendar/callback`
   - `http://localhost:8790/api/litai/oauth/google_calendar/callback` for the
     existing private SSH tunnel fallback. The tunnel command is in Gmail setup.
3. In Google Auth Platform → Data Access, configure only the additional read scopes
   `https://www.googleapis.com/auth/calendar.events.readonly` and
   `https://www.googleapis.com/auth/calendar.calendarlist.readonly`.
   `openid email` identifies the verified account. Keep the three existing test
   users; school policy can require administrator approval.
4. After deploying the reviewed source, open native Mount Olympus → Litai →
   Calendar & today's deadlines → Manage calendar connections (or web Litai →
   Settings & status → Calendar connections). Enter each account email and connect
   it through its own Google consent. Existing Gmail consent does not grant
   calendar access. This creates a **separate encrypted calendar token**, not an
   inbox connection. No calendar credential is copied into the iPhone.
5. Primary and Google-selected calendars are followed initially, up to twelve per
   account. Use Choose calendars to save any subset, including none. Unknown IDs
   are rejected; deselection removes cached agenda events immediately and queues
   a fresh poll. Disconnect removes that token, selection and encrypted cache.

Calendar requests are fixed GET calendarList/events calls, bounded to ten pages
of 250 items per resource. A failed or over-limit page retains the previous
complete encrypted snapshot with an error. Polling is five minutes, capped locally
at 100 requests/minute and 5,000/day across calendar accounts. Google project/user
quotas still apply; no paid quota increase is requested. Calendar data uses the
existing 1–30 day retention/encrypted backup mechanism. Only today's event
metadata is cached; descriptions, attendees, conferencing secrets and attachments
are not persisted. Outlook/Apple calendars are not implemented in this revision.
Subscribe/import them into a selected Google calendar if appropriate; no iPhone
calendar permission or continuous tracking is requested.

### Optional provider read-status sync

The owner requested that opening an email in Litai or successfully generating a
new local AI summary count as reading the source email. Both policy switches
start enabled for this installation, but **existing read-only grants cannot write**.
Use native Settings → Connections → Enable / reconnect read-status sync for each
account (web equivalent under Email connections). Review the provider's broader
permission disclosure before consenting. Gmail requires `gmail.modify`, which
also permits sending and other mail changes at the provider; Microsoft requires delegated
`Mail.ReadWrite`. Mount Olympus implements only fixed Gmail POST
`messages/{cached-id}/modify` with `{removeLabelIds:["UNREAD"]}` or fixed Graph
PATCH `me/messages/{cached-id}` with `{isRead:true}`. No route supports send,
archive, trash, delete, mark-unread, arbitrary labels or arbitrary provider URLs.
Mail read-status consent and calendar consent are independent flows.

- **Read in Litai** opens a retained message, loads bounded inline plain text,
  then marks it read only after a successful fetch and only with the switch and
  matching grant. The full body is transient and is not saved in the server
  database, phone snapshot or localStorage. No HTML executes, attachments are
  fetched, remote images load, or body text goes to a model.
- New **successful local Ollama** preview summaries mark that message read when
  enabled and authorized. Provider snippets, ordinary polling, scrolling, failed
  model calls and reused summaries never count as new reads. Summary generation
  stays off until local AI is enabled; it is labeled AI-generated.
- A denied/expired mark-read grant shows a clear reconnect/error message without
  pretending that the provider changed. Read receipts are encrypted and prevent
  an older in-flight poll from reverting a successful read. A later fresh poll
  remains authoritative if the message is marked unread elsewhere.
- Disabling either switch affects future triggers only. No retroactive bulk
  operation is performed. Disconnect/re-consent is serialized against writes;
  stale refresh/cursor responses cannot overwrite a newer consent token.

The 6 a.m. notification-status export includes only calendar title/time/source
links and Canvas due-today metadata, with freshness. It excludes event locations,
account identities, descriptions and all email text. The native 6 a.m. local
notification remains a private reminder to open the app, not a background fetch
of personal event/mail content. The existing Codex briefing includes the safe
agenda once this revision is deployed. Untrusted source text has no tool authority.

### Focused update and validation

The owner approved this revision on November 18; the ten-file server update is
deployed and verified. Native 1.0(3) installation is pending an available iPhone. Preserve unrelated working-tree
changes. Copy only the reviewed Litai package/assets below into a protected stage,
back up code and SQLite using the online backup API, compare live SHA-256 hashes,
compile staged Python, then atomically replace these paths:

```
litai/calendar.py  litai/providers.py  litai/net.py  litai/store.py
litai/service.py   litai/http.py       litai/manage.py  litai/README.md
litai.js          litai.css
```

Restart only `systemctl --user restart homelab-dashboard`; verify loopback/HTTPS
login/Origin/Funnel guards and sanitized account states. Do not run the main
Mneme/Clio deployment or copy provider config, token keys or a development DB.
No schema migration is required; new policy/selection records use existing KV.
Install native build 1.0(3) using the existing bundle/Team and current iPhone
pairing after approval. Keep the preceding code backup for rollback; restoring
old code does not restore/revoke provider grants. Revoke the broader grant at the
provider if rolling back mark-read functionality.

Prepared-revision verification: **110 dashboard tests and five Swift core tests passed**, signed Release build 1.0(3) succeeded, and phone-width browser QA measured 390px content at a 390px viewport. Existing unrelated file hashes still match the preservation baseline. Calendar consent and actual provider mark-read writes remain untested live until deployment and new consent. The paired iPhone was disconnected at the check; this build is not installed yet.

Official contracts: [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth),
[Calendar event windows](https://developers.google.com/workspace/calendar/api/v3/reference/events/list),
[Gmail mark-read operation](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/modify),
[Graph message update](https://learn.microsoft.com/en-us/graph/api/message-update?view=graph-rest-1.0).

## Inspection and implementation choices

Read-only inspection on November 17, 2026 found:

- Mount Olympus: active `homelab-dashboard.service`, system Python 3.12.3,
  `/home/sunny/.local/share/homelab-dashboard/server.py`, loopback `127.0.0.1:8790`.
- Private Tailscale Serve: `https://homeserver.tail7acae5.ts.net/` → port 8790;
  a separate tailnet-only 8443 route belongs to Mneme. No public Funnel route.
- Docker: Clio on loopback 8765; Jellyfin and Navidrome are independent containers.
  No nginx or Caddy configuration at their usual `/etc` locations. Tailscale Serve
  is the dashboard reverse proxy. No changes were made to any of these services.
- About 5.7 GiB available RAM, 368 GiB free on the 442 GiB root volume.
- Ubuntu already has `cryptography`. Its private worker configuration names an
  Ollama instance on the gaming PC. That instance did not respond to the health
  check; no wake request was sent.
- Substantial existing uncommitted Mneme/Clio work. Before implementation, the
  deployed `server.py`, `dashboard.js`, `dashboard.css`, and `index.html` hashes
  exactly matched their pre-existing working-tree versions. Litai's edits to the
  existing frontend/server are additive. Existing authentication and CSP are
  unchanged; no new third-party script permission is needed.

The practical stack is the existing Python/vanilla HTML/CSS/JS application,
SQLite and seven independent, bounded polling workers inside the same process.
There is no Node build, Redis, PostgreSQL, Docker migration, or extra reverse
proxy. SQLite is appropriate for this single-owner, low-write workload. Each
worker has a separate lock, provider failures preserve last-good data, and
network work does not hold the settings lock. Docker Compose was deliberately
not added after the user's clarification to reuse the existing service.

Files:

- `service.py`: settings, scheduling, OAuth, briefing snapshot and privacy policy.
- `providers.py`: interchangeable read-only mail, quotes, RSS/video and traffic adapters.
- `net.py`: HTTPS transport with public-IP DNS validation/pinning, fixed host lists,
  certificate/hostname validation, bounded responses, timeouts and no redirects/proxies.
- `store.py`: SQLite, persistent quota counters and Fernet-encrypted mailbox data.
- `http.py`: routes behind the existing Mount Olympus guards.
- `manage.py`: initialization and authenticated, passphrase-encrypted backup/recovery.
- `../litai.js`, `../litai.css`: responsive, scoped interface. Existing Clio styles
  and JavaScript behavior are retained.

## Robinhood, holdings and the 6 a.m. rundown

The market source can now be the user's actual **Daily Dashboard** Robinhood
watchlist. It supports equities, USD crypto quotes and index values, preserves
exchange timestamps, and clearly labels imported snapshots. Initial reads use
the existing Codex Robinhood connection. No connector credentials are extracted
or copied to the server.

For unattended refresh, use **Settings → Market watch → Connect Robinhood**.
Litai registers its own public OAuth client with Robinhood's official MCP
service and uses authorization code + PKCE, single-use browser-bound state and
encrypted refresh/access tokens. **Robinhood currently advertises only the broad
`internal` OAuth scope. This is not a provider-enforced read-only token.** The UI
shows that before consent. Litai enforces an explicit read-only tool allowlist
at both protocol and tool-call boundaries; no generic MCP proxy or broker write
route is exposed. The existing paused trading automations are unchanged.

The official discovery endpoints were verified directly:

- `https://agent.robinhood.com/.well-known/oauth-protected-resource/mcp/trading`
- `https://agent.robinhood.com/.well-known/oauth-authorization-server`
- MCP: `https://agent.robinhood.com/mcp/trading`
- Authorize: `https://robinhood.com/oauth`
- Token: `https://api.robinhood.com/oauth2/token/`
- Public-client registration: `https://agent.robinhood.com/oauth/trading/register`

See [Robinhood's official connection documentation](https://robinhood.com/us/en/support/articles/onboarding-an-external-agent/).
This flow requires no provider client-secret entry. Complete consent yourself;
Litai never requests your Robinhood password. The private HTTPS callback is
`/api/litai/oauth/robinhood/callback`; localhost-over-SSH is available if needed.
An unsupported grant/redirect fails closed rather than exporting another app's token.

The user explicitly selected **all active accounts** for holdings. Equity,
crypto and enabled option positions are read with complete pagination, limited
to 300 positions. Closed/zero positions are excluded. Account numbers and
selection policy are encrypted; the frontend sees opaque selection IDs and
masked labels. Holdings and daily reports are also encrypted. No balance,
buying-power, order or transaction-history queries are required. Other account
choices can be selected in Settings. An underlying stock quote is never used as
an option-contract valuation; pending option events and expiry are shown.

Holdings refresh at most every fifteen minutes while server OAuth is connected.
At **6:00 a.m. America/New_York**, the daily report assembles observed price moves,
company RSS headlines/excerpts and recent SEC filings, with source dates, original
links and explicit coverage gaps. Up to 100 unique held symbols receive news and
filing checks; all monitored positions remain visible. Company news uses the
public Yahoo Finance RSS endpoint and sends ticker symbols only, never account
numbers, quantities, balances or email text. SEC indexes are read through
Robinhood for equity/option underlyings; no filing query is fabricated for crypto.
News and filings do not establish why a price moved. The report is deterministic,
not an AI recommendation. This work does not resume trading.

Independent workers isolate holdings and daily news from email, general news,
traffic and watchlist refreshes. A local safety budget caps Robinhood MCP attempts
at 50/minute and 4,000/day; these are Litai limits, not a claim about Robinhood's
published quotas. Provider throttles retain cached data. No subscription was bought.

The Codex chat heartbeat `litai-6-am-daily-briefing` is **PAUSED** at the
owner's November 19 request: the summary belongs in Mount Olympus itself.
The Python background workers still refresh all connected sections, and the
holdings rundown is assembled after 6 a.m. Eastern without needing Codex or the
Mac. The native 6 a.m. reminder opens Litai → Today. Today now renders a compact,
factual server-assembled briefing with agenda, Canvas deadlines/changes, email
counts, holdings movers/company reports/filings, publisher headlines and commute.
This assembly uses no AI service. Opening Today does not mark emails read;
message opening and successful opt-in local summaries retain their existing rules.
Each card keeps source freshness/errors; old daily reports are labeled stale.

### Authorized snapshot import

Temporary export JSON has this shape (real data only; never commit exports):

```text
{
  retrieved_at: UNIX retrieval time,
  watchlist: {id, name, items: [{symbol, object_type}]},
  equities: {results: [real get_equity_quotes rows]},
  crypto: {results: [real get_crypto_quotes rows]},
  indices: {quotes: [real get_index_quotes rows]},
  holdings: {
    selection: "all",
    accounts: [real current get_accounts rows],
    positions: [{account: full account_number, kind: "equity"|"crypto"|"option", data: real complete tool data}]
  },
  filings: {TICKER: real get_sec_filing_index data}
}
```

Equity quotes must cover the watchlist and held equity/option symbols, with
crypto quotes for held/watchlist assets. Use batches of at most 20 equity symbols.
Keep the source timestamps, including stale/closed-market timestamps. Resolve all
position pages first; import rejects incomplete pagination and never labels an
import as automatic live sync. Full account identifiers are accepted only in this
private CLI import and encrypted before storage; they are never returned to the
browser. The import CLI has no web endpoint.

```sh
# Run on Mount Olympus from the installed dashboard directory, after approval.
umask 077
python3 -m litai.manage import-robinhood /path/to/private-real-export.json --briefing
python3 -m litai.manage notification-status
```

Delete the owned temporary export after import. `notification-status` emits only
approved briefing data and email aggregate counts, not credentials or email text.
When server OAuth is connected, normal worker refresh replaces snapshot imports;
the CLI refuses to overwrite a connected watchlist with a manual import.

## What works and what needs setup

| Area | Implemented behavior | Setup / limits |
|---|---|---|
| Today | Cached daily briefing, unread priorities, changes since last browser visit, per-source freshness | Changes use per-browser IDs/hashes; first visit has no baseline. Different devices keep separate baselines. |
| Email | Multiple independent Gmail and Microsoft OAuth accounts, unified previews and groups, plain-text detail reader, optional mark-read sync, source links, encrypted tokens and previews | Dedicated provider clients and consent required. Up to 30 accounts; latest 50 inbox messages each, restricted to retention period. Not an exhaustive inbox search. |
| Stocks | Editable tickers, quote/change/currency/source/market status/timestamps, caching and quota guards | Key and confirmation of personal display entitlement required. Delay is conservatively labeled unverified; no live-price claim. |
| News | Local/world RSS and Atom, short attributed excerpts, deduplication, source dates and links | BBC/NPR defaults need no key. Set location label and explicitly add a local feed. No geolocation. |
| Videos | Selected news-channel feed, verified duration ≤5 minutes and embeddability, click-to-load YouTube player | YouTube Data API key; BBC News channel currently approved. No download, proxy, transcript extraction or republication. |
| Traffic | Named directional routes, fixed endpoints, road labels, commute windows, traffic travel time and optional road-filtered area incidents | TomTom key; manually supplied coordinates and optional small incident box. Incidents are area-based, not a precise route-corridor match. |
| AI | Optional local Ollama summaries of short email previews, labeled AI-generated, with original links | Off by default. Local worker must be available. No cloud AI provider or automatic Wake-on-LAN. News uses publisher excerpts; the overall briefing is deterministic. |
| Operations | Persistent settings/cache/budgets, connection/status page, refresh button, encrypted backup and recovery | Provider configuration is read at process start; restart after editing server secrets. |

Unread-based “needs attention” and newsletter grouping are heuristics. They do not
assert urgency. Grouping and previews do not change mail state; explicit opening and successful new local AI summaries follow the optional read-status policy. No email body HTML, attachments,
remote images, tracking pixels or action links are rendered. Provider previews
are limited to 500 characters. Local AI output is also plain escaped text.

## Prerequisites and local verification

- Python 3.12+, SQLite (Python standard library), trusted CA certificates.
- `cryptography` for connecting email and encrypted backup commands. Ubuntu's
  maintained `python3-cryptography` package works with the existing system Python.
  An isolated development environment can use the supplied pinned requirement.
- Existing dashboard authentication and private Tailscale Serve configuration.
- Provider accounts/credentials only for the integrations you enable. Do not
  purchase a subscription, supply brokerage credentials, or enable public ingress.

From the repository root:

```sh
python3 -m venv /tmp/litai-dev
/tmp/litai-dev/bin/python -m pip install -r dashboard/litai/requirements.txt
PYTHONPATH=.:dashboard /tmp/litai-dev/bin/python -m unittest discover -s dashboard -p 'test_*.py'
node --check dashboard/litai.js
bash -n dashboard/install.sh
PYTHONPATH=. /tmp/litai-dev/bin/python dashboard/server.py \
  --demo --litai-preview /tmp/litai-preview --port 8792
```

Open `http://127.0.0.1:8792/#litai`. This is a loopback-only preview with provider
polling disabled. The surrounding dashboard's demo metrics are labeled example
data; Litai uses real empty/disconnected states and persists only local settings.
Never use `--demo` for the installed dashboard. Stop preview with Ctrl-C.

The current Mac Python lacked its configured CA bundle. Real RSS checks succeeded
using `SSL_CERT_FILE=/etc/ssl/cert.pem` (the macOS system trust bundle). Fix the
Python CA installation or use that trusted bundle for local provider tests;
**never disable certificate verification**. Ubuntu uses its normal system trust store.

## Deployment — only after approval

Do not run the main Mneme deployment script for Litai. Do not reset or commit the
repository's existing unrelated changes. The existing dashboard installer has
been extended for future installs, but the focused update below copies only the
three changed integration files, new assets and Litai package. It does not copy
Mneme, Clio, credentials, dashboard CSS, login code, or systemd configuration.

The reviewed pre-Litai hashes on the server are:

```text
021028de60ee102b446de815f9f82963441b128a58b9430b9b6a75142121fbdb  server.py
6fef5966cf174b6c5ccc14ddd2e06eaa95d179e797dcf26b502333e45eaa8693  dashboard.js
297f27c4eff26f9d4f4514ea5f195726f02d4e5a42516092f4a06298c51a7872  index.html
```

If any hash differs, stop and review the newer live changes before replacing
anything. These are initial-release preconditions, not perpetual update hashes.

After the user approves this release, run from the Mac repository root:

```sh
COPYFILE_DISABLE=1 tar --format=ustar --exclude='__pycache__' --exclude='*.pyc' \
  --exclude='providers.json' --exclude='token.key' --exclude='*.sqlite3*' \
  -czf /tmp/litai-release.tar.gz \
  dashboard/server.py dashboard/index.html dashboard/dashboard.js \
  dashboard/litai.js dashboard/litai.css dashboard/litai
scp /tmp/litai-release.tar.gz sunny@100.75.237.37:/tmp/litai-release.tar.gz
ssh sunny@100.75.237.37
```

On Ubuntu, in that SSH session:

```sh
set -eu
umask 077
release_dir=$(mktemp -d /tmp/litai-release.XXXXXXXX)
tar -xzf /tmp/litai-release.tar.gz -C "$release_dir"
app_dir="$HOME/.local/share/homelab-dashboard"
cd "$app_dir"
sha256sum -c <<'HASHES'
021028de60ee102b446de815f9f82963441b128a58b9430b9b6a75142121fbdb  server.py
6fef5966cf174b6c5ccc14ddd2e06eaa95d179e797dcf26b502333e45eaa8693  dashboard.js
297f27c4eff26f9d4f4514ea5f195726f02d4e5a42516092f4a06298c51a7872  index.html
HASHES
python3 -c 'from cryptography.fernet import Fernet; from cryptography.hazmat.primitives.ciphers.aead import AESGCM'
PYTHONPYCACHEPREFIX="$release_dir/pycache" python3 -m compileall -q "$release_dir/dashboard"
backup_dir="$HOME/.local/share/homelab-dashboard.before-litai.$(date -u +%Y%m%dT%H%M%SZ)"
cp -a "$app_dir" "$backup_dir"
chmod 700 "$backup_dir"
# Stop only Mount Olympus while copying the small reviewed update.
systemctl --user stop homelab-dashboard
install -m 0600 "$release_dir/dashboard/"{server.py,index.html,dashboard.js,litai.js,litai.css} "$app_dir/"
install -d -m 0700 "$app_dir/litai"
install -m 0600 "$release_dir/dashboard/litai/"*.py "$app_dir/litai/"
install -m 0600 "$release_dir/dashboard/litai/README.md" "$app_dir/litai/README.md"
cd "$app_dir"
python3 -m litai.manage init
systemctl --user start homelab-dashboard
systemctl --user is-active homelab-dashboard
tailscale serve status
tailscale funnel status
```

If copying/initialization fails after stopping, run the rollback below before
leaving the session. No new systemd unit, sudo operation or proxy change is needed.
The existing login must continue to protect both `/#litai` and `/api/litai/snapshot`.
Verify login refusal, correct HTTPS hostname, blocked Funnel headers, source
freshness, and existing Overview/Clio operation after startup. Missing provider
keys should produce disconnected cards; BBC/NPR should populate independently.
Never print the dashboard password or provider JSON into logs or chat.

For later updates: take an encrypted data backup, compare deployed code hashes to
the last reviewed release, run tests, copy only reviewed files with the dashboard
stopped, then start and verify it. Provider configuration is outside the code
release. Keep a code backup until the release is verified. The focused Litai update was deployed with user approval; unrelated services and repository work were preserved. No source was pushed.

Rollback in the same Ubuntu session, using the saved `backup_dir`:

```sh
systemctl --user stop homelab-dashboard
cp -a "$backup_dir/." "$app_dir/"
systemctl --user start homelab-dashboard
systemctl --user is-active homelab-dashboard
```

This restores the previous code. Newly added Litai files can remain unused.
Litai data/configuration remain outside the code directory; do not remove them
as part of code rollback.

## Server-side secrets

Initialization creates files only when absent; it never regenerates an existing
key. On the installed server, `cd ~/.local/share/homelab-dashboard` and run
`python3 -m litai.manage init` if deployment has not already initialized it.

- `~/.config/homelab-dashboard/litai/providers.json`: OAuth clients and API keys;
  mode `0600`, directory `0700`. Edit privately on the server.
- `~/.config/homelab-dashboard/litai/token.key`: random Fernet key, separate from
  the database; mode `0600`. Never place it in Git, shell arguments or logs.
- `~/.local/share/litai/litai.sqlite3`: mode `0600`, directory `0700`.
  Refresh/access tokens and sender/subject/preview/AI text are encrypted with
  authenticated Fernet encryption. Account labels, routes, preferences, news,
  quotes and quota counters are protected by file permissions, not field encryption.

Use the shape in `providers.example.json`. Empty values leave providers
unconfigured. Do not paste real secrets into the browser or README. Keep a
separate dedicated OAuth registration for Litai. Restart only
`homelab-dashboard` after changing provider configuration, following approval.
If a secret is compromised, revoke/replace it at its provider and reconnect.
Rotating `token.key` requires decrypting/re-encrypting existing data or removing
local connections and reconnecting; overwriting it alone loses access to tokens.

This protects a lost database without its key. It does not protect data against
an attacker controlling the server user/root. Use disk encryption and restricted
SSH/tailnet membership. Provider calls send the necessary data to that provider:
mail access to Google/Microsoft, tickers to Twelve Data, route endpoints/incident
area to TomTom, selected feeds to publishers, and video IDs to Google. Local AI
sends email previews only to the private Ollama endpoint after opt-in.

## November 18 connection repairs

Canvas may list historical enrollments as active. If more than twenty courses
are returned, Litai now follows the owner's Canvas dashboard favorites, up to
twenty, and explicitly displays coverage. Star/unstar courses in Canvas to change
that selection. Empty/oversized favorites produce actionable errors, not silent
partial coverage. The fixed read-only allowlist additionally permits
`GET /api/v1/users/self/favorites/courses`; cross-host pagination is still rejected.

The iPhone Connections screen now has **Set up Google connection**. It walks
through a dedicated Google Cloud project, enabling Gmail API, Google Auth
Platform branding/audience, and creating a Web application client with the exact
private callback below. Client ID/secret are submitted only to the authenticated,
same-origin `POST /api/litai/connections/google-client` endpoint. This strict
endpoint accepts only those two fields, uses atomic mode-0600 configuration
writes, preserves other providers, returns no secret, rejects symlinked or
invalid configuration, and refuses client changes while existing Gmail grants
would be broken. It never changes requested email scopes. The phone clears the
secret from its form and does not persist it. Back up providers.json only in the
documented encrypted backup alongside the separate encryption key.

Robinhood's current authorization page requires desktop agent login for this
owner. The direct Tailscale callback also produced a Robinhood provider error.
A loopback callback was verified successfully on November 18: on the Mac run
`ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8790:127.0.0.1:8790 sunny@100.75.237.37`,
then open `http://localhost:8790/#litai`, sign in, and choose Litai → Settings &
status → Connect Robinhood. Finish consent and let it return to localhost. This
routes the callback through encrypted private SSH to the existing authenticated
server; there is no public ingress. Close the tunnel after connection succeeds.
The server stores its own encrypted refresh token and continues polling without
the tunnel. Never copy or reuse Codex connector credentials. A successful Robinhood login
alone is not proof that Mount Olympus received an OAuth grant; confirm the
server connection status. Once connected, the same server polling serves both
web and native clients. No mobile user-agent spoofing or auth bypass is used.

## Connecting Gmail accounts

1. In Google Cloud, create a dedicated project, enable Gmail API, and configure
   an OAuth consent screen. For personal use in Testing, add each permitted
   Google account as a test user. School Workspace policy may block consent.
2. Create an OAuth **Web application** client. New accounts request only
   `https://www.googleapis.com/auth/gmail.readonly`. Optional mark-read consent
   requests `https://www.googleapis.com/auth/gmail.modify` instead; see the
   read-status section below. No separate gmail.send or compose scope is requested; gmail.modify itself allows broader mail operations at Google, which this app does not implement.
   Opening a cached message fetches its inline body as plain text, without attachments.
3. Register the exact callback for the address used during connection:
   `https://homeserver.tail7acae5.ts.net/api/litai/oauth/gmail/callback` if Google
   accepts that redirect in your registration. Do not make the host public.
4. If domain ownership/redirect rules prevent using `.ts.net`, register
   `http://localhost:8790/api/litai/oauth/gmail/callback` instead. Open a private
   SSH tunnel from your Mac:

   ```sh
   ssh -N -o ExitOnForwardFailure=yes \
     -L 127.0.0.1:8790:127.0.0.1:8790 sunny@100.75.237.37
   ```

   Use `http://localhost:8790/#litai` for the connection flow, sign in to the same
   dashboard, and keep the tunnel open until the callback completes. The remote
   server stores the tokens; normal browsing can return to private Tailscale HTTPS.
5. Enter client ID/secret under `gmail` in server-side `providers.json`, restart
   the dashboard, then Settings → select Gmail → label → Connect. Complete the
   provider consent yourself. In the native app use Settings → Email & Robinhood
   accounts → Add another Gmail account. Repeat separately for each address;
   one server OAuth client serves these independent grants. Reconnecting the same
   verified Gmail address replaces its token rather than duplicating the inbox.

OAuth uses authorization code + PKCE S256, a ten-minute, single-use state and an
HttpOnly SameSite=Lax browser-binding cookie (Secure on HTTPS). Callbacks still
require the existing dashboard login and expected hostname. Denied consent,
wrong browser/state/origin and replayed callbacks fail closed. No code, token,
state or callback query is logged.

Gmail read-only is a restricted scope. Testing-mode external applications can
have refresh tokens expire after seven days; publishing may require Google's
verification process. Do not bypass Workspace administrator controls. Dedicated
clients avoid inheriting previously granted wider permissions; unexpected
returned write scopes are rejected unless the bound flow explicitly requested the supported mark-read mode. Existing Google/Microsoft connectors in
Codex are not reused as server-side OAuth credentials.

## Connecting Outlook / Microsoft / school accounts

1. Register a dedicated application in Microsoft Entra. Choose supported account
   types to include the personal/organizational accounts you intend to connect.
   Litai uses the `common` OAuth v2 endpoint for delegated user consent.
2. Add a **Web** callback matching the dashboard address:
   `https://homeserver.tail7acae5.ts.net/api/litai/oauth/microsoft/callback`,
   or the SSH-tunnel fallback `http://localhost:8790/api/litai/oauth/microsoft/callback`.
3. Add delegated `Mail.Read` and `offline_access`; remove default `User.Read` if
   it was added automatically. Optional read-status sync instead needs delegated
   `Mail.ReadWrite` plus `offline_access`. No application permissions, `Mail.Send`,
   tenant-wide access, or administrator credentials.
   `Mail.ReadBasic` excludes body previews, so it cannot supply the requested
   concise content summaries. A school tenant can still require admin approval.
4. Put client ID and client-secret **value** under `microsoft`, then restart.
   In Settings, select Microsoft, enter a recognizable account label, and complete
   consent yourself. Repeat for every account. Microsoft labels are user supplied;
   Litai does not request profile-read permission merely to identify the label.

The current adapter polls a bounded authoritative inbox window. The sync
interface separates full snapshots from future incremental implementations.
Expired Gmail history cursors (404) or Microsoft delta cursors (410) cause a safe
full poll; other errors retain the last successful snapshot. Incremental sync
itself is intentionally not enabled in this release. Expired/invalid refresh
credentials show a reconnect state. Tokens rotate when returned by Microsoft.
Disconnect removes local account tokens and cached messages; revoke the app grant
in the provider account's security page to invalidate remote consent too.

## Stocks: watchlist and Twelve Data

Add comma-separated uppercase symbols in Settings (up to 30). Configure
`twelve_key` server-side. The adapter uses `/quote`, exposing latest available
close/price, daily change, percentage change, currency, provider market-open
state, source time and fetch time. Provider candle timestamps are not claimed to
be trade-execution timestamps. No market-state guess is substituted on errors.

Current published Basic limits: **8 API credits/minute, 800/day**. Batch symbols
consume credits per symbol; batching does not evade the limits. Litai reserves
attempts persistently before requests, caps at **7/minute and 700/day**, caches
for at least 15 minutes (the quote setting defaults to five for Robinhood), adapts TTL for larger lists and prioritizes
oldest quotes. Manual refresh cannot bypass TTLs or budgets. For five tickers at
30-minute intervals, roughly 240 quote requests/day fit below the local cap;
provider errors also consume reserved attempts. Quote snapshots are labeled
cached/delay-unverified; actual real-time/delayed rights depend on the market and
subscription. Existing quotas used by another app are unknown to Litai.

**Licensing matters:** Basic currently lists “internal non-display usage.” Do not
assume it authorizes even private dashboard display. Ask Twelve Data to confirm
your personal display entitlement. Only then set
`twelve_display_rights_confirmed` to `true`. Litai will not enable or buy a plan.
If that use is not allowed, keep stocks disconnected and replace `TwelveData`
with a provider adapter licensed for personal display. The rest of Litai continues.

## News location, sources and short videos

Set an area label such as a city/county in Settings; this is not a geolocation
request. Add an HTTPS RSS/Atom URL and select local/world. Initial approved hosts:
`feeds.bbci.co.uk`, `feeds.npr.org`, `www.theguardian.com`, `rss.nytimes.com`,
`www.njspotlightnews.org`, `www.nj.com`. An operator can extend `FEED_HOSTS` after
reviewing the publisher, feed format and usage rights. Redirects are not followed;
use the final approved HTTPS feed URL. The server checks and pins public DNS
addresses to prevent a feed from reaching localhost, LAN, Tailscale or metadata
services. Feed text cannot choose server-side request destinations.

BBC World and NPR World are defaults. NJ Spotlight's
`https://www.njspotlightnews.org/feed/` is an optional local-source starting point;
select your actual area/source rather than assuming this is your location. Feed
availability can change. Excerpts remain short, attributed and linked to the
publisher. XML entities/DOCTYPE are rejected. Stories are deduplicated by
normalized headline and canonical source URL; this is not semantic event clustering.

For videos, create/enable a YouTube Data API project yourself and put a restricted
API key in `youtube_key` (restrict it to YouTube Data API and server IP where
practical). Settings → Add BBC short news video feed. The approved channel is
BBC News `UC16niRr50-MSBwiO3YDb3RA`. The worker reads its publisher feed, calls
`videos.list` for `contentDetails,status`, and keeps only embeddable videos lasting
at most five minutes. No key means a disconnected video section, not unverified
“short” claims. Default refresh is 30 minutes; a local cap of 500 metadata calls/day
is far below YouTube's usual project quota, but a shared project may have less
remaining quota. No YouTube upload permission or OAuth is requested. Embeds load
only after clicking and may still be blocked by age/region/provider restrictions;
the original link remains available. Playback contacts YouTube directly.

## Traffic and TomTom

### Ewing ↔ NJIT school commute (prepared November 19)

The new native Traffic → Set up Ewing ↔ NJIT commute screen and the web Traffic
page save two directions for Monday–Thursday. Defaults use approximate Ewing
town center (40.26991, -74.79989) and the NJIT parking area from the university's
[154 Summit Street directions](https://www.njit.edu/about/maps-directions)
(40.741697, -74.178851). These are not the owner's home or an exact parking space.
Choose closer fixed coordinates in the app for more accurate travel times; no
continuous location access is used. Existing unrelated saved routes are preserved.

Morning checks begin at 6 a.m. for the usual 7 a.m. departure. A fresh route
estimate and first class can suggest leaving earlier, with a configurable
15-minute parking/walking buffer. Return departure is estimated from the last
timed course event plus a configurable 15 minutes. Refresh runs from one hour
before the final class ends until three hours after it, so departure can vary.
When class timing is unavailable, the return window is noon–11:59 p.m. and the
app explicitly says the return time is unknown. Either direction has a manual
check button, including outside these windows; the five-minute cache still applies.

Schedule inference uses today's selected Google calendars only when all sources
are ready and no more than ten minutes old. It recognizes timed course-code
entries lasting 15 minutes–6 hours, excluding all-day/zero-duration deadlines and
explicit online/virtual events. This is a heuristic: review duplicate calendar
entries, campus changes and unmarked remote classes. It does not invent class
end times from Canvas assignment deadlines. Without fresh calendar information,
only the usual morning time and the broad return window are available.

Before planned departures the request uses TomTom `departAt` for that time;
afterwards and on manual checks it uses `now`. Forecasts carry that label and
source retrieval time. Route traffic sections report provider-supplied jams,
roadworks and closures when returned; these do not establish exhaustive incident
coverage. Optional existing area/road-filtered incident queries remain separate.
No road itinerary is assumed and no toll-free preference is inferred.

Traffic → TomTom connection accepts a key through the authenticated API, writes
only server-side mode-0600 `providers.json`, and never returns the key. The user
must confirm their free plan allowances and disable paid overages first. No
account, subscription or paid upgrade is created by Litai. As checked November
19, [TomTom pricing](https://docs.tomtom.com/pricing) lists 20,000 routing and
2,500 traffic-incident-detail requests free monthly. Local hard caps remain
18,000 routing and 2,000 incident calls per month, including manual checks.
These caps cover this app only; shared-key usage elsewhere still counts at
TomTom. Confirm the actual account plan and restrictions before saving the key.
No key or a failed/quota-limited request means a disconnected/error/deferred
state, never an invented travel time. API keys should be entered in the app,
not chat, source code, shell history or Git.

The commute profile is encrypted at rest. Saved route endpoints also exist in
the existing private settings database (mode 0600) and authenticated settings API;
use the documented encrypted backup process and protect the server account.
The new API paths inherit the exact existing Basic auth, Host, Origin and
Funnel rejection checks. No new listener or public ingress is needed.


Configure `tomtom_key`, then save a route in Settings:

- Give it a name and explicit direction. Add a separate return route.
- Enter fixed `[latitude, longitude]` origin and destination coordinates.
- Add road numbers and usual windows in your configured timezone. Days are
  0=Monday through 6=Sunday. Windows must begin/end on the same day; use two
  windows for an overnight commute. Empty windows mean all-day polling.
- An optional `[west,south,east,north]` incident box must be no larger than 0.25
  square degrees. Incidents are filtered to saved road numbers when present.
  Nearby incidents can be included; incomplete road metadata can omit incidents.
- Road names are descriptive/filter fields; they do not force TomTom to route
  along those roads. The provider chooses the current fastest route between the
  endpoints. No GPS, continuous tracking, address lookup or paid geocoding.

The adapter uses current-traffic `calculateRoute` and optional v5
`incidentDetails`. Travel time refreshes independently from incidents. Outside
commute windows, background requests pause and cached timestamps remain visible.
Old data becomes stale rather than being relabeled current. No incidents returned
means no provider matches in the area, not a guarantee that the route is clear.

TomTom's current pricing page lists **20,000 free routing requests/month** and
**2,500 free incident-detail requests/month**, with no upfront credit card for the
free tier. Litai enforces separate UTC calendar-month caps of **18,000 routing**
and **2,000 incident requests**, counting attempts. Traffic defaults to 15 minutes;
incidents never refresh more than every 30 minutes. Two directional routes each
active for a two-hour weekday window consume roughly 400 routing and 200 incident
requests in a 25-workday month at these defaults. All-day/many-route use can reach
the local cap, after which cached/deferred states persist until budget resets.
Do not enable pay-as-you-grow billing; enforce provider-side limits as well.
No keys or routes were configured during this implementation.

## AI and untrusted content

Settings → AI summaries → Local Ollama is explicit opt-in. It reuses Mount
Olympus's private worker configuration, rejects cloud-model suffixes and public
model URLs, and calls only `/api/chat` with a bounded prompt/output and a 20-second
timeout. It does not call the worker power/session endpoints or run a command.
At most three new email summaries per account are generated in one poll;
unchanged summaries are cached. Offline/busy models leave provider previews with
a clear summary-unavailable/pending note. Turning summaries off removes existing
mail caches so a subsequent poll restores ordinary previews.

Email/news text is untrusted data. No command, settings, email-mutation or
network-execution tools are supplied to the model. Prompts explicitly mark the
preview as untrusted; all resulting text is escaped before rendering. Neither
feed content nor model output is parsed as an action. Prompt wording is not the
security boundary: the absence of action tools and enforced server routes is.
There is no external AI implementation to accidentally fall back to.

## Freshness, refresh and retention

Every selected source reports state, last successful update and any safe error.
Failures preserve the successful timestamp/data rather than appearing live.
After twice its refresh interval, successful cached data is marked stale. A
missing key/client or unconfirmed entitlement is disconnected. Provider denial,
rate limiting and reconnect states are separate from no items. The browser
checks snapshots every 30 seconds while visible; it does not poll providers itself.
Manual refresh wakes the scheduler and checks due caches, without bypassing
cache TTL, commute windows or quota ceilings. Settings edits persist in SQLite.

Default retention is seven days, configurable from one to thirty days. Mail
previews older than that source date are filtered and new polls replace the
bounded inbox snapshot. Cache entries not attempted within the retention window
are pruned; expired data is never served even before pruning. SQLite secure-delete
is enabled. Disconnect deletes the account and cached previews transactionally;
in-flight sync cannot recreate a disconnected account. OAuth pending state
expires in ten minutes. Historical quota counters are pruned after roughly
seventy days. Routes/settings remain until edited/removed. Per-browser visit
state stores IDs and hashes, never message text; clear browser site data to reset.

Backups are separate retained copies. Database deletion cannot erase backups,
SSD snapshots, provider copies or a compromised host. Apply the backup retention
policy below and use encrypted disks for stronger at-rest protection.

## Encrypted backup and recovery

From `~/.local/share/homelab-dashboard` on Ubuntu:

```sh
umask 077
mkdir -p "$HOME/litai-backups"
chmod 700 "$HOME/litai-backups"
python3 -m litai.manage backup "$HOME/litai-backups/litai-$(date -u +%Y%m%dT%H%M%SZ).enc"
```

Enter a unique passphrase of at least sixteen characters at the hidden prompts;
store it in your password manager. The command uses SQLite's consistent online
backup API, packages the database **and** matching token key/provider config in
an ephemeral private directory, and writes an authenticated AES-256-GCM archive.
Scrypt derives the archive key with a random salt; the passphrase never appears
in arguments, logs or files. Output files are `0600`; existing backups are not
overwritten. The format caps backup contents at 64 MiB for this small personal
cache. Code and the Mount Olympus login config are not part of this data backup.
Back up that existing dashboard configuration through your normal homelab process.

Keep an encrypted copy off the server, take one before updates and at least
weekly, retain four weekly backups, and remove obsolete copies after reviewing
your retention needs. No scheduled job or external backup upload was created.
The separate encryption key makes an unencrypted database-only backup insufficient
for recovery; the encrypted archive intentionally includes the matching key.

For recovery, obtain approval before stopping/changing the live dashboard, restore
reviewed application code/dependencies, then:

```sh
systemctl --user stop homelab-dashboard
# Choose unused paths; restore refuses to overwrite nonempty data/config directories.
cd "$HOME/.local/share/homelab-dashboard"
python3 -m litai.manage \
  --data "$HOME/.local/share/litai-restored" \
  --config "$HOME/.config/homelab-dashboard/litai-restored" \
  restore "$HOME/litai-backups/CHOSEN-BACKUP.enc" --confirm-service-stopped
```

After authentication succeeds, move the current `~/.local/share/litai` and
`~/.config/homelab-dashboard/litai` aside privately, then rename the two restored
directories to those default paths. Keep both directory modes `0700`, files
`0600`, start the dashboard and verify the source states. If restoring an older
refresh token that the provider has since rotated/revoked, reconnect that account.
Wrong passphrases or tampered archives fail before any destination files are
written. A tested round-trip and tamper-rejection test are in `test_litai.py`.

## Troubleshooting

| Symptom | Action |
|---|---|
| Litai API 401 | Sign in to Mount Olympus. OAuth callbacks still require that login. |
| Address rejected / 400 | Use the configured `.ts.net` HTTPS host or localhost SSH tunnel. Do not use a raw LAN IP or Funnel. |
| API 403 on saving | Use the actual dashboard page; exact Origin and JSON content type are required. |
| Litai unavailable but old dashboard works | Check storage path permissions and imports. Startup fails Litai closed without weakening the existing dashboard. |
| Provider config invalid | Check JSON shape and `0600` permissions, then restart after approval. Values are deliberately omitted from errors. |
| OAuth redirect mismatch | Match scheme, hostname, port and callback path exactly. Use localhost tunnel fallback if `.ts.net` registration is rejected. |
| Invalid state / browser mismatch | Start again in one browser tab. Complete within ten minutes; don't start simultaneous connections in several tabs. |
| Consent requires approval | Ask the school/tenant administrator; do not broaden permissions or bypass policy. |
| Gmail disconnects after a week | Check external Testing-mode token expiry and Workspace policy. Reconnect or complete Google's appropriate verification process. |
| Cannot decrypt mail | Restore the matching `token.key` with mode `0600`; do not generate a replacement over the old key. |
| Stocks disconnected with a key | Confirm personal display rights. The entitlement flag defaults false. |
| Quotes/traffic deferred | Local quota ceiling reached. Wait for UTC budget reset; manual refresh cannot bypass it. Check shared provider usage too. |
| News errors | Check final HTTPS URL, approved host, CA bundle and feed XML. No redirects or private DNS destinations are allowed. |
| No video cards | Configure YouTube key, approved video feed, and wait for embeddable ≤5-minute videos. The source may currently have none. |
| Traffic unchanged | Check commute window/timezone and source timestamp. Route/incident coverage can be partial. |
| AI preview fallback | Private Ollama is unavailable or model missing. Bring up the worker yourself; Litai never wakes it automatically. |

Use `journalctl --user -u homelab-dashboard -n 50 --no-pager` privately for service
startup issues. Litai HTTP paths and raw provider errors are suppressed to avoid
logging OAuth codes, keys and mailbox text. Do not paste credentials or log dumps
into a public issue. The status page reports safe configuration/freshness only.

## Verification record and remaining work

- Existing dashboard tests passed before changes once loopback test sockets were
  permitted. Initial sandbox socket failures were environmental, not test failures.
- Final dashboard suite: **71 tests passed**. JavaScript syntax, Python compilation,
  installer shell syntax and `git diff --check` passed.
- Tests cover read-only provider requests, expired cursor fallback, expired token
  reconnect, settings validation, encrypted tokens/previews, OAuth state/PKCE/
  browser binding/replay, scope rejection, SSRF/DNS pinning/redirect refusal,
  XML entities, short-video permission/duration checks, retention, cache reuse,
  persistent quotas, disconnected/error/stale states, in-flight disconnect races,
  encrypted backup recovery/tampering and inherited login/origin/Funnel checks.
- The real RSS adapter fetched 28 BBC World and 10 NPR World items with certificate
  verification enabled. No email account, stock key, video key or route was used.
- Browser QA verified watchlist save/reload, desktop layout and 390×844 phone
  layout; document width equaled viewport width (no horizontal overflow).
- OAuth and keyed provider contracts were tested with offline fixtures. Actual
  consent, real email sync, licensed quote retrieval, live route/incident values,
  video API metadata/playback and local-model summaries remain unverified until
  the user configures and authorizes those connections.
- The focused release is deployed privately on Mount Olympus. Live checks returned
  authenticated API 200, unauthenticated 401, wrong-host 400 and Funnel 400.
  Initial real reads populated the 9-item Daily Dashboard watchlist and 64 active
  positions across five accounts. A daily rundown contains 60 attributed headlines
  and 16 recent filings, with no provider coverage errors in that initial run.
  Broker data is explicitly marked imported until separate server OAuth consent.
  The native iPhone client compiled successfully for iPhone and Simulator; three
  native core tests and decoding the deployed API passed. Physical installation
  was deferred by the user. Email, traffic, short-video metadata and local AI
  remain disconnected until configured/available.

## Provider documentation checked

Limits and provider policies can change. Recheck your account dashboard before use.

- [Twelve Data individual pricing](https://twelvedata.com/pricing) — Basic limits
  and the internal non-display restriction.
- [Twelve Data quote timestamp note](https://twelvedata.com/news/feb-2025-updates).
- [TomTom current pricing](https://docs.tomtom.com/pricing) — separate monthly
  routing and incident-detail allowances.
- [TomTom Calculate Route](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route).
- [TomTom v5 incident details](https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/traffic-incidents/incident-details).
- [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes).
- [Google web-server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server).
- [Microsoft mail permissions](https://learn.microsoft.com/en-us/graph/permissions-reference#mailread).
- [Microsoft list messages](https://learn.microsoft.com/en-us/graph/api/user-list-messages?view=graph-rest-1.0).
- [Microsoft expired delta cursors](https://learn.microsoft.com/en-us/graph/delta-query-overview).
- [YouTube videos.list](https://developers.google.com/youtube/v3/docs/videos/list).

Connection repair verification on November 18: 91 dashboard tests and four Swift
core tests passed; the signed Release app was installed and launched on the
physical iPhone. Canvas now reports ready with nine favorites, eleven upcoming
assignments and sixteen unsubmitted past-due items at verification time. The
Robinhood localhost consent produced a confirmed server grant; watch quotes and
holdings both refreshed successfully with nine symbols and 64 positions across
five selected accounts. Counts and timestamps will change with later syncs.
A dedicated Google project/client was created with gmail.readonly and the exact
private callback. Google masks issued client secrets; the first credential-file
download did not complete. Gmail remains disconnected until its secret is saved
through the secure setup form and each account consents. No secrets are in Git.

Google setup continuation (November 18): a new one-time client secret was created
and saved through the authenticated Google setup API, without printing it. Both
owned mode-0600 transfer files were deleted. The client now allows both the
private Tailscale callback and http://localhost:8790/api/litai/oauth/gmail/callback
for desktop SSH-tunnel consent. Google test-user access includes the three
owner-specified addresses. All three grants were verified ready: sunnyap08638@gmail.com (43 cached messages), xxsunnypatel@gmail.com (50), and sap288@njit.edu (50), at the check. Counts change with polling.
Only account identity, state, counts and timestamps were inspected, not subjects
or message text. Do not generate another client secret merely because additional
accounts need to sign in. Use the existing configured client for each grant.


### Agenda deployment verification — November 18, 2026

The approved ten-file update was deployed; only `homelab-dashboard` was restarted.
Every deployed file matched its release SHA-256. Code and an online SQLite
backup are protected under
`/home/sunny/.local/state/homelab-dashboard/agenda-rjqdqmx2/backup`
(directory 0700, database 0600). Private HTTPS returned 200, missing login 401,
wrong Origin 403, and a Funnel-marked request 400. Tailscale reports no public
Funnel enabled. Existing Gmail accounts remained ready (all three), Canvas ready
with nine courses, and Robinhood connected with 64 holdings at the check. Today’s
agenda included two Canvas assignments due today. At this initial deployment
check Calendar consent and Gmail read-status upgrades were still pending;
see the completed connection verification below.

The Apple-signed Mount Olympus 1.0(3) package verified successfully using the
Mac trust services. After reconnecting by USB, installation succeeded and the
physical iPhone app inventory verified Mount Olympus version 1.0, build 3
(`com.mountolympus.Litai`). Launch was denied because the phone was locked;
unlock and open Mount Olympus. The existing 6 a.m. Eastern heartbeat includes
sanitized agenda metadata when available; email text is omitted.

### Google connections completed — November 18, 2026

With the owner's explicit terms and permission approvals, Google Calendar API
was enabled in the existing Mount Olympus project. Both private Tailscale and
localhost Calendar callbacks were saved alongside the Gmail callbacks. No new
client secret, billing account, free trial, public ingress or service restart
was needed. All six consent flows completed through the private Tailscale
dashboard, using the existing server-side OAuth client.

Status-only live verification confirmed all three Gmail accounts ready and
`can_mark_read=true`: sunnyap08638@gmail.com, xxsunnypatel@gmail.com and
sap288@njit.edu. Each also has an independent, ready read-only Calendar
connection (two, four and three available calendars respectively). Today's
agenda contained five events and two Canvas deadlines at the check; these
counts change with polling. Selected and primary calendars are followed by
default; adjust them in Settings & status → Calendar connections.

Both read-status switches are enabled. Opening a message in Litai can mark it
read in Gmail. Newly generated successful local AI summaries can also mark
their messages read; summarization itself remains off until selected in
Settings. Polling and provider previews do not mark messages read. Verification
checked grant capabilities and healthy sync without opening a message or
deliberately changing a real message's read status. Gmail's provider grant is
broader than Litai's fixed unread-to-read operation; the earlier permission
disclosure and security tests still apply. The Google application remains in
Testing, so its refresh tokens may require reconnecting after seven days.

### Commute briefing deployment and phone verification — November 22, 2026

After the owner requested the prepared update on the phone, the seven-file
backend/web release was deployed with expected-current and release checksums.
Only `homelab-dashboard` was restarted. Code and an online SQLite backup are in
`/home/sunny/.local/state/homelab-dashboard/commute-d1z6ubbp/backup`
(private directory 0700, database 0600). Both school commute directions are
enabled Monday–Thursday with the usual 07:00 departure and approximate endpoints.
The compact in-app briefing exposes seven independent cards. Gmail and Calendar
(all three accounts each), Canvas, and Robinhood remained ready/connected at
verification. Traffic remains disconnected because no TomTom key is configured.

Live checks returned authenticated 200, unauthenticated 401, wrong Origin 403,
bad Host 400, and Funnel-marked 400; Tailscale public Funnel remains disabled.
The signed Mount Olympus 1.0(4) app installed through the existing wireless
pairing. Physical-iPhone inventory verified version 1.0 / build 4, and launching
the installed app succeeded. No USB connection was needed for this install.
The detailed chat briefing remains paused; use Litai → Today in the app.
