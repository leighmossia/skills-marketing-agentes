#!/usr/bin/env python3
"""Compõe o vídeo final: base + camada de trás + pessoa recortada (nas janelas de profundidade)
+ camada da frente + legenda ASS. O vídeo é recodificado uma vez (H.264); o áudio da base segue.

Uso:
    python3 compose_overlays.py --base base.mp4 --front front/overlay.(mov|webm) [--back back/overlay.(mov|webm)]
                                [--cutout recorte.webm@<inicio_em_s> ...] [--janelas <nome>_windows.json]
                                [--captions captions.ass] [--fontsdir <pasta das fontes>]
                                [--duracao S] [--crf 20] [--preset medium] --saida final.mp4

--cutout (repetível) é um .webm com alfa do `hyperframes remove-background`, com o instante do
vídeo em que ele começa. Ele só aparece dentro das janelas "depth" de --janelas, por cima da camada
de trás e por baixo da camada da frente: é isso que faz a palavra grande passar atrás da pessoa.
Se a base for mais curta que --duracao, o último quadro é repetido; o áudio é completado com silêncio.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def duracao_video(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    try:
        return float(r.stdout.split()[0])
    except (ValueError, IndexError):
        sys.exit(f"não consegui ler a duração de {p}")


def duracao_arquivo(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    try:
        return float(r.stdout.split()[0])
    except (ValueError, IndexError):
        sys.exit(f"não consegui ler a duração do recorte {p}")


def tem_audio(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def entrada(p):
    """Argumentos de -i. WebM com alfa só é lido com o decodificador libvpx-vp9 (o nativo descarta o alfa)."""
    return (["-c:v", "libvpx-vp9"] if Path(p).suffix.lower() == ".webm" else []) + ["-i", str(p)]


def main():
    ap = argparse.ArgumentParser(description="Compõe base + camadas + recortes + legenda")
    ap.add_argument("--base", required=True, type=Path)
    ap.add_argument("--front", required=True, type=Path)
    ap.add_argument("--back", type=Path)
    ap.add_argument("--cutout", action="append", default=[], metavar="ARQUIVO@INICIO")
    ap.add_argument("--janelas", type=Path)
    ap.add_argument("--captions", type=Path)
    ap.add_argument("--fontsdir", type=Path)
    ap.add_argument("--duracao", type=float)
    ap.add_argument("--crf", default="20")
    ap.add_argument("--preset", default="medium")
    ap.add_argument("--saida", required=True, type=Path)
    a = ap.parse_args()

    janelas = json.loads(a.janelas.read_text()) if a.janelas else {"depth": []}
    dur = a.duracao or janelas.get("duration") or duracao_video(a.base)
    base_dur = duracao_video(a.base)
    recortes = []
    for c in a.cutout:
        if "@" not in c:
            sys.exit(f"--cutout precisa ser ARQUIVO@INICIO, recebi {c!r}")
        arq, ini = c.rsplit("@", 1)
        recortes.append((float(ini), Path(arq), duracao_arquivo(arq)))
    recortes.sort()

    entradas = ["-i", str(a.base)]
    idx = {}
    if a.back:
        entradas += entrada(a.back)
        idx["back"] = len(idx) + 1
    for k, (_, p, _) in enumerate(recortes):
        entradas += entrada(p)
        idx[f"cut{k}"] = len(idx) + 1
    entradas += entrada(a.front)
    idx["front"] = len(idx) + 1

    fc = [f"[0:v]tpad=stop_mode=clone:stop_duration={max(0.0, dur - base_dur) + 0.02:.3f},setpts=PTS-STARTPTS[b0]"]
    atual = "b0"
    if a.back:
        fc += [f"[{idx['back']}:v]setpts=PTS-STARTPTS[bk]", f"[{atual}][bk]overlay=format=auto:eof_action=pass[v1]"]
        atual = "v1"
    for k, (inicio, _, d_corte) in enumerate(recortes):
        win = [w for w in janelas["depth"] if w[1] > inicio and w[0] < inicio + d_corte]
        if not win:
            continue
        habilita = "+".join(f"between(t,{max(w[0], inicio):.3f},{w[1]:.3f})" for w in win)
        fc.append(f"[{idx[f'cut{k}']}:v]setpts=PTS-STARTPTS+{inicio}/TB[c{k}]")
        fc.append(f"[{atual}][c{k}]overlay=format=auto:eof_action=pass:enable='{habilita}'[w{k}]")
        atual = f"w{k}"
    fc += [f"[{idx['front']}:v]setpts=PTS-STARTPTS[fr]", f"[{atual}][fr]overlay=format=auto:eof_action=pass[vf]"]
    if a.captions:
        legenda = f"subtitles={a.captions}" + (f":fontsdir={a.fontsdir}" if a.fontsdir else "")
        fc.append(f"[vf]{legenda},format=yuv420p[v]")
    else:
        fc.append("[vf]format=yuv420p[v]")
    mapas = ["-map", "[v]"]
    if tem_audio(a.base):
        fc.append(f"[0:a]afade=t=out:st={max(0.0, base_dur - 0.1):.3f}:d=0.1,apad=whole_dur={dur:.3f}[a]")
        mapas += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd = ["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", ";".join(fc), *mapas, "-t", f"{dur:.3f}",
           "-r", "30", "-c:v", "libx264", "-crf", str(a.crf), "-preset", a.preset, "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(a.saida)]
    subprocess.run(cmd, check=True)
    print(f"composto: {a.saida} ({dur:.2f}s, {len(recortes)} recorte(s), {'com' if a.captions else 'sem'} legenda)")


if __name__ == "__main__":
    main()
