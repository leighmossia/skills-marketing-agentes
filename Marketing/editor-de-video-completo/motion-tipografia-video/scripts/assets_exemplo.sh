#!/bin/bash
# Gera arquivos de marca de EXEMPLO (neutros) para testar a cadeia, sem depender de nenhuma identidade real.
# Uso: bash assets_exemplo.sh <pasta de saída>
# Cria: bg_dark.png bg_light.png marker.png underline_dark.png underline_light.png circle_dark.png circle_light.png
# Em um cliente real esses arquivos vêm da identidade visual dele (fundos com textura, marcas à mão).
set -euo pipefail
D="${1:?uso: assets_exemplo.sh <pasta de saída>}"; mkdir -p "$D"
f() { ffmpeg -v error -y "$@"; }
f -f lavfi -i "color=c=0x14161a:s=540x960,noise=alls=10:allf=t+u" -frames:v 1 "$D/bg_dark.png"
f -f lavfi -i "color=c=0xece8df:s=540x960,noise=alls=8:allf=t+u" -frames:v 1 "$D/bg_light.png"
f -f lavfi -i "color=c=black@0.0:s=400x120,format=rgba,drawbox=x=0:y=22:w=400:h=76:color=0xffd23f@0.9:t=fill:replace=1" -frames:v 1 "$D/marker.png"
f -f lavfi -i "color=c=black@0.0:s=400x60,format=rgba,drawbox=x=0:y=22:w=400:h=14:color=0xffd23f@1:t=fill:replace=1" -frames:v 1 "$D/underline_dark.png"
f -f lavfi -i "color=c=black@0.0:s=400x60,format=rgba,drawbox=x=0:y=22:w=400:h=14:color=0x15171a@1:t=fill:replace=1" -frames:v 1 "$D/underline_light.png"
ring() { f -f lavfi -i "color=c=black@0.0:s=400x200,format=rgba,geq=r=$2:g=$3:b=$4:a='if(between(hypot((X-200)/200,(Y-100)/100),0.9,1.0),255,0)'" -frames:v 1 "$D/$1"; }
ring circle_dark.png 255 210 63
ring circle_light.png 21 23 26
ls "$D"
