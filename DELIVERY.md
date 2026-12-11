# Delivery — Telegram Free Games Hunter Bot v1.0.0

Delivered: 2026-12-11. Built after the user's "ابدأ". No token was requested,
no Telegram channel was touched, the bot was never started with a real token.

## Live verification with the owner's token — 2026-12-11 ~16:36 EET (update)

The owner then supplied his admin ID and the bot token (in chat; the token
value is NOT recorded in this file, in MEMORY.md, or in the ZIP — it lives
only in the local `.env`, which is gitignored and excluded from the ZIP).
Verified via Telegram Bot API `getMe`: bot @FreeGamesHunterEG_bot,
first name "صياد الألعاب المجانية | Free Games Hunter".
Verified via `getChat` / `getChatMember`: channel @FreeGamesHunterEG
(CHANNEL_ID -1005944594414), owner @Mostafa_Adel_01 (ID 6828614606) is the
channel creator, and the bot is an administrator with can_post_messages.
`.env` was written locally with BOT_TOKEN, ADMIN_IDS=6828614606,
CHANNEL_ID=-1005944594414, CHANNEL_USERNAME=@FreeGamesHunterEG.

Two real startup bugs were found and fixed in this live check:
1. `dispatcher.py`: the `settings` handler module was shadowed by the
   `settings: Settings` parameter, so `include_router(settings.router)`
   raised `AttributeError` and the bot never started. Fixed by renaming
   the parameter to `cfg`; regression test added (`tests/test_dispatcher.py`).
