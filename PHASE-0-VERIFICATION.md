# Telegram Free Games Hunter Bot — Phase 0 verification (NOT a build)

Checked 2026-12-10 ~20:00 EET (18:00 UTC), before any code was written.
User's instruction stands: think through first, build only when he says "ابدأ".
Bot: @FreeGamesHunterEG_bot · Channel name chosen: صياد الألعاب المجانية | Free Games Hunter
Proposed channel username (unconfirmed): @FreeGamesHunterEG

## 1. Epic — endpoint works, with two traps

URL checked live in the browser (read-only, no sign-in):
`https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions?locale=en-US&country=EG`
- Loaded as JSON, 43,674 chars, 12 elements (`data.Catalog.searchStore.elements`).
- No key needed. Undocumented endpoint — shape can change without notice, so parsing must tolerate missing fields.
- **Trap 1 — prices are USD, not EGP, even with `country=EG`.** EGP pricing for Egypt will need a separate source (ITAD / store page), not this feed alone.
- **Trap 2 — "current price = 0" is NOT enough to call a game 100% OFF.**
  The only current zero-price item at check time was Skull and Bones Deluxe Edition,
  2026-12-10T16:00:00Z → 2026-12-17T16:00:00Z — but its recorded original price in the
  JSON itself was also 0, discount 0. So the feed alone cannot prove it was ever paid.
  The verifier must require original price > 0 AND a real 100% discount
  (`discountSetting.discountPercentage == 0` in Epic's sense = pay 0% of full price),
  plus price-history confirmation, before announcing it as free-to-keep.
- Upcoming placeholder, not a real game: "Mystery Game 2 - Holiday Sale 2026",
  2026-12-17T16:00:00Z → 2026-12-18T16:00:00Z. Do not announce placeholder titles.
- Other 10 elements at check time were ordinary sales / full price (e.g. LISA 55% off,
  TerraScape 70% off, Ghostrunner 2 20% off) — the feed mixes promotions, so the
  free filter must be strict.

## 2. Steam — SteamDB must NOT be scraped

SteamDB FAQ (steamdb.info/faq, checked 2026-12-10): SteamDB offers no API and
explicitly does not allow scraping/crawling — "Please get the information from
Steam itself". So the plan's Steam discovery cannot be a SteamDB scraper.
Use instead, as the main agent already proposed:
- Steam Store API `store.steampowered.com/api/appdetails` for current price/type
  (game vs DLC) — undocumented but public, no key.
- IsThereAnyDeal v2 for price history / was-it-ever-paid (see §4).
- SteamDB's free-games page only as a human reference the user opens himself,
  never as an automated source.
- Free Weekends are not a 100% price discount — exclude them by checking the
  discount itself, not just playability.

## 3. GOG — two endpoints, and price 0 alone is not a giveaway

- Giveaway (limited-time claim-and-keep): `www.gog.com/giveaway/api/get`
  — 404 means no active giveaway. This is the giveaway signal.
- Catalog: `catalog.gog.com/v1/catalog?price=between:0,0` (+ countryCode/currencyCode)
  — but price 0 there includes permanently free / free-to-play titles, NOT giveaways.
  So: giveaway endpoint = discovery, catalog/prices endpoint
  (`api.gog.com/products/{id}/prices?countryCode=EG`) = verification,
  plus price history to prove it was paid before.
- GOG has no official documented free-games feed; both endpoints are the store's
  own internal ones and can change.

## 4. IsThereAnyDeal — free key confirmed, and it solves the Steam history problem

- Register an app at isthereanydeal.com/dev/app → free API key (plain key or
  `ITAD-API-Key` header). Verified-email accounts: 1,000 requests / 5 min.
- Useful v2 endpoints: `/games/lookup/v1` (Steam appid → ITAD id),
  `/games/overview/v2` (batch, up to 200), `/games/prices/v3`,
  `/games/history/v2` (full per-store price history for one game),
  `/games/search/v1`, `/deals/v2` (also has a giveaways listing).
- This is what proves "was paid before, now 100% off" for Steam, and it also
  gives the cross-store `plain id` to link the same game across Steam/Epic/GOG
  for the /search comparison the user asked for.

## 5. Still pending from the user (asked in the bot side chat 2026-12-10 ~19:54 EET, unanswered)

1. Is the channel created, and is its username really @FreeGamesHunterEG?
2. "One free taste game" before forced subscription, or full lock from the first request?
3. Daily digest at 19:00 Cairo — keep, or another time?
4. Token + IsThereAnyDeal key + hosting: only after the build is finished and verified (his decision, already agreed).

## 6. What Phase 0 changes in the plan

- Epic can be the Phase 1 MVP source, but only with the strict verifier above.
- Steam needs ITAD history from day one, not as a later add-on — otherwise the
  bot will mislabel always-free games as offers.
- SteamDB scraping is out; replace with ITAD + Steam Store API.
- GOG giveaway detection is a single cheap endpoint check; the catalog is for
  verification/search, not discovery.
- Region handling: scan on Egypt by default; per-user region checks should be
  live lookups for that game/region, not a full 8-region scan every 10–15 min.
