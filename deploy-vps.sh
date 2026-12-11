#!/usr/bin/env bash
# Deploy Free Games Hunter Bot on an Ubuntu 24.04 VPS (e.g. Oracle
# Always Free). Run from the project directory, as a user with sudo.
# It installs Docker, then starts the bot with docker compose.
# You must create .env first (BOT_TOKEN, ITAD_API_KEY, ADMIN_IDS,
# CHANNEL_ID, CHANNEL_USERNAME) — never commit it.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "ERROR: .env is missing. Create it first (see .env.example)." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker..."
  sudo apt-get update -qq
  sudo apt-get install -y -qq ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -qq
  sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
  sudo usermod -aG docker "$USER" || true
  echo "Docker installed. If 'docker compose' says permission denied, log out and back in, then re-run this script."
fi

echo "Building and starting the bot..."
docker compose up -d --build
sleep 5
docker compose ps
docker compose logs --tail=30 bot
echo
echo "Bot should now be polling. Check it answers /start in Telegram."
echo "Useful: docker compose logs -f bot | docker compose down | docker compose up -d"
