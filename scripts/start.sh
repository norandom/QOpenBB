#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
compose=(docker compose --env-file .env.setup --env-file .env --env-file deploy/setup/defaults.env
    -f compose.yaml -f deploy/setup/compose.full.yaml)
"${compose[@]}" up -d --no-recreate --no-build --pull never --wait --wait-timeout 240
url=$("${compose[@]}" exec -T workspace printenv PUBLIC_URL)
binding=$("${compose[@]}" port workspace 3000)
printf '\nOpen QOpenBB at %s\nPublished host address: %s\n' "$url" "$binding"