2. Polling failed in this VM with `SSL WRONG_VERSION_NUMBER`: aiohttp does
   not use env proxies by default and aiogram's proxy path needs
   `aiohttp-socks`. Fixed: `main.py` now passes the env proxy
   (HTTPS_PROXY/HTTP_PROXY) to `AiohttpSession`, and `aiohttp-socks` was
   added to `requirements.txt`. After the fix the bot started and polled
   cleanly for 25 seconds ("Free Games Hunter started — channel
   -1005944594414", stopped only by the test timeout, no traceback).
Tests are now **30 passed** (29 + the new dispatcher regression test).
`health` now reports the configured channel and a present (redacted) token;
ITAD_API_KEY is still MISSING, so Steam history stays disabled by design.

## ITAD corrected to the official spec v2.11.0 — 2026-12-11 ~16:45 EET (update)

The owner pointed at docs.isthereanydeal.com. Read against the docs and
the OpenAPI spec (github.com/IsThereAnyDeal/API, dist/openapi.json). The
first ITAD client guessed several endpoints wrong, so Steam discovery
could never match a real row. Fixed in this update:
- `GET /games/lookup/v1?appid=…` returns `{found, game: {id}}` — the old
  code read `data["id"]`, which never exists.
- `POST /games/prices/v3` with a JSON body list of UUIDs (query: country,
  shops; NO `currency` param). The old code did GET with `?id=a,b&currency=`.
- `POST /games/historylow/v1` / `POST /games/storelow/v2` / `POST
  /games/overview/v2` — all POST with a body list (old code: GET).
- `GET /games/history/v2?id=<uuid>&shops=61` — the old code passed
  `shop="steam"`; shop ids are numbers (Steam 61, GOG 35, documented),
  and the default window is only 3 months, so the history check now
  passes `since=2015-01-01` and reads `deal.regular.amount` as proof
  the game was ever paid for.
- `POST /deals/v2` returns `{nextOffset, hasMore, list: [...]}` (old code
  expected a bare list, so it always got `[]`), with the 100%-off filter
  sent as `filter: {cut: {min: 100, max: 100}}` and `shops: [61]`.
  Deal rows are `{title, type, deal: {shop: {id, name},
  price: {amount}, regular: {amount}, cut, expiry, …}}` — the old
  parser read `deal["shop"]["id"] == "steam"` and `price["old"/"new"]`.
- NEW: `GET /giveaways/v1` (bare list, publish/expiry, games with type)
  is now a second discovery source for Steam + GOG; every giveaway game
  is verified with ITAD prices + history (+ Steam appdetails for Steam)
  before it can be inserted.
- `429` now honours the `Retry-After` header. Epic's ITAD shop id is
  NOT in the docs, so it is never hardcoded — it is resolved at runtime
  from `GET /service/shops/map/v1` by name.
- Also fixed by the new tests: ITAD ISO date strings are parsed to
  datetimes before DB insert (SQLite rejected raw strings).
Tests are now **42 passed** (30 + 9 ITAD contract tests + 3 Steam-scan
integration tests, all with docs-shaped fixtures and mocked HTTP).
No live ITAD call was made — there is still no ITAD key.

## File tree

```
telegram-free-games-bot/
├── PHASE-0-VERIFICATION.md        (kept as-is — binding Phase 0 findings)
├── README.md                      (Arabic, comprehensive)
├── DELIVERY.md                    (this file)
├── requirements.txt               (.env.example, .gitignore, pytest.ini)
├── Dockerfile / docker-compose.yml
├── telegram_free_games_bot/
│   ├── __init__.py  __main__.py  main.py  health.py
│   ├── config/          settings.py  regions.py
│   ├── database/        models.py  db.py  repositories.py
│   ├── services/        http.py  normalizer.py  verifier.py  dedup.py
│   │                    itad.py  epic.py  steam.py  gog.py
│   │                    price_compare.py  wishlist_matcher.py  savings.py
│   │                    notifications.py  scanner.py  alerts.py
│   ├── scheduler/       jobs.py (live interval rescheduling)
│   ├── bot/             dispatcher.py
│   │   ├── handlers/    common.py  offers.py  search.py  deals.py
│   │   │                wishlist.py  settings.py  admin.py  callbacks.py
│   │   ├── keyboards/   common.py  admin.py
│   │   ├── middlewares/ subscription.py  rate_limit.py
│   │   ├── filters/     admin.py
│   │   └── i18n/        __init__.py  locales/ar.json  locales/en.json
│   ├── admin/           __init__.py (re-exports bot/handlers/admin.py)
│   └── utils/           formatting.py  time_utils.py  cache.py  logging_config.py
└── tests/  (conftest + 7 test files + fixtures/epic_sample.json — TEST FIXTURE only)
```

## What was built

- Full modular bot (aiogram 3.x, httpx, SQLAlchemy async SQLite/PostgreSQL-ready,
  APScheduler, Pydantic v2) — all commands in the spec, forced channel
  subscription (free: /start /help /language; teaser OFF by default), offer
  cards with ✅ Claimed, /search with cross-platform comparison, /deals nested
  keyboards (threshold → genre, All first), wishlist (limit 3 default, admin
  unlimited/configurable, per-item threshold), /mysavings + anonymous
  leaderboard, /hurry + 24h/6h/1h expiry alerts (skipped for claimed games),
  per-platform notifications, dedup, broadcast queue (~20 msg/sec), staggered
  scans (Epic 10m / Steam 15m / GOG 15m) with live admin-configurable
  per-platform intervals (minimums Epic 5, Steam 10, GOG 10), admin panel
  (dashboard, users/ban, wishlist limit, source toggles, intervals, rescan,
  broadcast with preview, error log), rate limiting + caching, AR/EN i18n,
  8 regions (EG default), health check CLI, Docker + docker-compose.

## Verification performed in this VM

- `python -m py_compile` on all files: OK.
- `pytest -q`: **29 passed, 0 failed** (verifier incl. Skull-and-Bones trap,
  Mystery placeholder, 55% deal; Epic parser on the test fixture; dedup;
  wishlist thresholds; savings + offer dedup + config limits on real SQLite;
  subscription gate + rate limit; Epic scan integration with mocked HTTP).
  No live network in tests.
- `python -m telegram_free_games_bot.health`: prints config/DB/source status;
  exits 1 with a clear "BOT_TOKEN is missing" state (expected — no token yet).
- `python -m telegram_free_games_bot.main` with no token: raises clear
  `RuntimeError: BOT_TOKEN is missing...` and does not start polling.
- Grep checks: no hardcoded token; no SteamDB scraper code (the only
  "steamdb" string in code is a comment in services/steam.py forbidding
  scraping); no invented game data in production code (only the labelled
  TEST FIXTURE in tests/).

## ITAD key received — 2026-12-11 ~16:54 EET (update)

The owner supplied the ITAD API key (40 hex chars; value NOT recorded
in this file, in MEMORY.md, or in the ZIP — it lives only in the local
`.env`). `health` now reports `itad_key: set`.
Live verification from this VM is BLOCKED by Cloudflare, not by the
code or the key: every call to `api.isthereanydeal.com` (and to
`docs.isthereanydeal.com` via curl) returns `403 Forbidden` with
`Server: cloudflare` and a `CF-RAY` header — "Your request was blocked."
The egress proxy's IP is flagged by Cloudflare. Epic (200), Steam Store
API (200) and GOG giveaway endpoint (404 = no active giveaway, expected)
all answer fine from this VM, so only ITAD is blocked here. The key's
validity can only be proven on the hosting server (or the owner's
machine), on the first real Steam scan there — do NOT conclude the key
is wrong from this VM's 403.
Two more real bugs were fixed while testing the key live:
- httpx choked on this VM's default NO_PROXY (`[::1]` bracketed IPv6
  -> `InvalidURL: Invalid port: ':1]'`) and on the egress proxy's MITM
  CA (certifi does not trust it -> `CERTIFICATE_VERIFY_FAILED`).
  `make_client()` now sanitises NO_PROXY to `localhost,127.0.0.1` and
  uses the system default SSL context (NOT `verify=False`). After the
  fix the client reaches ITAD and gets the real Cloudflare 403 instead
  of a local error, and all 42 tests still pass.
