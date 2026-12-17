# Carregado por render.sh e modal.sh. Acha o ambiente e as chaves sem imprimir nem gravar.
# Chaves, nesta ordem: variáveis MODAL_TOKEN_ID e MODAL_TOKEN_SECRET; arquivos com esses nomes na pasta
# RENDER_CHAVES_DIR; o login guardado por "modal.sh token new" (~/.modal.toml).
V="${RENDER_VENV:-$HOME/.local/share/render-remoto/venv}"
[ -x "$V/bin/python" ] || { echo "Falta instalar: rode scripts/instalar.sh" >&2; exit 1; }
if [ -z "${MODAL_TOKEN_ID:-}" ] && [ -n "${RENDER_CHAVES_DIR:-}" ]; then
  MODAL_TOKEN_ID="$(cat "$RENDER_CHAVES_DIR/MODAL_TOKEN_ID")"
  MODAL_TOKEN_SECRET="$(cat "$RENDER_CHAVES_DIR/MODAL_TOKEN_SECRET")"
  export MODAL_TOKEN_ID MODAL_TOKEN_SECRET
fi
export PYTHONDONTWRITEBYTECODE=1
