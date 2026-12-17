#!/usr/bin/env bash
# Render na Modal com teto de gasto. Uso: render.sh --help
set -euo pipefail
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$D/comum.sh"
exec nice -n 15 "$V/bin/python" -u "$D/render.py" "$@"