- The wrong `/dev/app` link was corrected to
  `https://isthereanydeal.com/apps/my/` (README + DELIVERY).

## Still needs the user (at the very end only, as agreed)

1. ~~`BOT_TOKEN`~~ — DONE, verified live 2026-12-11 (value not stored here).
2. ~~`ITAD_API_KEY`~~ — DONE, saved to local `.env` 2026-12-11 (value not
   stored here); live proof pending on the hosting server because
   Cloudflare blocks this VM's IP — see the section below.
3. ~~Channel creation / confirmation~~ — DONE: @FreeGamesHunterEG,
   CHANNEL_ID -1005944594414, bot is admin with post permission.
4. ~~Admin Telegram user ID(s)~~ — DONE: 6828614606 (@Mostafa_Adel_01).
5. Hosting decision (VPS / Railway / other) — Docker files are ready.
   Note: this VM's bot ran only as a 25-second polling test; 24/7 running
   needs a host.
6. Three pending answers from the planning chat: teaser "one free game"
   before forced join vs full lock (currently OFF/full lock), and daily
   digest time (currently 19:00 Cairo).

## NOT verified live

- No real token, so no polling, no live posting to the channel, no real
  DM notifications were sent.
- No live Epic/Steam/GOG/ITAD calls were made by the built code in this VM
  (Phase 0 checked the Epic feed and the docs in the browser only).
- Docker image was not built in this VM (Dockerfile/compose provided, not
  executed); PostgreSQL mode was not run (SQLite verified).

---

## LIVE — Railway deployment (2026-12-11 17:43–17:54 EET)

- Railway project `endearing-youth` (df38da73-3bb9-48b2-b817-051665847d99),
  service `free-games-hunter-eg`, from GitHub `StonePigs/free-games-hunter-eg`
  (Dockerfile), EU West Amsterdam. Deployment successful, ACTIVE.
- Public URL: https://free-games-hunter-eg-production.up.railway.app
  — `GET /health` returns `{"ok": true, "service": "free-games-hunter"}`.
- All 10 env vars set in Railway (8 non-secret + BOT_TOKEN + ITAD_API_KEY,
  pasted by the owner himself in the browser; values never in chat/files/repo).
