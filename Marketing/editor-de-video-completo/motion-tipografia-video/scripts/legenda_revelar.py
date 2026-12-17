#!/usr/bin/env python3
"""Legenda palavra por palavra que entra borrada e fica nítida, em ASS.

Efeito: cada palavra entra borrada e com opacidade 0; a opacidade sobe enquanto o desfoque cai,
as duas no mesmo \\t do libass (mesmo intervalo e mesma curva). Sem sombra e sem contorno
(\\bord0\\shad0). A linha inteira fica centrada no quadro (\\an5\\pos), mesmo com palavras ainda
invisíveis. O bloco sai com o caminho inverso (opacidade cai e desfoque sobe, mesma curva).

Entrada: palavras.json no tempo do corte, {"words": [{"text", "start", "end"}, ...]}.
Saída: um .ass. Componha por último, depois de todo overlay:
  ffmpeg ... -vf "ass=captions.ass:fontsdir=<pasta da fonte>"

Uso:
  python3 legenda_revelar.py --palavras palavras.json --fonte MinhaFonte.ttf --familia "Minha Fonte" \\
      --ocultar ocultar.json --saida captions.ass
--familia é o nome interno da fonte (veja com fc-scan). Com o Pillow instalado, a largura é medida
com a fonte real; sem ele, é estimada.
"""
import argparse
import json
import math
from pathlib import Path

PONTUACAO_FINAL = tuple(".,;:!?…")


def args():
    ap = argparse.ArgumentParser(description="Legenda palavra por palavra com revelar em desfoque")
    ap.add_argument("--palavras", required=True, type=Path)
    ap.add_argument("--saida", required=True, type=Path)
    ap.add_argument("--fonte", required=True, type=Path, help="arquivo TTF ou OTF que você tem licença para usar")
    ap.add_argument("--familia", required=True, help="nome interno da família da fonte")
    ap.add_argument("--ocultar", type=Path, help="JSON [[de, ate], ...]: palavra que começa na janela sai; bloco termina antes dela")
    ap.add_argument("--tamanho", type=int, default=84, help="corpo da fonte em px (1080x1920)")
    ap.add_argument("--x", type=int, default=540, help="centro da linha em x")
    ap.add_argument("--y", type=int, default=1360, help="centro da linha em y")
    ap.add_argument("--revelar", type=int, default=230, help="duração do revelar de cada palavra, ms")
    ap.add_argument("--blur", type=float, default=10, help="desfoque inicial (\\blur do libass)")
    ap.add_argument("--curva", type=float, default=0.55, help="aceleração do \\t (<1 rápido no começo, 1 linear)")
    ap.add_argument("--peso", choices=("regular", "bold"), default="regular", help="bold pede negrito ao libass; use com o arquivo bold da família")
    ap.add_argument("--antecipar", type=float, default=0.05, help="o revelar começa X s antes do início da palavra")
    ap.add_argument("--saida-ms", type=int, default=130, help="duração da saída do bloco, ms")
    ap.add_argument("--segurar", type=float, default=0.6, help="o bloco fica até X s depois da última palavra, se não houver outro")
    ap.add_argument("--max-palavras", type=int, default=3)
    ap.add_argument("--min-bloco", type=float, default=0.6, help="em fala rápida, passa de --max-palavras até o bloco durar X s (limite: largura)")
    ap.add_argument("--largura-max", type=int, default=820, help="largura máxima da linha, px")
    ap.add_argument("--pausa", type=float, default=0.35, help="pausa que quebra o bloco, s")
    ap.add_argument("--cor", default="FFFFFF", help="RGB hex da letra")
    ap.add_argument("--espaco", type=float, default=-1, help="espaçamento entre letras (Spacing do ASS)")
    return ap.parse_args()


def medidor(fonte, tamanho, espaco):
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(str(fonte), tamanho)
        return (lambda s: f.getlength(s) + espaco * len(s)), "PIL com a fonte"
    except Exception:
        return (lambda s: len(s) * tamanho * 0.56), "estimativa (sem PIL)"


