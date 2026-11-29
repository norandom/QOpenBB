#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec docker compose --env-file .env.setup --env-file .env --env-file deploy/setup/defaults.env \
    -f compose.yaml -f deploy/setup/compose.full.yaml \
    start --wait --wait-timeout 240