- Logs show a clean start ("Free Games Hunter started — channel
  -1005944594414") and real Telegram updates being polled (bot id 9267141911).
- Trial plan: 30 days or $5.00 credit — the service stops after that unless
  upgraded (needs a card) or moved. Auto-deploy on push is OFF (Railway
  GitHub app not installed) — redeploy manually in Railway after a push.
- `DATABASE_URL` in Railway is the Neon pooled string with the tail changed
  to `?ssl=require` (asyncpg rejects libpq `sslmode`/`channel_binding`).

## v1.0.1 hotfix — /start answered nothing (found live 2026-12-11 17:52)

Root cause: EVERY handler declared `data: dict`. aiogram 3 injects
workflow data **by name** (`settings`, `session_factory`, `cache`,
`scheduler`) and never injects a `data` argument, so every command
raised `TypeError: cmd_start() missing 1 required positional argument:
'data'`. The bot kept polling (aiogram catches handler errors) but
answered nothing. The bug was invisible in tests because no test drove
a real update through the dispatcher.
Fix: all 8 handler files rewritten to named injections; the dead
`data["pending_custom_discount"]` write in deals.py removed (it was
never read anywhere). `normalize_url()` now also translates
`sslmode=require|verify-ca|verify-full` → `ssl=require` and drops
`channel_binding`, so the canonical Neon string works as-is.
Regression test: `tests/test_dispatcher_handlers.py` drives real
/start, /help, /free, /settings, /admin updates + a check_join callback
through the real dispatcher with a stubbed Telegram session and asserts
the bot answers; plus a static check that no handler takes `data`.
Tests: **48 passed** (was 44).
Pending after this fix: push v1.0.1, manual Redeploy in Railway, then the
owner sends /start to the bot as the final live check, and the first real
Steam scan proves the ITAD key live from Railway's IP.

## v1.0.2 hotfix — bare `data` left in 3 handlers (found 2026-12-11 21:38)

v1.0.1 fixed the `data: dict` signatures but left bare
`_ensure_user(message, data)` calls in /subscribe, /unsubscribe and
/status — those crashed live with NameError (undefined `data`) while
the five commands covered by the first regression test passed. The
owner's screenshot proved the pattern: first attempt of a command =
silence, second attempt within the cooldown window = "استنى N ثانية"
(the middleware records the call before the handler runs, so a
crashing handler still arms the cooldown).
Fix: the 3 calls now pass `session_factory`. The regression test now
drives ALL 18 commands through the real dispatcher and asserts one
answer each, plus a static check that the bare name `data` appears
nowhere in handler sources (`.data` attribute access excluded).
Tests: **48 passed**.
Note: /start and /free were already fixed in v1.0.1 yet the owner still
got silence on first attempts — the Railway logs were being checked
for the cause (suspect: an old deployment still polling alongside the
new one, or another live-only failure). See the live-log findings
before the next redeploy.

## v1.0.3 hotfix — session_factory was None everywhere (ROOT CAUSE, found in Railway logs 2026-12-11 21:41)

The Railway logs proved the real cause of the silent /start, /free and
every other command, plus all scheduled scans (58x
`TypeError: 'NoneType' object is not callable` in the deployment
window): main.py did `from .database import init_db, session_factory`
then `sf = session_factory` — but that name is bound at import time
(None) and `init_engine`'s rebinding inside `db.py` never reaches it.
So the dispatcher AND the scheduler both received `None`. The bot
kept polling, the middlewares silently skipped their DB reads
(`if session_factory is not None`), the cooldown replies still worked
(they need no DB), and not a single row was ever written to Neon.
The v1.0.1/v1.0.2 handler fixes were correct but could never work
while the factory itself was None — and the local tests passed because
they used the `get_session_factory()` getter, not main.py's binding.
Fix: `init_db()` now returns `(engine, session_factory)` and main.py
uses the returned factory (`_, sf = await init_db(...)`); the stale
import is removed. Regression tests in `tests/test_main_wiring.py`:
init_db returns a working factory that can query, and main.py must
not import `session_factory` from `.database`.
Tests: **50 passed**.
Note: with the factory fixed, the first scheduled scan (Epic 10m /
Steam+GOG 15m) is also the first live proof of the ITAD key from
Railway's IP.

## v1.1.0 — button menu UI + the Skull and Bones miss (built 2026-12-11 ~22:05)

User feedback after the bot started replying (21:54 EET): (1) everything
is commands — he wants a button menu like the big bots, with forward/back
navigation; (2) /free and /hurry say "No free offers right now" even
though free games exist — he sent a screenshot of Skull and Bones Deluxe
Edition on Epic: -100% / $29.99 Free, ends 12/17/2026.

### Why Skull and Bones was missed (he was right, the bot was wrong)
- The Epic feed returns the weekly free game with originalPrice == 0 AND
  discountPrice == 0. The store page shows -100% / $29.99 Free until
  2026-12-17. Phase 0 concluded "original 0 = trap, must reject" — that
  was a misreading: for vault items the feed simply carries no price.
  The catalog API returns 401 and the store page 403 from this VM, so
  the price cannot come from Epic directly.
- Fix in `services/scanner.py` (`_verify_epic_zero_price`): a 0/0 feed
  item with an active promo is verified against ITAD (search by title,
  Epic shop id resolved at runtime from the shop map, prices + history-low
  proof it was paid). Fallback: the item is in Epic's own free-games vault
  with an ACTIVE promo window — that membership IS the offer; it is
  inserted with original_price 0.0 (shown as "—", never invented).
  `services/epic.py` now tags candidates with `is_vault` /
  `has_active_promo`; `format_price(0)` now renders "—" (it is only used
  for the original-price line). Tests in `tests/test_epic_vault.py`
  (fixture = the real Skull and Bones feed element): ITAD path inserts
  with original 29.99 EGP; no-ITAD path inserts via the vault rule;
  non-vault 0/0 items and "Mystery Game" placeholders are still rejected.
- Second log finding (Railway logs read 22:02 EET): the Epic scan DID run
  (~21:53) and the GOG scan DID run (~21:58) — they only LOOKED dead in
  the logs because `_run_scan` logged "Scan X: N new" only when N > 0.
  Both found 0 under the old verifier. `scheduler/jobs.py` now logs every
  scan result, so a silent scan can never be mistaken for a dead one.
- Steam scan 21:58:41 found **2 new offers** (via ITAD giveaways) and
  they are already in the DB — /free shows them now. Its appdetails batch
  call 400'd for appids 844890,1300710,3896600,4355450 while each appid
  alone returns 200 success=true; `fetch_steam_appdetails` now retries
  per-appid anything the batch misses (`tests/test_steam_appdetails_fallback.py`).
- One more live bug from the same logs: at 21:48:49 one of his /start
  updates died with asyncpg "connection is closed" (Neon suspends compute
  after ~5 min idle, the pool held a dead connection). Fixed with
  `pool_pre_ping=True` in `database/db.py`.
- No ITAD error and no 403 appeared in the Railway logs: the ITAD key
  works from Railway's IP (Steam deals + giveaways + prices + history all
  went through). The key is proven live.

