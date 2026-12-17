#!/usr/bin/env python3
"""Renderiza as composições geradas por motion_build.py em overlay.mov ou overlay.webm, com alfa.

Uso:
    python3 render_overlays.py <pasta_da_composicao> [<pasta> ...] [--formato webm|mov] [--crf 24]
                               [--fps 30] [--workers 2] [--timeout 2400] [--hyperframes <executável>]

Para cada pasta roda `hyperframes check` (log em check.log) e `hyperframes render` (log em
render.log), gerando overlay.webm (VP9 com alfa, padrão: cerca de 0,15 MB por segundo; --crf controla a
qualidade) ou overlay.mov (ProRes 4444, sem perda, cerca de 55 MB por segundo: um Reel de 40 s
passa de 2 GB por camada). É o passo mais lento da cadeia: meça o tempo no seu
primeiro vídeo. Sai com código 1 se alguma camada falhar.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def achar_hyperframes(informado):
    if informado:
        return informado
    if os.environ.get("HYPERFRAMES_BIN"):
        return os.environ["HYPERFRAMES_BIN"]
    achado = shutil.which("hyperframes")
    if achado:
        return achado
    local = Path("node_modules/.bin/hyperframes")
    if local.is_file():
        return str(local.resolve())
    sys.exit("não achei o hyperframes; passe --hyperframes <executável> ou defina HYPERFRAMES_BIN")


def main():
    ap = argparse.ArgumentParser(description="Renderiza composições HyperFrames em overlay.webm ou overlay.mov")
    ap.add_argument("pastas", nargs="+", type=Path)
    ap.add_argument("--formato", choices=("mov", "webm"), default="webm", help="webm (VP9 com alfa, padrão) ou mov (ProRes 4444, sem perda e enorme)")
    ap.add_argument("--crf", type=int, default=24, help="qualidade do webm (menor = melhor e maior)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=2400, help="segundos por camada")
    ap.add_argument("--hyperframes")
    a = ap.parse_args()
    hf = achar_hyperframes(a.hyperframes)
    falhou = False
    for d in a.pastas:
        if not (d / "index.html").is_file():
            print(f"{d.name}: sem index.html")
            falhou = True
            continue
        inicio = time.time()
        with open(d / "check.log", "w") as log:
            rc_check = subprocess.run([hf, "check"], cwd=d, stdout=log, stderr=subprocess.STDOUT).returncode
        try:
            with open(d / "render.log", "w") as log:
                cmd = [hf, "render", "--format", a.formato, "--fps", str(a.fps), "--workers", str(a.workers),
                       "-o", f"overlay.{a.formato}"]
                if a.formato == "webm":
                    cmd += ["--crf", str(a.crf)]
                rc = subprocess.run(cmd, cwd=d, stdout=log, stderr=subprocess.STDOUT, timeout=a.timeout).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        saida = d / f"overlay.{a.formato}"
        tamanho = saida.stat().st_size / 1048576 if saida.is_file() else 0
        print(f"{d.name}: check rc={rc_check} render rc={rc} {saida.name}={tamanho:.1f} MB em {time.time() - inicio:.0f}s")
        if rc != 0 or not saida.is_file():
            falhou = True
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
