# Deploy — Free Games Hunter Bot v1.0.0

The bot is a polling bot (aiogram `start_polling` + APScheduler scans
every 10–15 min). It needs a process that **never stops** and a
**persistent disk** for its SQLite DB (`data/bot.db`). Any host that
sleeps idle processes (Render free, PythonAnywhere free, Cloud Run)
will kill it — polling makes only outbound requests, so nothing wakes
it back up.

## Option A — Oracle Cloud Always Free (best: free forever)

A real Linux VM, $0/month forever (within Always Free limits):
2 OCPU / 12 GB ARM (VM.Standard.A1.Flex), 200 GB disk, 10 TB egress.
Needs a card for identity verification only — not charged unless you
upgrade to Pay As You Go.

Caveats, honestly:
- ARM capacity is often "out of capacity" — retry creation, try
  another availability domain in your home region, or fall back to
  the 2× AMD micro VMs (1/8 OCPU, 1 GB each — still enough for this bot).
- Always Free is home-region only; pick the region once at sign-up.
- Oracle may reclaim an Always Free VM idle for 7 days (CPU, network
  and — on ARM — memory all below 20%). This bot is very light, so
  keep backups of `data/bot.db` and check the bot answers once a week.

Steps:
1. Sign up at oracle.com/cloud/free, create an instance:
   image Canonical Ubuntu 24.04, shape Ampere VM.Standard.A1.Flex,
   2 OCPU / 12 GB, add your SSH public key.
2. SSH in and run `bash deploy-vps.sh` from this project
   (installs Docker, copies the project, starts it).
3. On the server, create `.env` with your secrets (BOT_TOKEN,
   ITAD_API_KEY, ADMIN_IDS, CHANNEL_ID) — never commit `.env`.
4. `docker compose up -d --build` then `docker compose logs -f bot`.
5. First Steam scan from this IP also proves the ITAD key, which
   Cloudflare blocks from the build VM.

## Option B — Fly.io Free plan (easiest: deploy in minutes)

Free plan (launched 23 Nov 2026): $5 of usage/month with a card on
file. A shared-cpu-1x 256 MB Machine running 24/7 is ~$2.19/mo, so
this bot fits inside the credit. No card = $1 one-time credit only.
If usage exceeds $5 the org moves to pay-as-you-go automatically.

Steps (see `fly.toml` for the full commands):
1. Install flyctl and `fly auth login`.
2. `fly launch --no-deploy` (app name `free-games-hunter-eg`).
3. `fly volumes create bot_data --size 1 --region fra`
   (SQLite persistence; ~$0.15/mo).
4. `fly secrets set BOT_TOKEN=... ITAD_API_KEY=... ADMIN_IDS=6828614606 CHANNEL_ID=-1005944594414 CHANNEL_USERNAME=@FreeGamesHunterEG`
5. `fly deploy` then `fly logs`.

## Option D — NO CARD AT ALL: Render free + UptimeRobot + Neon (recommended if you have no card)

If you have no bank card, Oracle and Fly.io are out (both need a
card for verification). This combination is $0 with no card anywhere:

- **Render free web service** — 750 instance hours/month, enough
  for one service 24/7. No card to sign up. Catch: it spins down
  after 15 min without inbound traffic, and its disk is ephemeral
  (SQLite would be lost on restart).
- **UptimeRobot free** — 50 monitors, 5-min checks, no card
  required. One monitor pinging the bot's `/health` endpoint counts
  as inbound traffic and keeps Render awake.
- **Neon Postgres free** — 1 GB per project, 100 CU-hours/month,
  no time limit, no credit card required. The bot already supports
  `DATABASE_URL`, so its data (users, wishlist, savings, dedup)
  survives restarts. Compute scales to zero after 5 min idle and
  wakes on the next query — the first scan after a quiet spell is
  a few seconds slower, that is all.

Steps (about 15 minutes, all free accounts with email only):
1. Push this project to a GitHub repo (upload the ZIP contents via
   github.com/new — no git needed), OR use the `render.yaml` in
   this repo as a Blueprint.
2. Render (render.com) -> New -> Blueprint -> pick the repo.
   In the dashboard Environment tab set `BOT_TOKEN` and
   `ITAD_API_KEY` (never in git). If you use Neon, set
   `DATABASE_URL` to the Neon connection string.
3. Neon (neon.tech) -> New Project -> copy the connection string
   (pooled, `sslmode=require`) into Render's `DATABASE_URL`.
4. UptimeRobot (uptimerobot.com) -> Add Monitor -> HTTP(s) ->
   URL `https://<your-service>.onrender.com/health`, interval 5 min.
5. Watch Render Logs: the bot polls, the first scan runs, and the
   `/health` endpoint answers. Then test `/start` in Telegram.

Watch-outs: if Neon ever suspends compute for the month (CU-hours
out), the bot's DB calls fail — check the logs the first week.
If you get a card later, move to Oracle (Option A) and delete the
Render service; the same `docker-compose.yml` runs unchanged.

## Option C — Railway Free ($5/mo usage)

$5 of usage a month; a small bot stays awake because polling is
outbound traffic. No card needed to start (trial $5 for 30 days in
some accounts). No "always restart" policy, so watch it the first
week. Deploy from the Dockerfile, set the same env vars in the
dashboard, add a volume for `./data`.

## NOT recommended for this bot

- **Render free:** web service spins down after 15 min without
  inbound traffic; background workers (the type a polling bot needs)
  have no free instances. Webhook-only, and the free DB expires.
- **PythonAnywhere free:** no always-on tasks, web app expires after
  1 month, outbound only to allowlisted sites.
- **Google Cloud Run / Vercel / Cloudflare Workers:** scale to zero
  between requests — webhook only, not polling.
- **Random free bot hosts (no card, no renewal):** they exist, but
  putting your bot token + ITAD key on an unknown small provider is
  a trust risk. Not recommended for a bot holding your secrets.

## Tonight, on your own Windows PC (stopgap, no signup at all)

If you want the bot running tonight while the hosting decision is
pending: `FreeGamesHunter-Windows-Run.zip` (separate download) has
the bot + a ready `.env` + `run.bat`. Steps: install Python 3.12
from python.org (tick "Add python.exe to PATH"), unzip, double-click
`run.bat`. First run installs the dependencies (a few minutes), then
the bot polls. Keep the window open and the PC on; closing the
window stops the bot. WARNING: that ZIP contains your real bot token
and ITAD key — never share the ZIP or its `.env` with anyone; delete
the ZIP after unzipping, and if it ever leaks, revoke the token in
BotFather (`/revoke`) and make a new ITAD key.

## If you pay a little later

A $5/mo VPS (Hetzner, DigitalOcean, Linode) or Render Starter
($7/mo background worker) removes every free-tier caveat above.
The same `docker-compose.yml` runs unchanged on any of them.
