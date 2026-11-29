#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
compose=(docker compose --env-file .env.setup --env-file .env --env-file deploy/setup/defaults.env
    -f compose.yaml -f deploy/setup/compose.full.yaml)
"${compose[@]}" up -d --no-recreate --no-build --pull never --wait --wait-timeout 240
url=$("${compose[@]}" exec -T workspace printenv PUBLIC_URL)
binding=$("${compose[@]}" port workspace 3000)
printf '\nOpen QOpenBB at %s\nPublished host address: %s\n' "$url" "$binding"
if [[ -t 1 ]]; then
    printf 'Initial administrator login\n'
    "${compose[@]}" exec -T workspace credentials | sed -e '/^[[:space:]]*URL:/d' -e 's/^[[:space:]]*Admin:/ Email:/'
else
    printf 'To display the initial administrator login, run bash scripts/start.sh in a terminal.\n'
fi
