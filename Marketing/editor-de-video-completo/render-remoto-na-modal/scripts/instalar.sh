#!/usr/bin/env bash
# Cria o ambiente Python do cliente da Modal, fora da pasta da skill. Usa o uv, se houver, ou o venv do Python.
set -euo pipefail
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
V="${RENDER_VENV:-$HOME/.local/share/render-remoto/venv}"
if command -v uv >/dev/null; then
  uv venv --quiet --allow-existing --python "${PYTHON:-3.12}" "$V"
  uv pip install --quiet --python "$V/bin/python" -r "$D/requirements.txt"
else
  "${PYTHON:-python3}" -m venv "$V"   # no Debian e no Ubuntu, pode faltar o pacote python3-venv
  "$V/bin/python" -m pip install --quiet --disable-pip-version-check -r "$D/requirements.txt"
fi
"$V/bin/python" -c 'import sys; sys.exit("Use Python 3.11 ou mais novo: PYTHON=<executável> bash scripts/instalar.sh" if sys.version_info < (3, 11) else 0)'
"$V/bin/modal" --version
echo "Pronto: $V"
