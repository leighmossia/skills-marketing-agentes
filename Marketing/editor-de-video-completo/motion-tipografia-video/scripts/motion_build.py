#!/usr/bin/env python3
"""Gera as composições HyperFrames de um vídeo a partir de um spec de cenas e da identidade do cliente.

Uso:
    python3 motion_build.py --spec spec.json --identidade identidade.json --saida <pasta> --nome reel1
                            [--assets <pasta dos arquivos de marca>] [--gsap <gsap.min.js>] [--cauda 1.3]

Saída em <saida>:
    <nome>_front/        composição da camada da frente (cartelas, texto, marcas)
    <nome>_back/         camada de trás (só existe se alguma palavra usa "layer": "back")
    <nome>_windows.json  janelas em que a legenda some ("hide") e em que a pessoa recortada
                         passa por cima da camada de trás ("depth")
    <nome>_spec.json     spec depois do ajuste de tempos de cena, para conferência

Formato do spec e da identidade: references/formato.md. Depois, renderize com render_overlays.py.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CHAVES_PALETA = ("w", "l", "o", "s")
BASE_CSS = """*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent}
#root{position:relative;width:1080px;height:1920px;overflow:hidden}
.scene{position:absolute;inset:0}
.bg{position:absolute;inset:-40px;background-size:cover;background-position:center}
.line{position:absolute;line-height:0.92;white-space:nowrap}
.w{display:inline-block;position:relative;will-change:transform,filter,opacity}
.shadow{text-shadow:0 3px 22px rgba(0,0,0,.55),0 1px 3px rgba(0,0,0,.5)}
.mark{position:absolute;height:auto;transform-origin:left center}
.deco{position:absolute;z-index:-1;pointer-events:none;max-width:none}
.d-mk{left:-7%;width:114%;top:16%;height:80%}
.d-ul{left:-4%;width:108%;top:86%;height:26%}
.d-ci{left:-20%;width:140%;top:-26%;height:156%}
"""


def ler_json(caminho):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"não consegui ler {caminho}: {e}")


def achar_gsap(informado):
    if informado:
        p = Path(informado)
        if p.is_file():
            return p
        sys.exit(f"--gsap não existe: {informado}")
    raizes = [os.environ["HYPERFRAMES_DIR"]] if os.environ.get("HYPERFRAMES_DIR") else []
    raizes += ["node_modules/hyperframes"]
    npm = shutil.which("npm")
    if npm:
        raiz = subprocess.run([npm, "root", "-g"], capture_output=True, text=True).stdout.strip()
        raizes += [raiz + "/hyperframes"] if raiz else []
    padroes = ("dist/vendor/npm/gsap@*/dist/gsap.min.js", "node_modules/gsap/dist/gsap.min.js")
    achados = [f for r in raizes for pad in padroes for f in sorted(glob.glob(f"{r}/{pad}"))]
    if not achados:
        sys.exit("não achei o gsap.min.js do HyperFrames; defina HYPERFRAMES_DIR (pasta do pacote hyperframes) ou passe --gsap <gsap.min.js>")
    return Path(achados[0])


def validar(spec, ident, assets):
    erros, avisos = [], []
    pal = ident.get("palette") or {}
    for k in CHAVES_PALETA:
        if not str(pal.get(k, "")).startswith("#"):
            erros.append(f"identidade.palette.{k} deve ser uma cor #RRGGBB")
    fontes = ident.get("fonts") or {}
    if not (fontes.get("main") or {}).get("family") or not (fontes.get("main") or {}).get("file"):
        erros.append("identidade.fonts.main precisa de family e file")
    usa_mono = any(it.get("mono") for sc in spec.get("scenes", []) for it in sc.get("items", []))
    if usa_mono and not (fontes.get("mono") or {}).get("family"):
        erros.append("o spec usa mono=true, mas identidade.fonts.mono não existe")
    marcas = ident.get("marks") or {}
    cartelas = ident.get("cards") or {}
    dur = spec.get("duration")
    if not isinstance(dur, (int, float)) or dur <= 0:
        erros.append("spec.duration deve ser um número de segundos maior que 0")
        dur = 1e9
    for n, sc in enumerate(spec.get("scenes", [])):
        r = f"cena {n}"
        if not isinstance(sc.get("start"), (int, float)) or not isinstance(sc.get("end"), (int, float)) or sc["end"] <= sc["start"]:
            erros.append(f"{r}: start e end devem ser números com end > start")
        if sc.get("card") not in (None, "dark", "light"):
            erros.append(f"{r}: card deve ser 'dark', 'light' ou ausente")
        if sc.get("card") and not cartelas.get(sc["card"]):
            erros.append(f"{r}: usa card '{sc['card']}', mas identidade.cards.{sc['card']} não existe")
        for m, it in enumerate(sc.get("items", [])):
            q = f"{r}, item {m}"
            if it.get("layer", "front") not in ("front", "back"):
                erros.append(f"{q}: layer deve ser 'front' ou 'back'")
            at = it.get("at")
            instantes = at if isinstance(at, list) else [at]
            if not instantes or not all(isinstance(a, (int, float)) and 0 <= a <= dur for a in instantes):
                erros.append(f"{q}: 'at' deve ser um instante (ou lista) entre 0 e {dur}")
            if it.get("t") == "w":
                if not it.get("text") or not all(isinstance(it.get(k), (int, float)) for k in ("x", "y", "size")):
                    erros.append(f"{q}: texto precisa de text, x, y e size")
                if it.get("col", "w") not in CHAVES_PALETA:
                    erros.append(f"{q}: col deve ser uma de {CHAVES_PALETA}")
                if it.get("al", "l") not in ("l", "r", "c"):
                    erros.append(f"{q}: al deve ser 'l', 'r' ou 'c'")
                for sinal, chave in (("~", "marker"), ("_", "underline_dark"), ("°", "circle_dark")):
                    if any(w.startswith(sinal) for w in it.get("text", "").split()) and not marcas.get(chave):
                        avisos.append(f"{q}: usa '{sinal}', mas identidade.marks.{chave} não existe; a marca não será desenhada")
            elif it.get("t") == "img":
                if not it.get("src") or not (assets / it["src"]).is_file():
                    erros.append(f"{q}: imagem {it.get('src')!r} não existe em {assets}")
            else:
                erros.append(f"{q}: t deve ser 'w' (texto) ou 'img' (marca desenhada)")
    return erros, avisos


def ajustar_cenas(dur, cenas, cauda):
    """Garante que cada cena dure até a última palavra aparecer mais `cauda` s, sem invadir a próxima."""
    for i, sc in enumerate(cenas):
        ultimo = sc["start"]
        for it in sc["items"]:
            at = it["at"]
            n = len(it["text"].split()) if it["t"] == "w" else 1
            instantes = at if isinstance(at, list) else [at + 0.1 * k for k in range(n)]
            it["at"] = [max(a, sc["start"]) for a in at] if isinstance(at, list) else max(at, sc["start"])
            ultimo = max(ultimo, max(instantes))
        if sc.get("hold"):
            sc["end"] = dur
            continue
        quer = max(sc["end"], ultimo + cauda)
        if i + 1 < len(cenas):
            quer = min(quer, cenas[i + 1]["start"] + 0.5)
            cenas[i + 1]["start"] = round(max(cenas[i + 1]["start"], quer), 3)
        sc["end"] = round(quer, 3)
    return cenas


def leitura(spec, minimo=0.5):
    """Lettering só sai depois de ficar nítido e parado por `minimo` s.
    Mede, por cena, do fim da entrada da última palavra até o começo da saída (tempos do engine.js)."""
    F = 1 / 30
    ent = (spec.get("entrada_q") or 24) * F
    sai = (spec.get("saida_q") or 14) * F
    avisos = []
    for i, sc in enumerate(spec["scenes"], 1):
        if sc.get("hold"):
            continue
        nitido = []
        for it in sc["items"]:
            if it["t"] != "w":
                continue
            n = len(it["text"].split())
            ats = it["at"] if isinstance(it["at"], list) else [it["at"] + k * 3 * F for k in range(n)]
            nitido += [a + (0 if it.get("cut") else ent) for a in ats]
        if not nitido:
            continue
        inicio_saida = sc["end"] if sc.get("sai") == "corte" else sc["end"] - sai - 4 * F
        folga = inicio_saida - max(nitido)
        if folga < minimo:
            avisos.append(f"cena {i} ({sc['start']:.2f}-{sc['end']:.2f}s): a última palavra fica nítida só {folga:.2f}s antes de sair (mínimo {minimo}s)")
    return avisos


def janelas(spec):
    esconder = []
    for sc in spec["scenes"]:
        if sc.get("card") or sc.get("depth"):
            esconder.append([sc["start"], sc["end"]])
            continue
        embaixo = [min(it["at"]) if isinstance(it["at"], list) else it["at"]
                   for it in sc["items"] if it["t"] == "w" and it["y"] > 1000]
        if embaixo:
            esconder.append([round(min(embaixo) - 0.1, 3), sc["end"]])
    return {"duration": spec["duration"], "hide": esconder,
            "depth": [[sc["start"], sc["end"]] for sc in spec["scenes"] if sc.get("depth")]}


def montar_css(ident, nomes_fonte):
    faces = ""
    for chave in ("main", "mono"):
        f = (ident.get("fonts") or {}).get(chave)
        if f:
            faces += f"@font-face{{font-family:'{f['family']}';src:url({nomes_fonte[chave]});font-weight:{f.get('weight', '100 900')}}}\n"
    pal = ident["palette"]
    return faces + BASE_CSS + f".accent{{color:{pal['l']}}}\n.mk{{color:{pal['o']} !important;text-shadow:none}}\n"


def montar_html(dur, camada, spec, ident_js):
    extra = {k: spec[k] for k in ("entrada_q", "saida_q") if spec.get(k)}
    cru = json.dumps({"duration": dur, "scenes": spec["scenes"], **extra}, ensure_ascii=False).replace("</", "<\\/")
    ident = json.dumps(ident_js, ensure_ascii=False).replace("</", "<\\/")
    return ('<!doctype html><html lang="pt-BR" data-resolution="portrait"><head><meta charset="UTF-8"/>'
            '<meta name="viewport" content="width=1080, height=1920"/><link rel="stylesheet" href="style.css"/>'
            '<script src="gsap.min.js"></script></head><body>\n'
            f'<div id="root" data-composition-id="main" data-start="0" data-duration="{dur}" data-width="1080" data-height="1920"></div>\n'
            f'<script>window.LAYER="{camada}";window.SPEC={cru};window.IDENTITY={ident};</script>'
            '<script src="engine.js"></script></body></html>')


def copiar(origem, destino_dir):
    destino = destino_dir / Path(origem).name
    if destino.exists() and destino.read_bytes() != Path(origem).read_bytes():
        sys.exit(f"dois arquivos diferentes com o nome {destino.name}: renomeie um deles")
    shutil.copy(origem, destino)


def main():
    ap = argparse.ArgumentParser(description="Gera as composições HyperFrames de um vídeo")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--identidade", required=True)
    ap.add_argument("--saida", required=True, type=Path)
    ap.add_argument("--nome", required=True)
    ap.add_argument("--assets", type=Path, help="pasta dos arquivos de marca (padrão: pasta da identidade)")
    ap.add_argument("--gsap")
    ap.add_argument("--cauda", type=float, default=1.3, help="segundos que a cena segue depois da última palavra")
    a = ap.parse_args()

    spec, ident = ler_json(a.spec), ler_json(a.identidade)
    assets = a.assets or Path(a.identidade).resolve().parent
    erros, avisos = validar(spec, ident, assets)
    for av in avisos:
        print("aviso:", av)
    if erros:
        sys.exit("spec ou identidade inválidos:\n  - " + "\n  - ".join(erros))
    base_ident = Path(a.identidade).resolve().parent
    arq = {}
    for chave in ("main", "mono"):
        f = (ident["fonts"] or {}).get(chave)
        if f:
            p = Path(f["file"]) if Path(f["file"]).is_absolute() else base_ident / f["file"]
            if not p.is_file():
                sys.exit(f"fonte não existe: {p}")
            arq[chave] = p
    marcas = {k: v for k, v in (ident.get("marks") or {}).items() if v}
    cartelas = {k: v for k, v in (ident.get("cards") or {}).items() if v}
    for nome in list(marcas.values()) + list(cartelas.values()):
        if not (assets / nome).is_file():
            sys.exit(f"arquivo de marca não existe: {assets / nome}")

    gsap = achar_gsap(a.gsap)
    engine = Path(__file__).with_name("engine.js")
    dur = float(spec["duration"])
    spec["scenes"] = ajustar_cenas(dur, spec["scenes"], a.cauda)
    for av in leitura(spec):
        print("aviso de leitura:", av)
    ident_js = {"palette": ident["palette"], "marks": {k: Path(v).name for k, v in marcas.items()},
                "cards": {k: Path(v).name for k, v in cartelas.items()},
                "fonts": {k: {"family": ident["fonts"][k]["family"]} for k in arq},
                "text_shadow": bool(ident.get("text_shadow"))}
    nomes_fonte = {k: p.name for k, p in arq.items()}
    imagens_spec = {it["src"] for sc in spec["scenes"] for it in sc["items"] if it["t"] == "img"}
    tem_tras = any(it.get("layer") == "back" for sc in spec["scenes"] for it in sc["items"])

    a.saida.mkdir(parents=True, exist_ok=True)
    for camada in ("front", "back"):
        if camada == "back" and not tem_tras:
            continue
        d = a.saida / f"{a.nome}_{camada}"
        d.mkdir(parents=True, exist_ok=True)
        copiar(gsap, d)
        copiar(engine, d)
        for p in arq.values():
            copiar(p, d)
        for nome in list(marcas.values()) + sorted(imagens_spec) + (list(cartelas.values()) if camada == "front" else []):
            copiar(assets / nome, d)
        (d / "style.css").write_text(montar_css(ident, nomes_fonte), encoding="utf-8")
        (d / "hyperframes.json").write_text(json.dumps({"paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}}))
        (d / "meta.json").write_text(json.dumps({"id": f"{a.nome}-{camada}", "name": f"{a.nome} {camada}"}))
        (d / "index.html").write_text(montar_html(dur, camada, spec, ident_js), encoding="utf-8")
    (a.saida / f"{a.nome}_windows.json").write_text(json.dumps(janelas(spec)))
    (a.saida / f"{a.nome}_spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1))
    print(f"{a.nome}: {len(spec['scenes'])} cenas, camadas: front{', back' if tem_tras else ''}, {dur:.2f}s -> {a.saida}")


if __name__ == "__main__":
    main()
