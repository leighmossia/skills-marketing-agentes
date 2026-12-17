#!/usr/bin/env bash
# Roda o cliente da Modal no mesmo ambiente. Ex.: modal.sh token new | app list | app stop ID --yes
set -euo pipefail
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$D/comum.sh"
exec "$V/bin/modal" "$@"