### Button menu UI (the main request)
- The menu buttons now render the real views instead of replying
  "Use the command: /free": `bot/handlers/callbacks.py` `cb_menu`
  dispatches menu:free/hurry/search/deals/wishlist/savings/settings/
  language/region to the same functions the commands use, addressed to
  the menu message — buttons and commands can never drift apart.
- Every submenu has a ⬅️ "القائمة الرئيسية" button (menu:main) that edits
  the message back to the main menu; the settings toggles now edit in
  place instead of spamming new messages.
- 🔍 search button: asks for the name, the next text message IS the query
  (`PENDING_SEARCH` in `search.py`, guarded against the wishlist-add
  pending state). ✏️ custom-% in /deals now actually works: the next
  message IS the % (`PENDING_CUSTOM_DISCOUNT` in `deals.py`), then the
  genre keyboard appears. /start text now points at the buttons first.
- Tests: menu callbacks through the real dispatcher
  (`test_menu_buttons_render_real_views`, `test_menu_search_pending_flow`).
  Tests: **58 passed**.

After this deploy: the next Epic scan (within ~10 min of boot) inserts
Skull and Bones Deluxe Edition; /free then shows it plus the 2 Steam
offers. If he wants it immediately, /admin → manual rescan.

## v1.1.1 — /status leak closed + wishlist duplicate crash (built 2026-12-11 ~22:40)

Two live findings from the owner's own testing, both fixed:

### /status leaked internals to everyone
- `/status` had no admin check: ANY user got user counts, offer counts
  and per-platform scan internals (timestamps, found/new counts). Worse,
  `/help` advertised `/status` to everyone. The owner pasted a normal
  user's /status output proving it (Users: 1, Offers: 3, EPIC/STEAM/GOG
  scan lines) — that same paste also confirms Skull and Bones IS in the
  DB (3 active offers = 2 Steam + 1 Epic).
