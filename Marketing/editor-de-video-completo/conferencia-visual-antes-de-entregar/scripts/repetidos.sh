#!/usr/bin/env bash
# Porcentagem de quadros repetidos de um vídeo (ou de um trecho). Só lê.
# Uso: repetidos.sh video.mp4 [inicio_s fim_s]
set -euo pipefail
v=${1:?uso: repetidos.sh video.mp4 [inicio_s fim_s]}
rng=()
if [ $# -ge 3 ]; then rng=(-ss "$2" -to "$3"); fi
contar() {
  ffmpeg -nostdin -v info "${rng[@]}" -i "$v" -an -vf "$1" -f null - 2>&1 \
    | grep -oE 'frame= *[0-9]+' | tail -1 | grep -oE '[0-9]+'
}
total=$(contar null)
mantidos=$(contar mpdecimate)
fps=$(ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate,avg_frame_rate -of csv=p=0 "$v")
python3 -I - "$v" "$total" "$mantidos" "$fps" "${2:-}" "${3:-}" <<'PY'
import sys
v, total, mantidos, fps, a, b = sys.argv[1:7]
total, mantidos = int(total), int(mantidos)
rep = total - mantidos
pct = 100 * rep / total if total else 0
trecho = f" trecho={a}-{b}s" if a else ""
print(f"{v}{trecho} quadros={total} repetidos={rep} ({pct:.1f}%) r_frame_rate,avg_frame_rate={fps}")
PY
