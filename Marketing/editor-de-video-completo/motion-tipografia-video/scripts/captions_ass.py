#!/usr/bin/env python3
"""Legenda dinâmica palavra por palavra em ASS, com a fonte e as cores da identidade do cliente.

Uso:
    python3 captions_ass.py --palavras palavras.json --identidade identidade.json --saida captions.ass
                            [--janelas <nome>_windows.json] [--chaves REGEX] [--substituicoes subs.json]
                            [--largura-max 900]

palavras.json: {"words": [{"text", "start", "end"}, ...]} em segundos, no TEMPO DO CORTE FINAL
(não do bruto). --janelas apaga a legenda nas cenas em que o texto animado já mostra as mesmas
palavras. --chaves é uma expressão regular das palavras que ganham a cor de acento.
--substituicoes é um JSON {"texto do ASR": "texto certo"} para corrigir erros de reconhecimento.
Identidade: bloco "caption" (font_name, font_file, size, weight, x, y); ver references/formato.md.
"""
import argparse
import json
import re
import sys
from pathlib import Path


def ass_cor(hexa):
    h = hexa.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def medidor(ident, base):
    """Largura do texto em pixels: PIL com a fonte real, ou estimativa por caractere."""
    cap = ident["caption"]
    tam = cap.get("size", 74)
    try:
        from PIL import ImageFont
        f = Path(cap["font_file"])
        f = f if f.is_absolute() else base / f
        fonte = ImageFont.truetype(str(f), tam)
        try:
            fonte.set_variation_by_axes([cap.get("weight", 800)])
        except Exception:
            pass
        return lambda texto: fonte.getlength(texto), "PIL"
    except Exception:
        return lambda texto: len(texto) * tam * 0.58, "estimativa"


def ts(t):
    t = max(0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def main():
    ap = argparse.ArgumentParser(description="Legenda ASS palavra por palavra")
    ap.add_argument("--palavras", required=True, type=Path)
    ap.add_argument("--identidade", required=True, type=Path)
    ap.add_argument("--saida", required=True, type=Path)
    ap.add_argument("--janelas", type=Path)
    ap.add_argument("--chaves")
    ap.add_argument("--substituicoes", type=Path)
    ap.add_argument("--largura-max", type=int, default=900)
    a = ap.parse_args()

    ident = json.loads(a.identidade.read_text(encoding="utf-8"))
    cap = ident.get("caption")
    if not cap or not cap.get("font_name"):
        sys.exit("identidade.caption.font_name é obrigatório (ver references/formato.md)")
    larg, como = medidor(ident, a.identidade.resolve().parent)
    subs = json.loads(a.substituicoes.read_text(encoding="utf-8")) if a.substituicoes else {}
    chaves = re.compile(a.chaves) if a.chaves else None
    esconder = json.loads(a.janelas.read_text())["hide"] if a.janelas else []
    palavras = [dict(w, text=subs.get(w["text"], w["text"])) for w in json.loads(a.palavras.read_text(encoding="utf-8"))["words"]
                if str(w.get("text", "")).strip()]

    branco = ass_cor(cap.get("color") or ident["palette"]["w"])
    acento = ass_cor(cap.get("accent") or ident["palette"]["l"])
    contorno = ass_cor(cap.get("outline") or ident["palette"]["o"])
    peso = cap.get("weight", 800)
    tam = cap.get("size", 74)
    X, Y = cap.get("x", 540), cap.get("y", 1540)

    blocos, atual = [], []
    for k, w in enumerate(palavras):
        atual.append(w)
        prox = palavras[k + 1] if k + 1 < len(palavras) else None
        texto = " ".join(x["text"] for x in atual)
        quebra = (prox is None or w["text"][-1] in ",.?!" or (prox["start"] - w["end"]) >= 0.3
                  or len(atual) >= 3 or larg(texto + " " + prox["text"]) > a.largura_max)
        if quebra:
            blocos.append(atual)
            atual = []
    blocos = [c for c in blocos if not any(c[0]["start"] - 0.05 < fim and c[-1]["end"] + 0.6 > ini for ini, fim in esconder)]

    eventos = []
    for n, c in enumerate(blocos):
        s0 = c[0]["start"] - 0.05
        prox_ini = blocos[n + 1][0]["start"] if n + 1 < len(blocos) else None
        ultimo = c[-1]
        te = ultimo["end"] + 0.5 if prox_ini is None else min(ultimo["end"] + 0.5, prox_ini - 0.08)
        te = max(te, ultimo["start"] + 0.25)
        xd = 0.4 if prox_ini is None or prox_ini - te >= 0.4 else max(0.2, prox_ini + 0.12 - te)
        entrada, saida = [], []
        for k, w in enumerate(c):
            rel = int((w["start"] - s0) * 1000)
            cor = acento if chaves and chaves.match(w["text"]) else branco
            txt = w["text"].replace("{", "(").replace("}", ")")
            entrada.append(f"{{\\1c{cor}\\alpha&HFF&\\fscy70\\blur7\\t({rel},{rel + 230},0.55,\\alpha&H00&\\fscy100\\blur0)}}{txt}")
            dur = int(xd * 1000)
            d = int(min(k * 67, dur * 0.3))
            saida.append(f"{{\\1c{cor}\\t({d},{dur},1.6,\\blur14\\fscx95\\fscy95)\\t({d + int((dur - d) * 0.45)},{dur},1.6,\\alpha&HFF&)}}{txt}")
        base = f"{{\\b{peso}\\an5\\q2\\bord3\\3c{contorno}\\3a&H70&\\shad0"
        eventos.append(f"Dialogue: 0,{ts(s0)},{ts(te)},Cap,,0,0,0,,{base}\\move({X},{Y + 30},{X},{Y},0,260)}}" + " ".join(entrada))
        eventos.append(f"Dialogue: 0,{ts(te)},{ts(te + xd)},Cap,,0,0,0,,{base}\\move({X},{Y},{X},{Y - 44},0,{int(xd * 1000)})}}" + " ".join(saida))

    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{cap['font_name']},{tam},{branco},{branco},{contorno},{contorno},0,0,0,0,100,100,-1,0,1,3,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    a.saida.write_text(cab + "\n".join(eventos) + "\n", encoding="utf-8")
    maior = max((larg(" ".join(x["text"] for x in c)) for c in blocos), default=0)
    print(f"legenda: {len(blocos)} blocos, largura máxima {int(maior)} px (medida por {como}) -> {a.saida}")


if __name__ == "__main__":
    main()
