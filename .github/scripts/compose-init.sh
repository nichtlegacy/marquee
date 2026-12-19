#!/bin/sh
# The Docker daemon must see the same bind mount paths as this checkout.
set -eu
work=$(mktemp -d)
cp compose.yaml config.example.yml "$work/"
cd "$work"
export COMPOSE_PROJECT_NAME="marquee-ci-$$"
trap 'rm -rf "$work"' EXIT
mkdir config data secrets
chmod 700 secrets
printf '%s' dummy > secrets/plex_token
printf '%s' dummy > secrets/tmdb_read_token
printf '%s' 'https://discord.com/api/webhooks/1/dummy' > secrets/discord_webhook_url
cat > compose.override.yaml <<YAML
services:
  marquee:
    image: "$1"
    network_mode: none
    user: "$(id -u):$(id -g)"
YAML
docker compose run --rm --no-deps --pull never marquee init
cmp config.example.yml config/config.yml
docker compose run --rm --no-deps --pull never marquee doctor --offline