- Fix: `cmd_status` in `bot/handlers/common.py` now requires
  `settings.admin_ids` and answers `admin_only` otherwise; `cmd_help`
  picks `help_admin` (adds /status + /admin) only for admins, plain
  `help` for everyone else. `/admin` and `/ban` were already gated.
- Test: non-admin /status gets ⛔ and no stats; non-admin /help has no
  /status or /admin line; admin /help has both. The test also exposed
  that the StubSession's getChatMember returned a raw dict (aiogram
  leaves it unparsed, so `member.status` raised and the subscription
  gate treated everyone as a non-member) — the stub now returns a real
  `ChatMemberMember`.

### Duplicate wishlist add crashed
- Adding the same title twice raised IntegrityError/UniqueViolationError
  on `uq_wishlist_user_title` in `cb_threshold` (live 2026-12-11:
  Red Dead Redemption 2) and answered nothing.
- Fix: `cb_threshold` checks for an existing item first and catches
  IntegrityError as a backstop; both answer "already in your wishlist"
  (`wishlist_exists` locale key). Test drives the add twice through the
  real handler functions.

Tests: **60 passed**.

**Live:** deployed 2026-12-11 22:41 EET, Railway deployment `eebaccf4`
(commit `a948755`), /health OK, clean start, no NoneType errors. The
v1.1.0 deployment is REMOVED; only one active deployment.

## v1.2.0 — full channel control, single-message UI, savings fix, language purity (built 2026-12-11 ~23:00)

The owner's brief: channel posts in English and properly ordered, full
admin control over what the bot posts and when, welcome post + channel
description + logo, one-message navigation (settings used to open a new
message), the claim/savings bug, and mixed Arabic/English strings.

