#!/usr/bin/env bash
# Runs a command against the live database (NEON_DATABASE_URL in .env) instead of the one on this laptop.
#   scripts/on-neon.sh uv run alembic upgrade head
#   scripts/on-neon.sh uv run python -m twiggy.db.seed
set -euo pipefail
cd "$(dirname "$0")/.."
url=$(sed -n 's/^NEON_DATABASE_URL=//p' .env | tail -1 | tr -d "\"'\r")
[ -n "$url" ] || { echo "Add NEON_DATABASE_URL to .env first." >&2; exit 1; }
[ $# -gt 0 ] || { echo "Usage: scripts/on-neon.sh <command>" >&2; exit 1; }
echo "Using the LIVE database on Neon." >&2
DATABASE_URL="$url" exec "$@"
