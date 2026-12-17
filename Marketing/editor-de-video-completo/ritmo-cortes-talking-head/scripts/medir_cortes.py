#!/usr/bin/env python3
"""Mede cortes, punch-ins/zooms e vãos de fala de um vídeo vertical ou horizontal.

Uso: python3 medir_cortes.py video.mp4 [--saida medida.json] [--ignorar-topo 0.25]
Precisa de ffmpeg no PATH e numpy. Só lê o vídeo; grava apenas o JSON de saída.
Saída: lista de cortes (tempo, nitidez do pico, escala estimada), planos com
duração e escala, e vãos de fala (≥ 80 ms) pelo envelope de áudio.
Escala > 1 = o plano seguinte está mais fechado (punch-in); < 1 = mais aberto.
"""
import argparse, json, subprocess, sys
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--saida", default="medida.json")
ap.add_argument("--ignorar-topo", type=float, default=0.25,
                help="fração do topo ignorada (título fixo queimado)")
ap.add_argument("--nitidez-min", type=float, default=2.5,
                help="pico/vizinhos mínimo para contar como corte seco")
a = ap.parse_args()

def probe(v):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate:format=duration", "-of", "json", v],
                       capture_output=True, text=True, check=True).stdout
    j = json.loads(o); s = j["streams"][0]; n, d = s["r_frame_rate"].split("/")
    return s["width"], s["height"], float(n) / float(d), float(j["format"]["duration"])

w0, h0, fps, dur = probe(a.video)
W = 135 if h0 >= w0 else 240; H = int(round(W * h0 / w0 / 2) * 2)
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vf", f"scale={W}:{H},format=gray",
                      "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32); n = len(f)
mask = np.ones((H, W), bool); mask[: int(H * a.ignorar_topo), :] = False
d = np.zeros(n)
for i in range(1, n): d[i] = np.abs(f[i] - f[i - 1])[mask].mean()

def escala(x, y):
    best = (1e9, 1.0)
    for s in np.arange(0.65, 1.55, 0.01):
        big, small, ss = (x, y, s) if s >= 1 else (y, x, 1 / s)
        cw, ch = int(W / ss), int(H / ss); x0, y0 = (W - cw) // 2, (H - ch) // 2
        c = big[y0:y0 + ch, x0:x0 + cw]
        z = c[(np.arange(H) * ch / H).astype(int)][:, (np.arange(W) * cw / W).astype(int)]
        e = np.abs(z - small)[mask].mean()
        if e < best[0]: best = (e, round(float(s), 2))
    return best[1]

med = float(np.median(d)); cortes = []
for i in range(2, n - 2):
    if d[i] >= max(3 * med, 2.5) and d[i] == d[i - 2:i + 3].max():
        viz = max(d[i - 2], d[i - 1], d[i + 1], d[i + 2])
        nit = d[i] / (viz + 1e-6)
        if nit >= a.nitidez_min:
            cortes.append({"t": round(i / fps, 3), "nitidez": round(float(nit), 2), "escala": escala(f[i - 1], f[i])})

bordas = [0.0] + [c["t"] for c in cortes] + [round(dur, 3)]
planos = []
for k, (s, e) in enumerate(zip(bordas, bordas[1:])):
    i, j = int(s * fps) + 2, int(e * fps) - 3
    deriva = escala(f[i], f[j]) if j - i >= 15 else None
    planos.append({"inicio": s, "fim": e, "dur": round(e - s, 3), "zoom_dentro_do_plano": deriva})

# escala de cada plano em relação ao plano base (o mais longo), quadro do meio contra quadro do meio
base = max(range(len(planos)), key=lambda k: planos[k]["dur"])
mb = f[int((planos[base]["inicio"] + planos[base]["fim"]) / 2 * fps)]
for p in planos:
    p["escala_vs_base"] = escala(mb, f[min(n - 1, int((p["inicio"] + p["fim"]) / 2 * fps))])

aud = subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000",
                      "-f", "s16le", "-"], capture_output=True).stdout
vaos = []
if aud:
    x = np.frombuffer(aud, np.int16).astype(np.float32) / 32768; h = 160
    r = 20 * np.log10(np.sqrt(np.convolve(x ** 2, np.ones(h) / h, "same")[::h]) + 1e-9)
    piso = float(np.percentile(r, 10)); low = r < piso + 6; i = 0
    while i < len(low):
        if low[i]:
            j = i
            while j < len(low) and low[j]: j += 1
            if j - i >= 8: vaos.append({"t": round(i / 100, 2), "ms": (j - i) * 10})
            i = j
        else: i += 1

durs = [p["dur"] for p in planos]
res = {"video": a.video, "duracao": round(dur, 3), "fps": fps, "n_cortes": len(cortes),
       "dur_media_plano": round(float(np.mean(durs)), 2), "dur_mediana_plano": round(float(np.median(durs)), 2),
       "punch_ins": [c for c in cortes if c["escala"] >= 1.15],
       "punch_outs": [c for c in cortes if c["escala"] <= 0.87],
       "cortes": cortes, "planos": planos, "vaos_fala": vaos,
       "vaos_ms_mediana": (float(np.median([v["ms"] for v in vaos])) if vaos else None)}
json.dump(res, open(a.saida, "w"), ensure_ascii=False, indent=1)
print(f"{res['n_cortes']} cortes, plano médio {res['dur_media_plano']} s, "
      f"{len(res['punch_ins'])} punch-in(s), {len(res['punch_outs'])} punch-out(s), "
      f"vão mediano {res['vaos_ms_mediana']} ms -> {a.saida}")
