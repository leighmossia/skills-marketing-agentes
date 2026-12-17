#!/usr/bin/env bash
# Keep machine-specific dependencies outside the skill folder.
set -euo pipefail
source_path=${BASH_SOURCE[0]}
while [[ -L "$source_path" ]]; do
  source_dir=$(cd -- "$(dirname -- "$source_path")" && pwd)
  source_path=$(readlink "$source_path")
  [[ "$source_path" == /* ]] || source_path="$source_dir/$source_path"
done
skill_dir=$(cd -- "$(dirname -- "$source_path")" && pwd)
python_bin=${VIDEO_USE_PYTHON:-${XDG_DATA_HOME:-$HOME/.local/share}/video-use/venv/bin/python}
if [[ ! -x "$python_bin" ]]; then
  printf 'video-use Python runtime missing: %s\n' "$python_bin" >&2
  printf 'Install with UV_PROJECT_ENVIRONMENT=<external-venv> uv sync --frozen --no-dev --no-install-project --python 3.12 --project %q\n' "$skill_dir" >&2
  exit 1
fi
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
if [[ ${1:-} == helpers/* ]]; then
  helper=$1
  shift
  exec "$python_bin" "$skill_dir/$helper" "$@"
fi
exec "$python_bin" "$@"
