#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
compose=(docker compose --env-file .env.setup --env-file .env --env-file deploy/setup/defaults.env
    -f compose.yaml -f deploy/setup/compose.full.yaml)
"${compose[@]}" up -d --no-deps --force-recreate --no-build --pull never --wait --wait-timeout 240 workspace
"${compose[@]}" exec -T workspace python /opt/qopenbb-setup/provision.py --migrate-origin-only