### Channel control system (new — admin panel, all live, no restart)
- New DB-backed channel settings (`admin_config`): `channel_lang`
  (default **en** — the owner's explicit choice), `channel_instant_posts`
  (on/off), `channel_digest` (on/off), `digest_time` (HH:MM, default
  19:00). New admin section 📺 Channel settings: language toggle,
  instant-posts toggle, digest toggle, digest time buttons
  (12:00/18:00/19:00/21:00 — reschedules the CronTrigger live via
  `apply_digest_time`), and a test-post button.
- The daily digest was a **log stub** (`digest_job` only logged "wired
  by bot layer") — it never posted anything. Now real: `services/
  digest.py` builds the digest ordered by ending time, soonest first,
  in the channel language, with store links; skipped when disabled or
  when there are no active offers. `build_scheduler` takes an
  `on_digest` callback; `main.py` wires it and aligns the job with the
  DB time at startup.
- Channel posts now use the channel language (were hardcoded Arabic in
  `main.py:on_new_offers`) and respect the instant-posts toggle.

### Savings bug — root cause + fix
- Root cause: Epic vault offers are inserted with original_price 0.0
  (the feed carries no price), so claiming one recorded a claim worth
  0 — "claimed it" showed, /mysavings stayed 0.
- Fix in three layers: (1) `cb_claim` resolves the real price from
  ITAD at claim time and updates the offer row first
  (`services/price_resolve.py` — never invents a price, no match ->
  None); (2) `user_savings` now returns (total, count, unknown) and
  falls back to the offer's CURRENT price for claims recorded at 0
  (LEFT join, so claims survive a removed offer row); /mysavings shows
  an honest note for claims whose price is still unknown instead of
  silently showing 0; (3) admin "💰 Fix prices" button re-resolves all
  zero-price offers via ITAD and backfills their claims — this repairs
  the existing Skull and Bones claim.

### Single-message navigation
- New shared helper `show(message, text, kb, edit=...)` in
  `bot/handlers/common.py`: menu navigation edits the SAME message in
  place; commands still send new messages. Settings, language, region,
  savings, wishlist, deals pickers and search prompt all edit in
  place; language/region pickers return to the Settings view (never to
  /start or a new message); offer lists edit the menu message into a
  header with a Back button, then send the cards below; offer details
  drill in on the same message.
- New `user_lang()` helper: handlers prefer the user's SAVED language
  (from /language) over the Telegram app language — previously most
  handlers ignored /language entirely.

### Language purity
- All user-facing strings moved into the locales (113 keys each, exact
  parity — enforced by `tests/test_locales.py`, which also asserts every
  `t("...")` key used in code exists in both locales, that /help never
  leaks /status, and that no `t()` call passes `lang=` as a keyword —
  that exact TypeError shipped in v1.2.0's first draft in four places
  and was caught by the new test). Commands stay English by design.
- Fixed along the way: `help_admin` listed /status twice (v1.1.1 edit
  artifact); expiry alerts were hardcoded Arabic + "ar" card for every
  user — now per-user language; wishlist DM alerts localized.

### Admin panel v2
- Users: list of recent users with detail view (language, region,
  subscribed, status) + Ban/Unban BUTTONS (was /ban command only, and
  there was no /unban at all — both now exist). Offers: active-offer
  list with one-tap remove (status -> expired). Every admin view has a
  Back button; every admin callback is admin-guarded (previously only
  /admin and /ban checked).

### Channel assets (assets/)
- `logo.png` — gold controller + crosshair + magnifier on dark navy,
  "FREE GAMES HUNTER".
- `welcome-post.md` (English, to pin) and `channel-description.txt`
  are in assets/; the live channel setup (description, welcome post +
  pin, channel photo, bot photo) is done with the bot token via the
  Bot API after this deploy.

Tests: **71 passed**.

## v1.2.1 — the menu was rendering for the BOT, not the user (built 2026-12-11 ~23:30)

The owner reported: he picked English, but savings/settings/wishlist/
deals/search/current-offers all stayed Arabic — and /mysavings showed
0 games / 0 EGP after claiming. Both symptoms had ONE root cause.

### Root cause
In real Telegram, `callback.message.from_user` is the BOT, never the
tapping user. Every menu view read the user id and the language off
that message, so every view rendered for the bot: no saved language
(fell back to Arabic), no UserPref (empty settings), no claims
(0 games, 0 EGP). The v1.2.0 summary had flagged this exact bug as
"must fix before shipping" — it shipped unfixed. The claim itself was
fine (cb_claim always used callback.from_user.id), which is why the
card showed "Claimed" while savings showed 0.

### Fix
- New helper `bot/handlers/common.py:view_user()` — every view takes
  explicit (user_id, lang) when called from a menu callback; commands
  still derive them from their own message. Applied to free, hurry,
  deals, wishlist, savings, settings, language, region.
- Dispatcher tests now build callback messages the way Telegram does
  (from_user = the bot, id 9267141911) and prove the fix: an English
  user with a $24.29 USD claim sees English settings, an English
  language picker, and savings "1 game, 24.29 USD" from the menu.
- New per-currency savings totals: a USD claim and an EGP claim are
  no longer added into one fake "EGP" number (the owner's screenshot
  was a $24.29 Steam DLC). `user_savings` returns
  (totals_by_currency, count, unknown); the view lists one line per
  currency.

### Language purity, continued
- Offer card: the "Free to Keep" line mixed English into the Arabic
  card (the owner's screenshot caught it) — now fully localized, and
  the Arabic "Now" line says مجاني / خصم 100% instead of FREE / % OFF.
- Genre names are translated (أكشن، مغامرات، قصصية…) in cards, deals
  pickers and results. Region picker shows the region name in the
  user's language (name_en already existed, it was just never used).
- /history "was …", deals result lines, wishlist title, and the
  cross-platform comparison (FREE / was / % OFF) are all localized now.

### Offer buttons redesigned
- The old card had TWO buttons ("Get it free" and "Store") pointing
  at the same URL. Now: [🎁 Get it free] + [🔍 Details] [✅ Claimed it].
- Details is now DLC-aware and edits in place: it says plainly whether
  the offer is a full game, a DLC (naming the base game it needs) or a
  bundle. For a DLC it links the base game too — the KNOWN free-offer
  URL when the base game is free in our DB right now (both free, both
  one tap away), otherwise the platform's own search page for the base
  game (a real search URL, never an invented game page). A full game
  instead gets "Same game on other stores" (live ITAD comparison).
  Details has its own [⬅️ Back to offer] button.

### /start menu
- New 📋 Commands button (menu:help) — shows the command list in the
  same message, admin-aware (admins see /status and /admin, others
  don't).

Tests: **75 passed** (71 + 4 new: per-currency savings, menu-user
regression, DLC details base-game link, menu help).
