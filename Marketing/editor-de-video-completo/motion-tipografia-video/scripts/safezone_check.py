#!/usr/bin/env python3
"""Confere se o texto assentado de cada linha fica dentro da margem de segurança.

Uso: python3 safezone_check.py <pasta_composicao> [<pasta_composicao> ...] --destino whatsapp|instagram
     [--margens esq,dir,topo,base]
Tira as fotos com safezone_shots.mjs (Chrome do HyperFrames), mede a tinta (alfa > 96, ignora sombra)
e lista cada linha que invade a margem. Sai com código 1 se houver invasão.
Margens padrão (px em 1080x1920): ver MARGENS. WhatsApp = margem pequena nas 4 bordas;
Instagram = área segura bem menor (interface do Reels por cima).
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np

MARGENS = {  # esquerda, direita, topo, base
    'whatsapp': (60, 60, 80, 80),
    'instagram': (60, 140, 250, 420),
}
AQUI = os.path.dirname(os.path.abspath(__file__))


def tinta(png):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', png, '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 4)[..., 3] > 96
    ys, xs = np.nonzero(a)
    if not len(xs):
        return None
    return int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('comps', nargs='+')
    ap.add_argument('--destino', default='whatsapp', choices=list(MARGENS))
    ap.add_argument('--margens')
    ap.add_argument('--json')
    a = ap.parse_args()
    e, d, t, b = map(int, a.margens.split(',')) if a.margens else MARGENS[a.destino]
    caixa = (e, 1080 - d, t, 1920 - b)
    ruins, todas = [], []
    for comp in a.comps:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['node', os.path.join(AQUI, 'safezone_shots.mjs'), comp, tmp], check=True)
            for m in json.load(open(os.path.join(tmp, 'lines.json'))):
                bb = tinta(os.path.join(tmp, m['file']))
                if not bb:
                    continue
                x0, x1, y0, y1 = bb
                inv = {k: v for k, v in {'esq': caixa[0] - x0, 'dir': x1 - caixa[1], 'topo': caixa[2] - y0,
                                          'base': y1 - caixa[3]}.items() if v > 0}
                r = {'comp': os.path.basename(os.path.normpath(comp)), **m, 'tinta': bb, 'invade_px': inv}
                r.pop('file')
                todas.append(r)
                if inv:
                    ruins.append(r)
    for r in ruins:
        print(f"INVADE {r['comp']} cena {r['scene']} '{r['text']}' tinta x {r['tinta'][0]}-{r['tinta'][1]} "
              f"y {r['tinta'][2]}-{r['tinta'][3]} -> {r['invade_px']}")
    print(f"{len(todas)} linhas, {len(ruins)} fora da área segura {caixa} ({a.destino})")
    if a.json:
        json.dump(todas, open(a.json, 'w'), ensure_ascii=False, indent=1)
    sys.exit(1 if ruins else 0)


if __name__ == '__main__':
    main()