def ts(x):
    cs = int(round(x * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def bgr(rgb):
    return f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&".upper()


def main():
    a = args()
    if not a.fonte.is_file():
        raise SystemExit(f"fonte não existe: {a.fonte}")
    W = [w for w in json.loads(a.palavras.read_text())["words"] if w["text"].strip()]
    janelas = sorted(tuple(j) for j in json.loads(a.ocultar.read_text())) if a.ocultar else []
    dentro = lambda t: any(de <= t < ate for de, ate in janelas)
    largura, metodo = medidor(a.fonte, a.tamanho, a.espaco)

    # 1) blocos: uma linha, até N palavras, quebra em pontuação, pausa, largura e janela oculta
    blocos, cur = [], []
    for w in W:
        if dentro(w["start"]):
            if cur:
                blocos.append(cur); cur = []
            continue
        if cur:
            ant = cur[-1]
            janela_no_meio = any(ant["start"] < de <= w["start"] for de, _ in janelas)
            texto = " ".join(x["text"] for x in cur + [w])
            curto = w["start"] - cur[0]["start"] < a.min_bloco  # fala rápida: junta mais palavras
            if ((len(cur) >= a.max_palavras and not curto) or ant["text"].endswith(PONTUACAO_FINAL)
                    or w["start"] - ant["end"] > a.pausa or largura(texto) > a.largura_max or janela_no_meio):
                blocos.append(cur); cur = []
        cur.append(w)
    if cur:
        blocos.append(cur)

    # 2) tempos: entra no 1º revelar, sai antes do próximo bloco ou da próxima janela oculta
    cor, B, R, X = bgr(a.cor), a.blur, a.revelar, a.saida_ms
    eventos, curtos = [], 0
    for i, bl in enumerate(blocos):
        ini = math.floor((bl[0]["start"] - a.antecipar) * 100) / 100
        fim = bl[-1]["end"] + a.segurar
        if i + 1 < len(blocos):
            fim = min(fim, blocos[i + 1][0]["start"] - a.antecipar)
        fim = min([fim] + [de for de, _ in janelas if de > bl[0]["start"]])
        fim = math.floor(fim * 100) / 100
        dur = round((fim - ini) * 1000)
        # Nunca sobrepõe o bloco seguinte. Fala rápida: o revelar que não cabe até o fim do bloco encurta
        # e a saída encolhe; abaixo de 40 ms de saída o bloco só corta para o próximo.
        partes = []
        for k, w in enumerate(bl):
            s = max(0, round((w["start"] - a.antecipar - ini) * 1000))
            r = max(1, min(R, dur - s))
            curtos += r < R
            partes.append((s, r, w))
        sai = min(X, dur - max(s + r for s, r, _ in partes))
        sai = sai if sai >= 40 else 0
        tags = []
        for s, r, w in partes:
            txt = w["text"].replace("{", "(").replace("}", ")")
            saida = f"\\t({dur - sai},{dur},{1 / a.curva:g},\\alpha&HFF&\\blur{B:g})" if sai else ""
            tags.append(f"{{\\1c{cor}\\alpha&HFF&\\blur{B:g}\\t({s},{s + r},{a.curva:g},\\alpha&H00&\\blur0){saida}}}{txt}")
        partes = tags
        cab = f"{{\\an5\\q2\\bord0\\shad0\\be0\\pos({a.x},{a.y})}}"
        eventos.append(f"Dialogue: 0,{ts(ini)},{ts(fim)},Cap,,0,0,0,,{cab}{' '.join(partes)}")

    negrito = -1 if a.peso == "bold" else 0
    ass = f"""[Script Info]
; legenda_revelar.py
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{a.familia},{a.tamanho},{cor},{cor},&H00000000&,&HFF000000&,{negrito},0,0,0,100,100,{a.espaco:g},0,1,0,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    a.saida.parent.mkdir(parents=True, exist_ok=True)
    a.saida.write_text(ass + "\n".join(eventos) + "\n", encoding="utf-8")
    mais_larga = max((" ".join(x["text"] for x in bl) for bl in blocos), key=largura, default="")
    print(json.dumps({"saida": str(a.saida), "blocos": len(blocos), "palavras": sum(map(len, blocos)),
                      "palavras_ocultas": len(W) - sum(map(len, blocos)), "revelar_encurtado": curtos, "largura": metodo,
                      "linha_mais_larga": [mais_larga, round(largura(mais_larga))],
                      "fontsdir": str(a.fonte.resolve().parent)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
