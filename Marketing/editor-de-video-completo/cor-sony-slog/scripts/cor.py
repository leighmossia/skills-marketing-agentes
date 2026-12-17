#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cor.py - reproduz fora do DaVinci Resolve a árvore de nós descrita em cor.json.

Só usa numpy + ffmpeg. Todo o processamento é em ponto flutuante de 32 bits.
Nenhum LUT pronto: as conversões saem das fórmulas publicadas pela Sony
(S-Log3 / S-Gamut3.Cine), pela ARRI (LogC3 EI800 / AWG3) e pela Blackmagic
(DaVinci Intermediate / DaVinci Wide Gamut). As matrizes são calculadas a
partir das primárias de cada espaço.

Uso:
  python3 cor.py zoom                 estima o zoom do DaVinci pela referência
  python3 cor.py calibrar             ajusta os parâmetros sem fórmula pública
  python3 cor.py auto                 lê o clipe e define exposição (B1) e balanço (B2) pela pele dos rostos
  python3 cor.py exposicao | balanco  só uma das duas leituras
  python3 cor.py luz                  curva de exposição quadro a quadro pela pele (varia ao longo do take)
  python3 cor.py folha                3 quadros + folha original|resultado|referência
  python3 cor.py quadro -n 100        processa um quadro e grava um PNG
  python3 cor.py video                processa o vídeo inteiro
Opções comuns:  --config cor.json
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import numpy as np

F = np.float32
AQUI = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------------------
# Espaços de cor: primárias (x, y) e branco D65
# ----------------------------------------------------------------------------
D65 = (0.3127, 0.3290)
PRIMARIAS = {
    "sgamut3cine": ((0.766, 0.275), (0.225, 0.800), (0.089, -0.087)),
    "awg3":        ((0.6840, 0.3130), (0.2210, 0.8480), (0.0861, -0.1020)),
    "dwg":         ((0.8000, 0.3130), (0.1682, 0.9877), (0.0790, -0.1155)),
    "rec709":      ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060)),
}
LUMA709 = np.array([0.2126, 0.7152, 0.0722], dtype=F)


def _rgb_para_xyz(prim, branco=D65):
    cols = [[x / y, 1.0, (1 - x - y) / y] for (x, y) in prim]
    p = np.array(cols, dtype=np.float64).T
    w = np.array([branco[0] / branco[1], 1.0, (1 - branco[0] - branco[1]) / branco[1]])
    s = np.linalg.solve(p, w)
    return p * s


def matriz(origem, destino):
    """Matriz 3x3 RGB(origem) -> RGB(destino). Todos os espaços são D65."""
    m = np.linalg.inv(_rgb_para_xyz(PRIMARIAS[destino])) @ _rgb_para_xyz(PRIMARIAS[origem])
    return m.astype(F)


def aplicar_matriz(img, m):
    with np.errstate(all="ignore"):    # o Accelerate do macOS dá avisos falsos em matmul float32
        return (img.reshape(-1, 3) @ m.T).reshape(img.shape).astype(F, copy=False)


def luma(img):
    with np.errstate(all="ignore"):
        return img @ LUMA709


# ----------------------------------------------------------------------------
# Curvas de transferência (fórmulas oficiais)
# ----------------------------------------------------------------------------
def slog3_para_linear(v):
    """Sony S-Log3 (valor de código 0..1) -> luz linear de cena (0,18 = cinza médio)."""
    corte = F(171.2102946929 / 1023.0)
    alto = np.power(F(10.0), (v * F(1023.0) - F(420.0)) / F(261.5)) * F(0.19) - F(0.01)
    baixo = (v * F(1023.0) - F(95.0)) * F(0.01125 / (171.2102946929 - 95.0))
    return np.where(v >= corte, alto, baixo).astype(F, copy=False)


def slog2_para_linear(v):
    """Sony S-Log2 (valor de código 0..1) -> luz linear de cena (0,18 = cinza médio)."""
    x = (v * F(1023.0) - F(64.0)) / F(876.0)
    corte = F(0.030001222851889303)
    alto = F(219.0) * (np.power(F(10.0), (x - F(0.616596) - F(0.03)) / F(0.432699)) - F(0.037584)) / F(155.0)
    baixo = (x - corte) / F(3.53881278538813)
    return (np.where(x >= corte, alto, baixo) * F(0.9)).astype(F, copy=False)


# ARRI LogC3, EI 800
_LC = dict(cut=0.010591, a=5.555556, b=0.052272, c=0.247190, d=0.385537, e=5.367655, f=0.092809)


def linear_para_logc3(x):
    k = _LC
    alto = F(k["c"]) * np.log10(np.maximum(F(k["a"]) * x + F(k["b"]), F(1e-10))) + F(k["d"])
    baixo = F(k["e"]) * x + F(k["f"])
    return np.where(x > F(k["cut"]), alto, baixo).astype(F, copy=False)


def logc3_para_linear(t):
    k = _LC
    alto = (np.power(F(10.0), (t - F(k["d"])) / F(k["c"])) - F(k["b"])) / F(k["a"])
    baixo = (t - F(k["f"])) / F(k["e"])
    return np.where(t > F(k["e"] * k["cut"] + k["f"]), alto, baixo).astype(F, copy=False)


# DaVinci Intermediate
_DI = dict(A=0.0075, B=7.0, C=0.07329248, M=10.44426855, LIN_CUT=0.00262409, LOG_CUT=0.02740668)
DI_CINZA = 0.336043  # cinza médio (0,18) em DaVinci Intermediate


def linear_para_di(x):
    k = _DI
    alto = (np.log2(np.maximum(x + F(k["A"]), F(1e-10))) + F(k["B"])) * F(k["C"])
    baixo = x * F(k["M"])
    return np.where(x > F(k["LIN_CUT"]), alto, baixo).astype(F, copy=False)


def di_para_linear(v):
    k = _DI
    alto = np.power(F(2.0), v / F(k["C"]) - F(k["B"])) - F(k["A"])
    baixo = v / F(k["M"])
    return np.where(v > F(k["LOG_CUT"]), alto, baixo).astype(F, copy=False)


def linear_para_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= F(0.0031308), x * F(12.92),
                    F(1.055) * np.power(x, F(1 / 2.4)) - F(0.055)).astype(F, copy=False)


def linear_para_rec709a(x):
    # Rec.709-A do Resolve: codifica com a curva de cena do Rec.709 (o que o
    # ColorSync do macOS desfaz ao exibir arquivos marcados 1-1-1).
    x = np.clip(x, 0, 1)
    return np.where(x < F(0.018), x * F(4.5),
                    F(1.099) * np.power(x, F(0.45)) - F(0.099)).astype(F, copy=False)


# ----------------------------------------------------------------------------
# Ferramentas: spline, desfoques, amostragem
# ----------------------------------------------------------------------------
_cache = {}


def _tabela_spline(pontos, n=4097):
    """Spline cúbica monotônica (PCHIP) pelos pontos; devolve tabela em [0,1] e inclinações das pontas."""
    chave = ("spl", tuple(map(tuple, pontos)))
    if chave in _cache:
        return _cache[chave]
    p = np.array(sorted(pontos), dtype=np.float64)
    x, y = p[:, 0], p[:, 1]
    h = np.diff(x)
    d = np.diff(y) / h
    m = np.zeros_like(x)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    xs = np.linspace(0, 1, n)
    xc = np.clip(xs, x[0], x[-1])
    i = np.clip(np.searchsorted(x, xc, side="right") - 1, 0, len(x) - 2)
    t = (xc - x[i]) / h[i]
    ys = ((2 * t**3 - 3 * t**2 + 1) * y[i] + (t**3 - 2 * t**2 + t) * h[i] * m[i]
          + (-2 * t**3 + 3 * t**2) * y[i + 1] + (t**3 - t**2) * h[i] * m[i + 1])
    r = (xs.astype(F), ys.astype(F), F(m[0]), F(m[-1]))
    _cache[chave] = r
    return r


def curva(v, pontos):
    """Avalia a spline em v (fora de 0..1 continua em linha reta)."""
    xs, ys, m0, m1 = _tabela_spline(pontos)
    r = np.interp(v, xs, ys).astype(F)
    r = np.where(v < 0, ys[0] + v * m0, r)
    r = np.where(v > 1, ys[-1] + (v - 1) * m1, r)
    return r.astype(F, copy=False)


def degrau_suave(a, b, x):
    t = np.clip((x - F(a)) / F(max(b - a, 1e-6)), 0, 1)
    return (t * t * (F(3) - F(2) * t)).astype(F, copy=False)


def _caixa(a, r, eixo):
    if r < 1:
        return a
    pad = [(0, 0)] * a.ndim
    pad[eixo] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=eixo, dtype=np.float64)
    n = a.shape[eixo]
    alto = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=eixo)
    baixo = np.take(c, np.arange(0, n), axis=eixo)
    return (alto - baixo) / (2 * r + 1)


def desfoque_largo(a, sigma):
    """Desfoque gaussiano aproximado (3 passadas de caixa) para 1 canal e raios grandes."""
    if sigma < 0.5:
        return a.astype(F, copy=False)
    r = max(1, int(round((math.sqrt(12 * sigma * sigma / 3 + 1) - 1) / 2)))
    b = a.astype(np.float64)
    for _ in range(3):
        b = _caixa(_caixa(b, r, 0), r, 1)
    return b.astype(F)


def desfoque_curto(img, sigma):
    """Desfoque gaussiano exato (separável) para raios pequenos, em todos os canais."""
    if sigma < 0.15:
        return img
    r = max(1, int(math.ceil(3 * sigma)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k = (k / k.sum()).astype(F)
    for eixo in (0, 1):
        pad = [(0, 0)] * img.ndim
        pad[eixo] = (r, r)
        p = np.pad(img, pad, mode="edge")
        n = img.shape[eixo]
        acc = np.zeros_like(img)
        for j in range(2 * r + 1):
            sl = [slice(None)] * img.ndim
            sl[eixo] = slice(j, j + n)
            acc += k[j] * p[tuple(sl)]
        img = acc
    return img


def amostrar(img, x, y):
    """Amostragem bilinear de img (H,W,C) nas posições x, y (vetores)."""
    h, w = img.shape[:2]
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0 = x.astype(np.int32)
    y0 = y.astype(np.int32)
    fx = (x - x0).astype(F)[:, None]
    fy = (y - y0).astype(F)[:, None]
    plano = img.reshape(h * w, -1)
    i = y0 * w + x0
    cima = plano[i] * (1 - fx) + plano[i + 1] * fx
    baixo = plano[i + w] * (1 - fx) + plano[i + w + 1] * fx
    return cima * (1 - fy) + baixo * fy


# ----------------------------------------------------------------------------
# ETAPA A - conversões de entrada
# ----------------------------------------------------------------------------
def a1_to_arri(img, c):
    """S-Gamut3.Cine / S-Log3 (ou S-Log2) -> ARRI Wide Gamut 3 / LogC3 (conversão pura)."""
    lin = slog2_para_linear(img) if c.get("curva_de_entrada", "slog3") == "slog2" else slog3_para_linear(img)
    return linear_para_logc3(aplicar_matriz(lin, matriz("sgamut3cine", "awg3")))


def a2_to_dwg(img, c):
    """ARRI Wide Gamut 3 / LogC3 -> DaVinci Wide Gamut / DaVinci Intermediate (conversão pura)."""
    lin = logc3_para_linear(img)
    return linear_para_di(aplicar_matriz(lin, matriz("awg3", "dwg")))


# ----------------------------------------------------------------------------
# ETAPA B - correção do clipe (tudo em DWG / DaVinci Intermediate)
# ----------------------------------------------------------------------------
def b1_exposure(img, c):
    """Exposição global em stops: ganho em luz linear."""
    if c["stops"] == 0:
        return img
    return linear_para_di(di_para_linear(img) * F(2.0 ** c["stops"]))


def b2_balance(img, c):
    """Balanço de branco: ganhos por canal em luz linear (aproximação de temperatura/tint)."""
    t, ti = c.get("temperatura", 0), c.get("tint", 0)
    g = np.array(c.get("ganho_rgb", [1, 1, 1]), dtype=np.float64)
    g = g * np.array([2 ** (t * c.get("stops_por_unidade_temp", 0.00025)),
                      2 ** (-ti * c.get("stops_por_unidade_tint", 0.005)),
                      2 ** (-t * c.get("stops_por_unidade_temp", 0.00025))])
    if np.allclose(g, 1):
        return img
    return linear_para_di(di_para_linear(img) * g.astype(F))


def _curva_de_luminancia(img, pontos, modo):
    if modo == "rgb":                      # a mesma curva em cada canal
        return curva(img, pontos)
    y = luma(img)                          # só a luminância: croma preservado
    return img + (curva(y, pontos) - y)[..., None]


def b3_contrast(img, c):
    """Curva de luminância sobre o sinal em DaVinci Intermediate."""
    return _curva_de_luminancia(img, c["pontos"], c.get("modo", "luminancia"))


def b4_saturation(img, c):
    """Saturação (50 = neutro)."""
    s = c.get("saturacao", 50) / 50.0
    if s == 1:
        return img
    y = luma(img)[..., None]
    return y + F(s) * (img - y)


def b5_highlights(img, c):
    """Ramo Highlights: curva de luminância só nas altas luzes (qualificador de luminância)."""
    y = luma(img)
    m = degrau_suave(c["limiar"] - c["suavidade"], c["limiar"], y)[..., None]
    return img + m * (_curva_de_luminancia(img, c["pontos"], c.get("modo", "luminancia")) - img)


def _ycbcr(img):
    y = luma(img)
    return y, (img[..., 2] - y) / F(1.8556), (img[..., 0] - y) / F(1.5748)


def mascara_pele(img, c, escala):
    y, cb, cr = _ycbcr(img)
    matiz = np.degrees(np.arctan2(cr, cb))
    sat = np.hypot(cb, cr)
    d = np.abs((matiz - F(c["matiz_centro"]) + 180) % 360 - 180)
    m = 1 - degrau_suave(c["matiz_largura"], c["matiz_largura"] + c["matiz_suavidade"], d)
    m = m * degrau_suave(c["sat_min"], c["sat_min"] * 2, sat)
    m = m * (1 - degrau_suave(c["sat_max"], c["sat_max"] * 1.5, sat))
    m = m * degrau_suave(c["luma_min"], c["luma_min"] + 0.05, y)
    return desfoque_largo(m, c["desfoque_px"] * escala)


def b5_skin(img, c, escala):
    """Ramo Skin: dentro da máscara de pele, gira o matiz em direção ao alvo.
    A rotação é no plano Cb/Cr: luminância e saturação não mudam."""
    m = mascara_pele(img, c, escala)
    y, cb, cr = _ycbcr(img)
    matiz = np.degrees(np.arctan2(cr, cb))
    delta = (F(c["matiz_alvo"]) - matiz + 180) % 360 - 180
    ang = np.radians(F(c["forca"]) * m * delta)
    co, se = np.cos(ang), np.sin(ang)
    cb2, cr2 = cb * co - cr * se, cb * se + cr * co
    r = y + F(1.5748) * cr2
    b = y + F(1.8556) * cb2
    g = (y - F(0.2126) * r - F(0.0722) * b) / F(0.7152)
    return np.stack([r, g, b], axis=-1).astype(F, copy=False)


def b5_mixer(img, c, escala):
    """Parallel Mixer: soma (ou média) das diferenças de cada ramo em relação à entrada."""
    ramos = []
    if c["highlights"].get("ligado", True):
        ramos.append(b5_highlights(img, c["highlights"]) - img)
    if c["skin"].get("ligado", True):
        ramos.append(b5_skin(img, c["skin"], escala) - img)
    n = len(ramos) + (1 if c.get("warper", {}).get("ligado", True) else 0)  # Warper neutro: diferença zero
    if not ramos:
        return img
    peso = F(1.0 / n) if c.get("modo", "media") == "media" else F(1.0)
    return img + peso * sum(ramos)


def b6_trim(img, c, escala):
    """Detalhe de meios-tons: mistura com uma versão desfocada só nos meios-tons."""
    k = c["detalhe_meios_tons"] / 100.0 * c.get("fracao_da_forca", 1.0)
    if k == 0:
        return img
    y = luma(img)
    detalhe = y - desfoque_largo(y, c["raio_px"] * escala)
    m = np.exp(-((y - F(c["centro"])) / F(c["largura"])) ** 2)
    return img + (F(k) * m * detalhe)[..., None]


def b7_luz(img, c):
    """Rosto, claros e pretos separados (só luminância, em DaVinci Intermediate).
    claros: acima de 'inicio', a distância até ele é multiplicada por 'fator' (entrada suave), e a parede desce sem
    levar o rosto junto. pretos: abaixo de 'inicio', assenta por 'forca'. saturacao_sombras: o look multiplica a
    saturação por ~1,5 e, sem isto, o granulado colorido do preto sobe junto."""
    y = luma(img)
    z = y
    k = c["claros"]
    if k["fator"] != 1:
        i, j = F(k["inicio"]), F(k["joelho"])
        d = np.maximum(y - i, 0)
        # inclinação vai de 1 a 'fator' ao longo do joelho
        z = z - F(1 - k["fator"]) * np.where(d < j, d * d / (2 * j), d - j / 2)
    k = c["pretos"]
    if k["forca"] != 0:
        z = z - F(k["forca"]) * np.maximum(F(k["inicio"]) - y, 0) ** 2 / F(k["inicio"])
    k = c["saturacao_sombras"]
    sat = F(k["minimo"]) + F(1 - k["minimo"]) * degrau_suave(k["de"], k["ate"], y)
    return (z[..., None] + sat[..., None] * (img - y[..., None])).astype(F, copy=False)


# ----------------------------------------------------------------------------
# ETAPA C - look
# ----------------------------------------------------------------------------
def c2_film_look(img, c):
    """Film Look Creator, só a cor (aproximação: sem fórmula pública).
    exposição -> contraste em torno do cinza médio -> joelho das altas luzes ->
    saturação subtrativa (cores saturadas ficam mais densas)."""
    v = img
    if c.get("exposicao", 0) != 0:
        v = linear_para_di(di_para_linear(v) * F(2.0 ** c["exposicao"]))
    p = F(c.get("pivo", DI_CINZA))
    v = (v - p) * F(c["contraste"]) + p
    t, lim = F(c["joelho_inicio"]), F(max(c["joelho_limite"], c["joelho_inicio"] + 0.02))
    acima = t + (lim - t) * (1 - np.exp(-np.maximum(v - t, 0) / (lim - t)))
    v = np.where(v > t, acima, v)
    s = 1 + (c["subtractive_saturation"] - 1) * c.get("sat_escala", 1.0)
    if s != 1 or c.get("richness", 1) != 1:
        y = luma(v)
        mx = v.max(axis=-1)
        d = F(c["densidade"])
        ancora = ((1 - d) * y + d * mx)[..., None]
        v = ancora + F(s) * (v - ancora)
        if c.get("richness", 1) != 1:
            v = v - F((c["richness"] - 1) * 0.5) * (mx - v.min(axis=-1))[..., None]
    return v.astype(F, copy=False)


def mascara_m(h, w, c):
    """Máscara M: 0 dentro da elipse, 1 fora, com borda suave. Também devolve as grades x, y."""
    chave = ("M", h, w, json.dumps(c, sort_keys=True))
    if chave in _cache:
        return _cache[chave]
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    cx, cy = c["centro_x"] * w, c["centro_y"] * h
    d = np.sqrt(((xx - cx) / (c["largura"] * w / 2)) ** 2 + ((yy - cy) / (c["altura"] * h / 2)) ** 2)
    s = c["borda"] / ((c["largura"] + c["altura"]) / 4)
    m = degrau_suave(1 - s / 2, 1 + s / 2, d)
    _cache[chave] = (m, xx, yy)
    return _cache[chave]


def c3_chromatic_aberration(img, c, cm, escala):
    """Aberração cromática adicionada só nas bordas (máscara M) + desfoque leve."""
    h, w = img.shape[:2]
    m, xx, yy = mascara_m(h, w, cm)
    idx = np.flatnonzero(m > 0)
    if idx.size == 0:
        return img
    cx, cy = cm["centro_x"] * w, cm["centro_y"] * h
    px, py = xx.ravel()[idx] - cx, yy.ravel()[idx] - cy
    efeito = img.copy()
    plano = efeito.reshape(-1, 3)
    kr = 1 + c["vermelho_ciano"] * c["escala_por_unidade"]
    kb = 1 + c["azul_amarelo"] * c["escala_por_unidade"]
    plano[idx, 0] = amostrar(img[..., 0:1], cx + px * F(kr), cy + py * F(kr))[:, 0]
    plano[idx, 2] = amostrar(img[..., 2:3], cx + px * F(kb), cy + py * F(kb))[:, 0]
    efeito = desfoque_curto(efeito, c["desfoque"] * c["px_por_unidade_desfoque"] * escala)
    return img + (m * F(c["forca"]))[..., None] * (efeito - img)


def c4_radial_blur(img, c, cm, escala):
    """Desfoque radial tipo zoom nas bordas (máscara M) e altas luzes mais escuras na mesma área."""
    h, w = img.shape[:2]
    m, xx, yy = mascara_m(h, w, cm)
    idx = np.flatnonzero(m > 0)
    if idx.size == 0:
        return img
    cx, cy = cm["centro_x"] * w, cm["centro_y"] * h
    px, py = xx.ravel()[idx] - cx, yy.ravel()[idx] - cy
    a = c["intensidade"] * c["escala_por_unidade"]
    alcance = 2 * a * math.hypot(w, h) / 2           # extensão do borrão no canto, em pixels
    n = int(min(max(c["amostras"], alcance / c.get("px_por_amostra", 4.0)), c.get("amostras_max", 33))) | 1
    acc = np.zeros((idx.size, 3), dtype=F)
    for t in np.linspace(-1, 1, n):       # simétrico: para dentro e para fora
        k = F(1 + a * t)
        acc += amostrar(img, cx + px * k, cy + py * k)
    acc /= n
    mi = m.ravel()[idx][:, None] * F(c["forca"])
    base = img.reshape(-1, 3)[idx]
    v = base + mi * (acc - base)
    # zona "Light" da paleta HDR: ganho em luz linear, ponderado pelas altas luzes
    if c["altas_luzes_stops"] != 0:
        y = luma(v)
        z = degrau_suave(c["zona_inicio"], c["zona_fim"], y)[:, None]
        ganho = np.power(F(2.0), F(c["altas_luzes_stops"] * c.get("zona_peso", 1.0)) * z * mi)
        v = linear_para_di(di_para_linear(v) * ganho)
    out = img.copy()
    out.reshape(-1, 3)[idx] = v
    return out


# ----------------------------------------------------------------------------
# ETAPA D - saída
# ----------------------------------------------------------------------------
def d1_odt(img, c):
    """DWG / DaVinci Intermediate -> Rec.709 com gama sRGB (ou Rec.709-A).
    O mapeamento de tom "DaVinci" não tem fórmula pública; aproximação:
        y = x^g / (x^g + ombro), normalizado para o pico de cena dar 1,0
    aplicado por canal, com joelho suave. Parâmetros calibrados em cor.json."""
    t = c["tom"]
    lin = di_para_linear(img) * np.array(t.get("ganho_rgb", [1, 1, 1]), dtype=F)
    m = matriz("dwg", "rec709")

    def tom(x):
        x = np.maximum(x, 0) * F(2.0 ** t["exposicao_stops"])
        g, b = t["contraste"], t["ombro"]
        xg = np.power(x, F(g))
        return xg / (xg + F(b)) * F((t["pico"] ** g + b) / t["pico"] ** g)

    if t.get("espaco", "dwg") == "dwg":
        rgb = aplicar_matriz(tom(lin), m)
    else:
        rgb = tom(aplicar_matriz(lin, m))
    if t.get("saturacao", 1) != 1:
        y = luma(rgb)[..., None]
        rgb = y + F(t["saturacao"]) * (rgb - y)
    rgb = rgb + F(t.get("preto", 0.0))
    return linear_para_rec709a(rgb) if c["gama"] == "rec709a" else linear_para_srgb(rgb)


# ----------------------------------------------------------------------------
# A árvore inteira, na ordem do DaVinci
# ----------------------------------------------------------------------------
def desvio_de_luz(cfg, n):
    """Pontos de exposição somados ao B1 no quadro n (curva gravada por 'cor.py luz'); 0 se a curva está desligada."""
    c = cfg.get("exposicao_por_quadro", {})
    if n is None or not c.get("ligado") or not c.get("quadros"):
        return 0.0
    return float(np.interp(n, c["quadros"], c["desvio_stops"]))


def com_luz(cfg, n):
    """Cópia rasa do cfg com o B1 do quadro n. Use antes de processar() em qualquer montagem própria."""
    d = desvio_de_luz(cfg, n)
    return cfg if d == 0 else dict(cfg, B1_exposure=dict(cfg["B1_exposure"], stops=cfg["B1_exposure"]["stops"] + d))


def a0_tom_do_preto(img, c, n):
    """Desfaz a troca de tom da câmera (o preto vai de azulado a arroxeado de um quadro para outro), no log, com o desvio
    medido em cada quadro por 'cor.py tom'. A câmera desloca todos os tons escuros juntos, cada vez menos até os claros:
    a correção segue o mesmo peso por luma, sem máscara de roupa. Cabelo, barba e sombra voltam junto, sem mancha nem halo."""
    if n is None or not c or not c.get("ligado") or not c.get("dv"):
        return img
    i = min(max(int(n) - c["inicio"], 0), len(c["dv"]) - 1)
    du, dv = c["du"][i] / 255.0, c["dv"][i] / 255.0
    if du == 0 and dv == 0:
        return img
    peso = np.interp(luma(img) * 255, c["peso_luma"][0], c["peso_luma"][1]).astype(F)[..., None]
    return img + peso * np.array([1.5748 * dv, -0.1873 * du - 0.4681 * dv, 1.8556 * du], dtype=F)


def processar(img, cfg, bordas=True, n=None):
    """img: float32 (H,W,3), valores de código S-Log 0..1; n: número do quadro no clipe, para a curva de luz.
    Devolve RGB de exibição 0..1."""
    cfg = com_luz(cfg, n)
    img = a0_tom_do_preto(img, cfg.get("A0_tom_do_preto"), n)
    return bordas_e_saida(ate_o_look(img, cfg), cfg, bordas)


def ate_o_look(img, cfg):
    """Etapas A, B e C2: do S-Log3 até o look, em DWG / DaVinci Intermediate."""
    escala = img.shape[1] / 2160.0     # raios em pixels do cor.json valem para 2160 de largura

    def on(nome):
        return cfg[nome].get("ligado", True)

    v = img
    if on("A1_to_arri"):   v = a1_to_arri(v, cfg["A1_to_arri"])
    if on("A2_to_dwg"):    v = a2_to_dwg(v, cfg["A2_to_dwg"])
    if on("B1_exposure"):  v = b1_exposure(v, cfg["B1_exposure"])
    if on("B2_balance"):   v = b2_balance(v, cfg["B2_balance"])
    if on("B3_contrast"):  v = b3_contrast(v, cfg["B3_contrast"])
    if on("B4_saturation"): v = b4_saturation(v, cfg["B4_saturation"])
    if on("B5_mixer"):     v = b5_mixer(v, cfg["B5_mixer"], escala)
    if on("B6_trim"):      v = b6_trim(v, cfg["B6_trim"], escala)
    if cfg.get("B7_luz", {}).get("ligado"): v = b7_luz(v, cfg["B7_luz"])
    # PW1..PW3, C1 e C5 do DaVinci são neutros
    if on("C2_film_look"): v = c2_film_look(v, cfg["C2_film_look"])
    return v


def bordas_e_saida(v, cfg, bordas=True):
    """Etapas C3, C4 (bordas) e D1 (saída)."""
    escala = v.shape[1] / 2160.0

    def on(nome):
        return cfg[nome].get("ligado", True)

    if bordas and on("C3_chromatic_aberration"):
        v = c3_chromatic_aberration(v, cfg["C3_chromatic_aberration"], cfg["mascara_M"], escala)
    if bordas and on("C4_radial_blur"):
        v = c4_radial_blur(v, cfg["C4_radial_blur"], cfg["mascara_M"], escala)
    return d1_odt(v, cfg["D1_odt"])


# ----------------------------------------------------------------------------
# Entrada e saída com ffmpeg
# ----------------------------------------------------------------------------
def _run(cmd, entrada=None):
    r = subprocess.run(cmd, input=entrada, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0:
        sys.exit("ffmpeg falhou:\n" + " ".join(cmd) + "\n" + r.stderr.decode(errors="replace")[-2000:])
    return r.stdout


def sondar(arquivo):
    j = json.loads(_run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", arquivo]))
    s = j["streams"][0]
    w, h = s["width"], s["height"]
    rot = 0
    for sd in s.get("side_data_list", []):
        rot = sd.get("rotation", rot)
    if abs(rot) in (90, 270):
        w, h = h, w
    return dict(w=w, h=h, fps=s["r_frame_rate"], n=int(s.get("nb_frames", 0)), pix_fmt=s.get("pix_fmt", ""))


def sondar_entrada(cfg):
    """sondar() do vídeo de entrada, já contando a rotação pedida em entrada.girar (clipe deitado sem marcação)."""
    info = sondar(cfg["entrada"]["arquivo"])
    if cfg["entrada"].get("girar"):
        info["w"], info["h"] = info["h"], info["w"]
    return info


def quadros_usados(cfg, info):
    """Quadros do clipe que valem para medir: os de entrada.trechos ([[início, fim], ...]) ou o clipe inteiro."""
    tr = cfg["entrada"].get("trechos")
    if not tr:
        return np.arange(info["n"])
    return np.unique(np.concatenate([np.arange(max(0, a), min(info["n"], b)) for a, b in tr]))


def _filtro_recorte(w, h, enq, usar):
    """Recorte do enquadramento (zoom). desloc_x/y: fração do quadro, centro do recorte."""
    if not usar or enq["zoom"] == 1 and enq["desloc_x"] == 0 and enq["desloc_y"] == 0:
        return ""
    cw, ch = w / enq["zoom"], h / enq["zoom"]
    x = (w - cw) / 2 + enq["desloc_x"] * w
    y = (h - ch) / 2 + enq["desloc_y"] * h
    return "crop=%.3f:%.3f:%.3f:%.3f:exact=1," % (cw, ch, x, y)


PRE = 4      # quadros lidos antes, para a média temporal ter vizinhos


def filtro_limpeza(cfg, info):
    """Limpeza de ruído no log, antes da cor (filtros do ffmpeg, no quadro como a câmera gravou). Duas partes:
    - luma: média com os quadros vizinhos só onde a diferença é de até ~2 códigos de 8 bits. Mão em movimento difere
      muito mais, então não deixa rastro. NUNCA fazer isso no croma: pele e camiseta preta diferem só ~5 códigos e a
      cor da mão fica arrastada na roupa.
    - área escura grande (luma desfocada abaixo de 'escuro'): média espacial do croma, preso perto do tom da própria
      área, e luma levemente suavizada. Olho, barba, cabelo e dedos não entram."""
    c = cfg.get("A0_limpeza", {})
    if not c.get("ligado"):
        return ""
    fx = cfg["entrada"]["faixa"]
    f422 = "422" in info.get("pix_fmt", "")
    fmt = "yuv422p12le" if f422 else "yuv420p12le"
    k = min(info["w"], info["h"]) / 1080.0
    v = "scale=in_range=%s:out_range=%s,format=%s" % (fx, fx, fmt)
    t = c["luma_temporal"]
    if t.get("ligado", True):
        v += ",atadenoise=p=1:s=%d:0a=%.4f:0b=%.4f" % (t["quadros"], t["limite"], t["limite"] * 3)
    r = c["area_escura"]
    if r.get("ligado", True) and r.get("u"):
        a, b = [int(round(x * 16)) for x in r["escuro"]]
        lim = lambda q: "clip(val\\,%d\\,%d)" % (q[0] * 16, q[1] * 16)
        v += (",split=3[s][x][m];[x]lutyuv=u='%s':v='%s',gblur=sigma=%.1f:planes=6,gblur=sigma=%.2f:planes=1[b];"
              "[m]extractplanes=y,gblur=sigma=%.1f,lut=c0='clip((%d-val)/%d\\,0\\,1)*4095',split[my][mm];"
              "[mm]scale=iw/2:%s:flags=area,setsar=1,split[mu][mv];[my][mu][mv]mergeplanes=0x001020:%s[k];[s][b][k]maskedmerge=planes=7"
              % (lim(r["u"]), lim(r["v"]), r["desfoque_px"] * k, max(0.1, r["luma_px"] * k), r["mascara_px"] * k, b, b - a, "ih" if f422 else "ih/2", fmt))
    return v + ","


def filtro_video(cfg, info, zoom):
    e = cfg["entrada"]
    girar = e["girar"] + "," if e.get("girar") else ""
    return (filtro_limpeza(cfg, info) + girar + _filtro_recorte(info["w"], info["h"], cfg["enquadramento"], zoom) +
            "scale=%d:%d:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=%s:in_range=%s:out_range=pc,format=rgb48le"
            % (info["w"], info["h"], e["matriz"], e["faixa"]))


def _de_bytes(b, w, h):
    return (np.frombuffer(b, dtype="<u2").reshape(h, w, 3).astype(F)) * F(1 / 65535.0)


def _para_bytes(img):
    return (np.clip(img, 0, 1) * F(65535.0) + F(0.5)).astype("<u2").tobytes()


def ler_quadro(cfg, n, zoom):
    info = sondar_entrada(cfg)
    num, den = map(int, info["fps"].split("/"))
    pre = min(n, PRE) if cfg.get("A0_limpeza", {}).get("ligado") else 0
    t = max(0.0, (n - pre - 0.5) * den / num)
    b = _run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.6f" % t, "-i", cfg["entrada"]["arquivo"],
              "-vf", filtro_video(cfg, info, zoom) + (",select=gte(n\\,%d)" % pre if pre else ""), "-frames:v", "1",
              "-f", "rawvideo", "-"])
    return _de_bytes(b, info["w"], info["h"])


def ler_imagem(arquivo, w=None, h=None, enq=None):
    """Lê um PNG (qualquer profundidade) como float32; opcionalmente recorta (zoom) e reduz."""
    info = sondar(arquivo)
    vf = _filtro_recorte(info["w"], info["h"], enq, True) if enq else ""
    w, h = w or info["w"], h or info["h"]
    vf += "scale=%d:%d:flags=%s,format=rgb48le" % (w, h, "area" if w < info["w"] else "lanczos")
    return _de_bytes(_run(["ffmpeg", "-v", "error", "-i", arquivo, "-vf", vf, "-f", "rawvideo", "-"]), w, h)


def gravar_png(img, arquivo, bits16=False):
    h, w = img.shape[:2]
    _run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", "%dx%d" % (w, h), "-i", "-",
          "-frames:v", "1", "-pix_fmt", "rgb48be" if bits16 else "rgb24", arquivo], entrada=_para_bytes(img))


def carregar(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def salvar(cfg, caminho):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
        f.write("\n")


# ----------------------------------------------------------------------------
# Estimativa do zoom (enquadramento) pela referência
# ----------------------------------------------------------------------------
def _cinza_normalizado(img):
    y = luma(img)
    y = y - desfoque_largo(y, 6)       # tira a diferença de exposição/contraste local
    return y / (np.sqrt(desfoque_largo(y * y, 6)) + 1e-4)


def _ncc(orig, ref, z, dx, dy, grade):
    h, w = ref.shape
    xx, yy = grade
    x = (xx - w / 2) / z + w / 2 + dx * w
    y = (yy - h / 2) / z + h / 2 + dy * h
    a = amostrar(orig[..., None], x, y)[:, 0]
    b = ref.ravel()
    return float(np.mean(a * b) / (np.sqrt(np.mean(a * a) * np.mean(b * b)) + 1e-9))


def estimar_zoom(cfg):
    ref_c = cfg["referencia"]
    melhor = (1.0, 0.0, 0.0)
    for w, zs, d, passo in ((135, np.arange(1.0, 1.7001, 0.02), 0.06, 0.01),
                            (270, None, 0.012, 0.004), (540, None, 0.004, 0.001)):
        h = w * 16 // 9
        o = _cinza_normalizado(processar(ler_imagem(ref_c["original"], w, h), cfg, bordas=False))
        r = _cinza_normalizado(ler_imagem(ref_c["davinci"], w, h))
        mg = int(h * 0.2), int(w * 0.2)   # compara o miolo: as bordas têm desfoque
        yy, xx = np.mgrid[mg[0]:h - mg[0], mg[1]:w - mg[1]].astype(F)
        rr = r[mg[0]:h - mg[0], mg[1]:w - mg[1]]
        grade = (xx.ravel(), yy.ravel())
        if zs is None:
            zs = np.arange(melhor[0] - 0.02, melhor[0] + 0.0201, 0.004 if w == 270 else 0.001)
        ds = np.arange(-d, d + 1e-9, passo)
        nota = -2
        z0, x0, y0 = melhor
        for _ in range(2):                # alterna zoom e deslocamento
            for z in zs:
                n = _ncc(o, rr, z, x0, y0, grade)
                if n > nota:
                    nota, z0 = n, float(z)
            for dx in ds:
                for dy in ds:
                    n = _ncc(o, rr, z0, melhor[1] + dx, melhor[2] + dy, grade)
                    if n > nota:
                        nota, x0, y0 = n, float(melhor[1] + dx), float(melhor[2] + dy)
        melhor = (z0, x0, y0)
        print("  largura %4d: zoom %.4f  desloc (%.4f, %.4f)  correlação %.4f" % (w, z0, x0, y0, nota))
    return melhor


# ----------------------------------------------------------------------------
# Calibração dos parâmetros sem fórmula pública
# ----------------------------------------------------------------------------
PARAMETROS = [  # (caminho no cor.json, mínimo, máximo)
    ("D1_odt.tom.exposicao_stops", -2.0, 2.0),
    ("D1_odt.tom.contraste", 0.7, 2.0),
    ("D1_odt.tom.ombro", 0.02, 6.0),
    ("D1_odt.tom.pico", 1.0, 100.0),
    ("D1_odt.tom.saturacao", 0.6, 1.5),
    ("D1_odt.tom.preto", -0.02, 0.05),
    ("D1_odt.tom.ganho_rgb.1", 0.7, 1.4),
    ("D1_odt.tom.ganho_rgb.2", 0.7, 1.4),
    ("C2_film_look.joelho_inicio", 0.30, 0.80),
    ("C2_film_look.joelho_limite", 0.55, 1.50),
    ("C2_film_look.densidade", 0.0, 1.0),
    ("C2_film_look.sat_escala", 0.3, 3.0),
]


def _chave(k):
    return int(k) if k.isdigit() else k


def _pegar(cfg, caminho):
    for k in caminho.split("."):
        cfg = cfg[_chave(k)]
    return cfg


def _por(cfg, caminho, v):
    ks = caminho.split(".")
    for k in ks[:-1]:
        cfg = cfg[_chave(k)]
    cfg[_chave(ks[-1])] = v


PARAMETROS_BORDAS = [
    ("C3_chromatic_aberration.escala_por_unidade", -0.02, 0.02),
    ("C3_chromatic_aberration.px_por_unidade_desfoque", 0.0, 25.0),
    ("C4_radial_blur.escala_por_unidade", 0.0, 0.5),
    ("C4_radial_blur.zona_inicio", 0.05, 0.6),
    ("C4_radial_blur.zona_fim", 0.2, 0.95),
    ("C4_radial_blur.zona_peso", 0.3, 5.0),
    ("mascara_M.borda", 0.04, 0.3),
]


def par_de_referencia(cfg, w=540, bordas=False):
    """Original (com o zoom estimado) e referência, reduzidos, e a região comparada:
    o centro (dentro da elipse da máscara M) ou, com bordas=True, o lado de fora dela."""
    h = w * 16 // 9
    o = ler_imagem(cfg["referencia"]["original"], w, h, cfg["enquadramento"])
    r = ler_imagem(cfg["referencia"]["davinci"], w, h)
    if bordas:
        return ate_o_look(o, cfg), r, None
    m, _, _ = mascara_m(h, w, cfg["mascara_M"])
    return o, r, m == 0


def diferenca(cfg, par):
    o, r, centro = par
    if centro is None:                    # bordas: 'o' já está processado até o look
        m0 = dict(cfg["mascara_M"], borda=0.1)
        fora = mascara_m(r.shape[0], r.shape[1], m0)[0] > 0
        d = (bordas_e_saida(o, cfg) - r)[fora] * 255.0
    else:
        d = (processar(o, cfg, bordas=False) - r)[centro] * 255.0
    return np.abs(d).mean(axis=0), d.mean(axis=0)


def _nelder_mead(f, x0, passo, iteracoes):
    n = len(x0)
    pts = [np.array(x0, dtype=np.float64)]
    for i in range(n):
        p = pts[0].copy()
        p[i] += passo[i]
        pts.append(p)
    val = [f(p) for p in pts]
    for _ in range(iteracoes):
        o = np.argsort(val)
        pts, val = [pts[i] for i in o], [val[i] for i in o]
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1])
        fr = f(xr)
        if fr < val[0]:
            xe = c + 2 * (c - pts[-1])
            fe = f(xe)
            pts[-1], val[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < val[-2]:
            pts[-1], val[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c)
            fc = f(xc)
            if fc < val[-1]:
                pts[-1], val[-1] = xc, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (p - pts[0]) for p in pts[1:]]
                val = [val[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(val))
    return pts[i], val[i]


def calibrar(cfg, par, iteracoes=500, rodadas=3, quieto=False, PARAMETROS=PARAMETROS):

    def aplicar(x):
        for (cam, a, b), v in zip(PARAMETROS, x):
            _por(cfg, cam, float(np.clip(v, 0, 1) * (b - a) + a))

    def perda(x):
        aplicar(x)
        fora = float(np.sum(np.maximum(x - 1, 0) + np.maximum(-x, 0)))
        return float(diferenca(cfg, par)[0].mean()) + 50 * fora

    x = np.array([(_pegar(cfg, c) - a) / (b - a) for (c, a, b) in PARAMETROS])
    for i in range(rodadas):               # reinicia o simplex para escapar de mínimos rasos
        x, v = _nelder_mead(perda, x, [0.08 / (i + 1)] * len(x), iteracoes)
        if not quieto:
            print("  rodada %d: diferença média %.3f" % (i + 1, v))
    aplicar(x)
    for cam, _, _ in PARAMETROS:
        _por(cfg, cam, round(_pegar(cfg, cam), 5))
    return cfg


# ----------------------------------------------------------------------------
# Comandos
# ----------------------------------------------------------------------------
def _marcas(cfg):
    g = cfg["D1_odt"]["gama"]
    return ["-color_primaries", "bt709", "-color_trc", "bt709" if g == "rec709a" else "iec61966-2-1",
            "-colorspace", "bt709", "-color_range", "tv"]


_CFG = None


def _iniciar(cfg):
    global _CFG
    _CFG = cfg


def _trabalho(b_w_h):
    b, w, h, n = b_w_h
    return _para_bytes(processar(_de_bytes(b, w, h), _CFG, n=n))


def cmd_video(cfg, args):
    import multiprocessing as mp
    if not args.prova:
        exigir_conferencia(cfg)
    ent, sai = cfg["entrada"]["arquivo"], cfg["saida"]
    info = sondar_entrada(cfg)
    w, h = info["w"], info["h"]
    num, den = map(int, info["fps"].split("/"))
    q0 = args.inicio
    salto = ["-ss", "%.6f" % max(0.0, (q0 - 0.5) * den / num)] if q0 else []
    destino = args.saida or sai["arquivo"]
    zoom = cfg["enquadramento"]["aplicar_no_video"]
    lim = ["-frames:v", str(args.quadros)] if args.quadros else []
    leitor = subprocess.Popen(["ffmpeg", "-v", "error"] + salto + ["-i", ent] + lim +
                              ["-vf", filtro_video(cfg, info, zoom), "-f", "rawvideo", "-"],
                              stdout=subprocess.PIPE)
    dur = ["-shortest"] if args.quadros else []
    escritor = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", "%dx%d" % (w, h),
         "-r", info["fps"], "-i", "-"] + (["-ss", "%.6f" % (q0 * den / num)] if q0 else []) + ["-i", ent, "-map", "0:v", "-map", "1:a?",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=" + sai["pix_fmt"] +
         ",setparams=color_primaries=bt709:color_trc=%s:colorspace=bt709:range=tv" % _marcas(cfg)[3],
         "-c:v", sai["codec"]] + sai["opcoes_do_codec"] + _marcas(cfg) + ["-c:a", "copy"] + dur + [destino],
        stdin=subprocess.PIPE)
    nproc = args.processos or sai.get("processos", 6)
    tam = w * h * 6
    total = args.quadros or info["n"] - q0
    t0, feitos, lidos, fila = time.time(), 0, 0, []
    with mp.Pool(nproc, initializer=_iniciar, initargs=(cfg,)) as pool:
        fim = False
        while not fim or fila:
            while not fim and len(fila) < nproc * 2:
                b = leitor.stdout.read(tam)
                if len(b) < tam:
                    fim = True
                    break
                fila.append(pool.apply_async(_trabalho, ((b, w, h, q0 + lidos),)))
                lidos += 1
            if fila:
                escritor.stdin.write(fila.pop(0).get())
                feitos += 1
                if feitos % 10 == 0 or feitos == total:
                    dt = time.time() - t0
                    print("\r  %d/%d quadros  %.2f q/s  faltam %.0f min " %
                          (feitos, total, feitos / dt, (total - feitos) / (feitos / dt) / 60), end="", flush=True)
    escritor.stdin.close()
    if escritor.wait() != 0 or leitor.wait() != 0 or feitos < total:
        sys.exit("Falhou: %d de %d quadros gravados em %s" % (feitos, total, destino))
    print("\nGravado:", destino)


def cmd_quadro(cfg, args):
    img = processar(ler_quadro(cfg, args.n, cfg["enquadramento"]["aplicar_na_comparacao"]), cfg, n=args.n)
    saida = args.saida or os.path.join(AQUI, "cor_quadro_%d.png" % args.n)
    gravar_png(img, saida)
    print("Gravado:", saida)


def cmd_zoom(cfg, args):
    print("Estimando o zoom pela referência...")
    z, dx, dy = estimar_zoom(cfg)
    cfg["enquadramento"].update(zoom=round(z, 4), desloc_x=round(dx, 4), desloc_y=round(dy, 4))
    salvar(cfg, args.config)
    print("Zoom %.3f (%.1f%%), deslocamento x %.2f%%, y %.2f%% do quadro. Gravado em %s."
          % (z, z * 100, dx * 100, dy * 100, args.config))


def cmd_calibrar(cfg, args):
    if args.bordas:
        print("Calibrando as bordas (fora da elipse da máscara M): C3, C4 e a suavidade da máscara.")
        par, lista = par_de_referencia(cfg, 540, bordas=True), PARAMETROS_BORDAS
    else:
        print("Calibrando o centro (dentro da elipse da máscara M): mapeamento de tom e Film Look.")
        par, lista = par_de_referencia(cfg), PARAMETROS
    a0, s0 = diferenca(cfg, par)
    print("Antes : diferença média absoluta R %.2f  G %.2f  B %.2f   (com sinal: %+.2f %+.2f %+.2f)  [0-255]"
          % (*a0, *s0))
    calibrar(cfg, par, iteracoes=args.iteracoes, PARAMETROS=lista)
    a1, s1 = diferenca(cfg, par)
    print("Depois: diferença média absoluta R %.2f  G %.2f  B %.2f   (com sinal: %+.2f %+.2f %+.2f)  [0-255]"
          % (*a1, *s1))
    salvar(cfg, args.config)
    print("Parâmetros calibrados gravados em", args.config)


# ----------------------------------------------------------------------------
# Exposição automática pela pele do rosto
# ----------------------------------------------------------------------------
def detectar_rostos(arquivos):
    """Rostos de cada imagem pelo framework Vision do macOS (scripts/rostos.swift).
    Devolve uma lista de caixas (x0, x1, y0, y1 em fração do quadro) por imagem, ou None se não houver como detectar."""
    import shutil
    roteiro = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rostos.swift")
    if not (shutil.which("swift") and os.path.exists(roteiro)):
        det = detector_yunet()
        return None if det is None else [rostos_yunet(det, ler_imagem(a)) for a in arquivos]
    saida = []
    for a in arquivos:
        r = subprocess.run(["swift", roteiro, a], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if r.returncode != 0:
            return None
        saida.append([tuple(map(float, l.split())) for l in r.stdout.decode().splitlines() if l.strip()])
    return saida


def detector_yunet():
    """Detector de rostos do OpenCV (assets/yunet.onnx), para máquinas sem o Vision do macOS."""
    try:
        import cv2
    except ImportError:
        return None
    modelo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "yunet.onnx")
    return cv2.FaceDetectorYN.create(modelo, "", (320, 320), 0.6, 0.3, 50) if os.path.exists(modelo) else None


def rostos_yunet(det, img):
    """Caixas (x0, x1, y0, y1 em fração) dos rostos inteiros; rosto cortado pela borda não serve de medida."""
    h, w = img.shape[:2]
    det.setInputSize((w, h))
    _, f = det.detect((np.clip(img[..., ::-1], 0, 1) * 255).astype(np.uint8).copy())
    cx = [(r[0] / w, (r[0] + r[2]) / w, r[1] / h, (r[1] + r[3]) / h) for r in (f if f is not None else [])]
    # a caixa do YuNet inclui testa e queixo: fica o miolo, sem cabelo nem fundo
    return [tuple(float(v) for v in (a + (b - a) * .12, b - (b - a) * .12, c + (d - c) * .12, d - (d - c) * .12))
            for a, b, c, d in cx if a > 0 and b < 1 and c > 0 and d < 1]


def _pele_dos_rostos(bruto, cfg, caixas, ea):
    """Máscaras (uma por rosto) só com pele bem exposta: dentro da caixa do rosto, com matiz de pele,
    sem pixels estourados na gravação e sem os extremos (brilho especular, sombra funda, barba)."""
    h, w = bruto.shape[:2]
    c0 = json.loads(json.dumps(cfg))
    for k in ("B1_exposure", "B2_balance", "B3_contrast", "B4_saturation", "B5_mixer", "B6_trim", "C2_film_look"):
        c0[k]["ligado"] = False
    di = ate_o_look(bruto, c0)
    pele = mascara_pele(di, dict(cfg["B5_mixer"]["skin"], luma_min=-1.0), w / 2160.0) > 0.6
    pele &= bruto.max(axis=-1) < ea["corte_clipping"]
    y = luma(di)
    mascaras = []
    for (x0, x1, y0, y1) in caixas:
        dx, dy = (x1 - x0) * ea["margem_do_rosto"], (y1 - y0) * ea["margem_do_rosto"]
        sl = (slice(max(0, int((y0 - 2 * dy) * h)), min(h, int((y1 + dy) * h))),
              slice(max(0, int((x0 - dx) * w)), min(w, int((x1 + dx) * w))))
        m = np.zeros((h, w), dtype=bool)
        mm = pele[sl]
        if mm.sum() >= 50:
            lo, hi = np.percentile(y[sl][mm], ea["percentis"])
            m[sl] = mm & (y[sl] >= lo) & (y[sl] <= hi)
            mascaras.append(m)
    return mascaras


def _amostras(cfg, args):
    """Quadros amostrados do clipe (reduzidos), com as máscaras de pele de cada rosto e a dos brancos."""
    ea, ba = cfg["exposicao_automatica"], cfg["balanco_automatico"]
    info = sondar_entrada(cfg)
    pasta = args.pasta or os.path.join(AQUI, "cor_prova")
    os.makedirs(pasta, exist_ok=True)
    n = ea["amostras"]
    us = quadros_usados(cfg, info)
    quadros = sorted(set(int(us[int(round(i * (len(us) - 1) / max(n - 1, 1)))]) for i in range(n)))
    passo = max(1, info["w"] // 540)
    brutos = [ler_quadro(cfg, q, False)[::passo, ::passo].copy() for q in quadros]
    guardado = os.path.join(pasta, "rostos.json")
    if args.rostos:
        caixas = [[tuple(map(float, r.split(","))) for r in args.rostos.split(";")]] * len(brutos)
    elif os.path.exists(guardado) and carregar(guardado).get("quadros") == quadros:
        caixas = carregar(guardado)["caixas"]
    else:
        arqs = []
        for q, b in zip(quadros, brutos):
            arqs.append(os.path.join(pasta, "exposicao_%05d.png" % q))
            gravar_png(processar(b, cfg, bordas=False), arqs[-1])
        caixas = detectar_rostos(arqs)
        if caixas is None:
            sys.exit("Sem detector de rostos nesta máquina. Olhe %s e passe as caixas dos rostos:\n"
                     "  --rostos \"x0,x1,y0,y1;x0,x1,y0,y1\"  (frações do quadro, 0 a 1)" % arqs[len(arqs) // 2])
        salvar(dict(quadros=quadros, caixas=caixas), guardado)
    c0 = json.loads(json.dumps(cfg))
    for k in ("B1_exposure", "B2_balance", "B3_contrast", "B4_saturation", "B5_mixer", "B6_trim", "C2_film_look"):
        c0[k]["ligado"] = False
    amostras = []
    for q, b, cx in zip(quadros, brutos, caixas):
        ms = _pele_dos_rostos(b, cfg, cx, ea)
        # brancos do local: claros, quase sem croma, não estourados e fora da pele
        di = ate_o_look(b, c0)
        y, cb, cr = _ycbcr(di)
        ok = b.max(axis=-1) < ea["corte_clipping"]
        br = ok & (np.hypot(cb, cr) < ba["brancos_croma_max"]) & (y >= np.percentile(y[ok], ba["brancos_percentil_luma"]))
        # nada com matiz de pele (mãos, braços, madeira, tecidos bege) conta como branco
        br &= mascara_pele(di, dict(cfg["B5_mixer"]["skin"], luma_min=-1.0, sat_min=ba["brancos_croma_max"] * 0.5),
                           b.shape[1] / 2160.0) < 0.2
        amostras.append((q, b, ms, br if br.mean() >= ba["brancos_area_min"] else None))
    return amostras, pasta


def _conferencia(cfg, amostras, pasta):
    q, bq, ms, br = amostras[len(amostras) // 2]
    vis = processar(bq, cfg, bordas=False, n=q)
    if br is not None:
        vis[br] = vis[br] * F(0.5) + np.array([0.1, 0.25, 0.6], dtype=F)
    if ms:
        sel = np.any(ms, axis=0)
        vis[sel] = vis[sel] * F(0.4) + np.array([0, 0.6, 0.1], dtype=F)
    conf = os.path.join(pasta, "selecao_pele_e_brancos.png")
    gravar_png(vis, conf)
    print("Conferência (quadro %d; verde = pele medida, azul = brancos medidos): %s" % (q, conf))


def cmd_exposicao(cfg, args, amostras=None):
    """Define B1 (stops) para a pele dos rostos cair no alvo, medido na imagem final em IRE.
    Só a pele dos rostos entra na conta; luzes, reflexos e áreas estouradas ficam de fora."""
    ea = cfg["exposicao_automatica"]
    solto = amostras is None
    if solto:
        amostras, pasta = _amostras(cfg, args)
    com_rosto = [a for a in amostras if a[2]]
    if not com_rosto:
        sys.exit("Nenhum rosto com pele mensurável: a exposição não foi definida.\n"
                 "Passe as caixas dos rostos com --rostos, ou, se o clipe não tem rosto, defina B1_exposure.stops\n"
                 "à mão no json e ponha \"automatica\": false.")

    def medir(stops):
        c = json.loads(json.dumps(cfg))
        c["B1_exposure"]["stops"] = stops
        return [[float(luma(processar(b, c, bordas=False, n=q))[m].mean() * 100) for m in ms] for q, b, ms, _ in com_rosto]

    def media(v):
        return float(np.mean([x for f in v for x in f]))

    atual = cfg["B1_exposure"]["stops"]
    antes = medir(atual)
    a, b = -8.0, 8.0
    for _ in range(16):                      # a pele sobe sempre com a exposição: bisseção
        m = (a + b) / 2
        if media(medir(m)) < ea["alvo_pele_ire"]:
            a = m
        else:
            b = m
    novo = round((a + b) / 2 / ea["passo_stops"]) * ea["passo_stops"]
    depois = medir(novo)
    lo, hi = ea["faixa_pele_ire"]
    print("Exposição - pele dos rostos na imagem final (IRE), sem contar luzes, reflexos e áreas estouradas:")
    for (q, _, _, _), x, y in zip(com_rosto, antes, depois):
        print("  quadro %5d: %s  ->  %s" % (q, " ".join("%.1f" % v for v in x), " ".join("%.1f" % v for v in y)))
    print("  média: %.1f IRE com B1 %+.2f  ->  %.1f IRE com B1 %+.2f   (alvo %.1f, faixa %.0f a %.0f)"
          % (media(antes), atual, media(depois), novo, ea["alvo_pele_ire"], lo, hi))
    fora = [v for f in depois for v in f if not lo <= v <= hi]
    if fora:
        print("  Atenção: %d medição(ões) de rosto fora da faixa (rostos com iluminação muito diferente entre si)." % len(fora))
    if args.simular:
        print("  Simulação: B1 não foi gravado.")
        return
    cfg["B1_exposure"]["stops"] = novo
    cfg["B1_exposure"]["medida"] = True
    salvar(cfg, args.config)
    print("  B1_exposure.stops = %+.2f gravado em %s" % (novo, args.config))
    if solto:
        _conferencia(cfg, amostras, pasta)


def cmd_balanco(cfg, args, amostras=None):
    """Define o balanço de branco (temperatura/tint) no nó B2 "Balance": ganhos por canal em luz
    linear, nas primárias do DaVinci Wide Gamut. Prioridade 1: a pele dos rostos com matiz natural
    (dentro da faixa do alvo). Prioridade 2: os brancos do local (paredes, teto, objetos) neutros."""
    ba = cfg["balanco_automatico"]
    solto = amostras is None
    if solto:
        amostras, pasta = _amostras(cfg, args)
    tem_pele = any(a[2] for a in amostras)
    tem_branco = any(a[3] is not None for a in amostras)
    if not (tem_pele or tem_branco):
        sys.exit("Sem pele de rosto e sem brancos mensuráveis: o balanço não foi definido.\n"
                 "Defina B2_balance.ganho_rgb à mão e ponha \"automatico\": false.")

    def medir(r, b):
        c = json.loads(json.dumps(cfg))
        c["B2_balance"]["ganho_rgb"] = [2.0 ** r, 1.0, 2.0 ** b]
        matizes, brancos = [], []
        for q, bruto, ms, br in amostras:
            _, cb, cr = _ycbcr(processar(bruto, c, bordas=False, n=q))
            matizes += [float(np.degrees(np.arctan2(cr[m].mean(), cb[m].mean()))) for m in ms]
            if br is not None:
                brancos.append((float(cb[br].mean()) * 255, float(cr[br].mean()) * 255))
        return matizes, brancos

    def custo(x):
        matizes, brancos = medir(x[0], x[1])
        k = ba["peso_regularizacao"] * (x[0] ** 2 + x[1] ** 2)
        if matizes:                           # pele: só conta o que passa da faixa natural
            d = max(0.0, abs(float(np.mean(matizes)) - ba["alvo_matiz_pele"]) - ba["tolerancia_matiz_pele"])
            k += ba["peso_pele"] * d * d
        if brancos:
            k += ba["peso_brancos"] * float(np.mean([u * u + v * v for u, v in brancos]))
        return k

    g0 = cfg["B2_balance"].get("ganho_rgb", [1, 1, 1])
    x0 = [math.log2(g0[0] / g0[1]), math.log2(g0[2] / g0[1])]
    m0, b0 = medir(*x0)
    lim = ba["limite_stops"]
    x, _ = _nelder_mead(lambda v: custo(np.clip(v, -lim, lim)), [0.0, 0.0], [0.08, 0.08], ba["iteracoes"])
    x = np.clip(x, -lim, lim)
    m1, b1 = medir(*x)
    ganho = [round(2.0 ** float(x[0]), 4), 1.0, round(2.0 ** float(x[1]), 4)]
    print("Balanço (nó B2, ganhos em luz linear no DaVinci Wide Gamut):")
    if m0:
        print("  matiz da pele: %.1f graus  ->  %.1f graus   (natural: %.0f a %.0f)" % (
            np.mean(m0), np.mean(m1), ba["alvo_matiz_pele"] - ba["tolerancia_matiz_pele"],
            ba["alvo_matiz_pele"] + ba["tolerancia_matiz_pele"]))
    else:
        print("  sem rosto mensurável: balanço só pelos brancos.")
    if b0:
        f = lambda v: float(np.mean([math.hypot(*p) for p in v]))
        print("  desvio dos brancos do neutro: %.1f  ->  %.1f   (0 = neutro, escala 0-255)" % (f(b0), f(b1)))
    else:
        print("  sem brancos mensuráveis: balanço só pela pele.")
    print("  ganho R %.3f  G 1.000  B %.3f" % (ganho[0], ganho[2]))
    if args.simular:
        print("  Simulação: B2 não foi gravado.")
        return
    cfg["B2_balance"]["ganho_rgb"] = ganho
    cfg["B2_balance"]["medido"] = True
    salvar(cfg, args.config)
    print("  B2_balance.ganho_rgb gravado em %s" % args.config)
    if solto:
        _conferencia(cfg, amostras, pasta)


# ----------------------------------------------------------------------------
# Câmera parada ou andando; luz igual ou mudando
# ----------------------------------------------------------------------------
def cmd_camera(cfg, args):
    """Decide o modo da exposição com poucas amostras, olhando o FUNDO (o rosto muda de brilho só por se mexer):
    câmera e luz paradas = 'fixo' (um ajuste só); câmera andando ou luz mudando = 'curva'. Grava modo, motivo e medidas."""
    c = cfg["exposicao_por_quadro"]
    info = sondar_entrada(cfg)
    us = quadros_usados(cfg, info)
    qs = sorted({int(us[int(round(i))]) for i in np.linspace(0, len(us) - 1, c.get("amostras_camera", 9))})
    semlimpeza = dict(cfg, A0_limpeza=dict(ligado=False))
    passo = max(1, info["w"] // 540)
    slog = slog2_para_linear if cfg["A1_to_arri"].get("curva_de_entrada") == "slog2" else slog3_para_linear
    Y, L = [], []
    for q in qs:
        x = ler_quadro(semlimpeza, q, False)
        h, w = [v // passo * passo for v in x.shape[:2]]
        x = x[:h, :w].reshape(h // passo, passo, w // passo, passo, 3).mean((1, 3))
        Y.append(luma(x))
        L.append(np.log2(np.maximum(luma(slog(x)), 0.005)))
    Y, L = np.array(Y), np.array(L)
    b = Y.shape[2] // 18                      # blocos de ~30 px em 540
    nl, nc = Y.shape[1] // b, Y.shape[2] // b
    corta = lambda a: a[:, :nl * b, :nc * b].reshape(len(a), nl, b, nc, b).transpose(0, 1, 3, 2, 4).reshape(len(a), nl, nc, b * b)
    B, G = corta(Y), corta(L)
    textura = B.std(-1).min(0) > 0.012        # bloco com desenho: só ele mostra deslocamento
    z = (B - B.mean(-1, keepdims=True)) / (B.std(-1, keepdims=True) + 1e-6)
    ref = np.median(z, axis=0)
    ref = (ref - ref.mean(-1, keepdims=True)) / (ref.std(-1, keepdims=True) + 1e-6)
    igual = (z * ref).mean(-1).min(0) > 0.9   # mesmo desenho no mesmo lugar em todas as amostras
    parte = float((igual & textura).sum() / max(1, textura.sum()))
    fixa = parte >= c.get("fundo_parado_minimo", 0.25) and (igual & textura).sum() >= 8
    var = None
    if fixa:
        g = G[:, igual & textura].mean(-1)
        f = np.median(g - np.median(g, axis=0), axis=1)      # cada bloco contra ele mesmo: sombra da pessoa em parte do fundo não conta
        var = float(np.ptp(f))
        c["blocos_fundo"] = [[int(i), int(j)] for i, j in np.argwhere(igual & textura)]
    if fixa and var <= c.get("luz_parada_stops", 0.12):
        modo, motivo = "fixo", "câmera parada (%.0f%% do fundo com desenho igual no mesmo lugar) e luz parada (fundo varia %.2f ponto)" % (parte * 100, var)
    elif fixa:
        modo, motivo = "curva", "câmera parada, mas a luz muda: o fundo varia %.2f ponto" % var
    else:
        modo, motivo = "curva", "câmera andando: só %.0f%% do fundo com desenho fica no mesmo lugar" % (parte * 100)
    c.update(modo=modo, motivo=motivo, amostras_do_modo=qs, base_curva="fundo" if fixa else "rosto")
    if modo == "fixo":
        c.update(ligado=False, medida=False, quadros=[], desvio_stops=[])
    print("Modo da exposição: %s - %s" % (modo, motivo))
    if not args.simular:
        salvar(cfg, args.config)


# ----------------------------------------------------------------------------
# Área escura, ruído e decisão conjunta de rosto, claros e pretos
# ----------------------------------------------------------------------------
def area_escura(bruto, cfg):
    """Máscara das áreas escuras grandes (roupa preta), pelo código do bruto já desfocado."""
    r = cfg["A0_limpeza"]["area_escura"]
    k = bruto.shape[1] / 1080.0
    return desfoque_largo(luma(bruto), r["mascara_px"] * k) * 255 < r["escuro"][0]


def _definir_escuro(cfg):
    """Limite da área escura no código do bruto, a partir da exposição medida: ~2,3 pontos abaixo do rosto já exposto.
    Código fixo não serve: a mesma camiseta preta cai em códigos diferentes em cada câmera e gravação."""
    r = cfg["A0_limpeza"]["area_escura"]
    slog = slog2_para_linear if cfg["A1_to_arri"].get("curva_de_entrada") == "slog2" else slog3_para_linear
    cod = np.linspace(0.05, 1, 4000, dtype=F)
    ganho = 2.0 ** cfg["B1_exposure"]["stops"]
    r["escuro"] = [round(float(np.interp(v / ganho, slog(cod), cod)) * 255, 1) for v in r["luz_exposta"]]
    print("Área escura: abaixo do código %.1f (8 bits) no bruto." % r["escuro"][0])


def _medir_limpeza(cfg, amostras):
    """Tom do croma da área escura, para a limpeza prender o ruído perto dele. Roupas escuras de cores diferentes
    ficam só com a média temporal, porque prender o croma mudaria a cor delas."""
    r = cfg["A0_limpeza"]["area_escura"]
    us, vs = [], []
    for _, b, _, _ in amostras:
        m = area_escura(b, cfg)
        if m.mean() < r["area_minima"]:
            continue
        y, u, v = _ycbcr(b)
        us.append(desfoque_largo(u, 6)[m] * 255 + 128)
        vs.append(desfoque_largo(v, 6)[m] * 255 + 128)
    r["u"], r["v"] = [], []
    if not us:
        print("Limpeza: sem área escura grande; só a média temporal de luma.")
        return
    us, vs = np.concatenate(us), np.concatenate(vs)
    esp = max(np.ptp(np.percentile(us, [5, 95])), np.ptp(np.percentile(vs, [5, 95])))
    if esp > r["espalhamento_max"]:
        print("Limpeza: a área escura tem mais de uma cor (%.1f códigos); o croma não é preso." % esp)
        return
    for k, q in (("u", us), ("v", vs)):
        c = float(np.median(q))
        r[k] = [round(c - r["folga"], 2), round(c + r["folga"], 2)]
    print("Limpeza: croma da área escura preso em U %s, V %s (códigos de 8 bits)." % (r["u"], r["v"]))


def _salto(x, k=5):
    """Maior mudança de tom entre os k quadros antes e os k depois, e o quadro (posição) em que ela cai."""
    if len(x) < 2 * k:
        return 0.0, 0
    c = np.cumsum(np.concatenate([[0.0], x]))
    m = (c[k:] - c[:-k]) / k
    d = np.abs(m[k:] - m[:-k])
    return float(d.max()), int(d.argmax()) + k


def ler_tom(cfg):
    """Croma médio da área escura em TODOS os quadros usados, no log e reduzido. A troca de tom dura às vezes 3 quadros:
    poucas amostras não pegam. Devolve o primeiro quadro e as listas U e V (códigos de 8 bits; NaN sem área escura)."""
    info = sondar_entrada(cfg)
    us = quadros_usados(cfg, info)
    num, den = map(int, info["fps"].split("/"))
    a, b, fx = int(us[0]), int(us[-1]), cfg["entrada"]["faixa"]
    h = 240
    w = int(round(h * info["w"] / info["h"] / 2)) * 2
    girar = cfg["entrada"]["girar"] + "," if cfg["entrada"].get("girar") else ""
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-ss", "%.6f" % max(0.0, (a - 0.5) * den / num),
                          "-i", cfg["entrada"]["arquivo"], "-an", "-frames:v", str(b - a + 1), "-vf",
                          "%sscale=%d:%d:flags=area:in_range=%s:out_range=%s,format=yuv444p12le" % (girar, w, h, fx, fx),
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    lim, U, V = cfg["A0_limpeza"]["area_escura"]["escuro"][0], [], []
    while len(x := p.stdout.read(w * h * 6)) == w * h * 6:
        y, u, v = np.frombuffer(x, "<u2").reshape(3, h, w) / 16.0
        m = y < lim
        for e in (0, 1):
            m = m & np.roll(m, 1, e) & np.roll(m, -1, e)
        bom = m.sum() > 50
        U.append(u[m].mean() if bom else np.nan)
        V.append(v[m].mean() if bom else np.nan)
    p.wait()
    return a, np.array(U), np.array(V), us[us < a + len(U)]


def _maior_salto(cfg, a, x, us):
    """Maior salto dentro de cada trecho usado (a emenda entre trechos não conta)."""
    r = (0.0, a)
    for t in np.split(us, np.nonzero(np.diff(us) > 1)[0] + 1):
        y = x[t - a]
        if np.isfinite(y).all():
            d, i = _salto(y)
            r = max(r, (d, int(t[i])) if len(t) > i else (d, int(t[-1])))
    return r


def cmd_tom(cfg, args):
    """O preto muda de tom no meio do take? Mede todos os quadros e, com câmera parada, grava a correção de cada um."""
    c = cfg.setdefault("A0_tom_do_preto", {})
    c.update(ligado=False, medido=True, inicio=0, du=[], dv=[])
    a, U, V, us = ler_tom(cfg)
    if not np.isfinite(V[us - a]).any():
        c.update(salto=None, salto_final=None)
        print("Tom do preto: sem área escura para medir.")
        return args.simular or salvar(cfg, args.config)
    (sv, qv), (su, qu) = _maior_salto(cfg, a, V, us), _maior_salto(cfg, a, U, us)
    entre = max(float(np.ptp(x)) for x in [[np.nanmedian(p[t - a]) for t in np.split(us, np.nonzero(np.diff(us) > 1)[0] + 1)
                                           if np.isfinite(p[t - a]).any()] for p in (U, V)])
    pior = max(sv, su, entre if cfg["exposicao_por_quadro"].get("modo") == "fixo" else 0)
    c.update(salto=round(max(sv, su), 2), quadro_do_salto=qv if sv >= su else qu, entre_trechos=round(entre, 2), salto_final=round(pior, 2))
    if pior <= c["salto_max"]:
        print("Tom do preto: estável em %d quadros (maior salto %.2f código, entre trechos %.2f; limite %.2f)." % (len(us), max(sv, su), entre, c["salto_max"]))
    elif cfg["exposicao_por_quadro"].get("modo") != "fixo":
        print("Tom do preto: salto de %.2f código no quadro %d, com câmera andando: não corrijo sozinho." % (pior, c["quadro_do_salto"]))
    else:
        d = []
        for x in (U, V):
            alvo = float(np.nanmedian(x[us - a]))          # o estado mais comum do take
            d.append(np.round(np.nan_to_num(alvo - _mediana_movel(x, 3)), 3))
        c.update(ligado=True, inicio=a, du=[float(x) for x in d[0]], dv=[float(x) for x in d[1]])
        fim = [_maior_salto(cfg, a, x + y, us)[0] for x, y in zip((U, V), d)]
        c["salto_final"] = round(max(fim), 2)
        print("Tom do preto: a câmera troca o tom (salto de %.2f código no quadro %d). Corrigido quadro a quadro: sobra %.2f." % (max(sv, su, entre), c["quadro_do_salto"], max(fim)))
    if not args.simular:
        salvar(cfg, args.config)


def _claros(img, bruto, corte):
    """Nível dos claros: percentil 98 da imagem levemente desfocada, sem luminárias e reflexos estourados na gravação."""
    k = img.shape[1] / 1080.0
    estouro = desfoque_largo((bruto.max(-1) > corte).astype(F), 8 * k) > 0.01
    y = desfoque_largo(luma(img), 2 * k) * 100
    return float(np.percentile(y[~estouro], 98))


def cmd_luzes(cfg, args, amostras):
    """Rosto, claros e pretos decididos juntos, na imagem final com as bordas:
    1) B1 leva o rosto ao alvo; 2) 'claros.fator' baixa a parede até o alvo dela; se nem no fator mínimo couber, o B1
    desce, até o piso do rosto; 3) 'pretos.forca' assenta a roupa preta."""
    ea, b7 = cfg["exposicao_automatica"], cfg["B7_luz"]
    com = [a for a in amostras if a[2]]
    escuras = [(q, b, area_escura(b, cfg)) for q, b, _, _ in amostras]
    escuras = [x for x in escuras if x[2].mean() >= cfg["A0_limpeza"]["area_escura"]["area_minima"]]
    if not com:
        sys.exit("Nenhum rosto mensurável: passe --rostos, ou copie a exposição da cena vizinha e ponha automatica: false.")
    lim = cfg["verificacao"]

    def rosto():
        return float(np.mean([luma(processar(b, cfg, n=q))[m].mean() * 100 for q, b, ms, _ in com for m in ms]))

    def claros():
        return float(np.mean([_claros(processar(b, cfg, n=q), b, ea["corte_clipping"]) for q, b, _, _ in amostras]))

    def pretos():
        return float(np.mean([np.median(luma(processar(b, cfg, n=q))[m]) * 100 for q, b, m in escuras]))

    def achar(grava, medir, alvo, lo, hi, passos=9):
        for _ in range(passos):              # medir() cresce com o valor
            m = (lo + hi) / 2
            grava(m)
            lo, hi = (m, hi) if medir() < alvo else (lo, m)
        return (lo + hi) / 2

    sb = lambda v: cfg["B1_exposure"].__setitem__("stops", v)
    sc = lambda v: b7["claros"].__setitem__("fator", v)
    sp = lambda v: b7["pretos"].__setitem__("forca", -v)
    alvo = ea["alvo_pele_ire"]
    for _ in range(12):
        sc(1.0)
        sb(round(achar(sb, rosto, alvo, -4, 6) / 0.05) * 0.05)
        if claros() > lim["claros_alvo"]:
            sc(round(achar(sc, claros, lim["claros_alvo"], b7["claros"]["fator_minimo"], 1.0, 7), 2))
        if claros() <= lim["claros_alvo"] + 0.5 or alvo <= ea["faixa_pele_ire"][0] + 1:
            break
        alvo -= 0.5
    sp(0)
    if escuras and pretos() > lim["pretos_alvo"]:
        sp(round(achar(sp, pretos, lim["pretos_alvo"], -b7["pretos"]["forca_maxima"], 0, 6), 2))
    cfg["B1_exposure"].update(stops=round(cfg["B1_exposure"]["stops"], 2), medida=True)
    print("Luz: B1 %+.2f, claros x%.2f, pretos %.2f -> rosto %.1f IRE, claros %.1f, %s" % (
        cfg["B1_exposure"]["stops"], b7["claros"]["fator"], b7["pretos"]["forca"], rosto(), claros(),
        "pretos %.1f" % pretos() if escuras else "sem área escura grande"))
    if not args.simular:
        salvar(cfg, args.config)


# ----------------------------------------------------------------------------
# Verificação obrigatória
# ----------------------------------------------------------------------------
def assinatura(cfg):
    """Muda quando muda qualquer valor que altera a imagem: verificação antiga não vale para cor nova."""
    import hashlib
    fora = ("conferencia", "verificacao", "saida", "referencia", "exposicao_automatica", "balanco_automatico", "_nota")
    limpo = lambda v: {k: limpo(x) for k, x in v.items() if k != "_nota"} if isinstance(v, dict) else v
    return hashlib.sha256(json.dumps({k: limpo(v) for k, v in cfg.items() if k not in fora}, sort_keys=True).encode()).hexdigest()[:16]


def exigir_conferencia(cfg):
    """Trava do render. Chame em qualquer montagem própria antes de processar o vídeo."""
    c = cfg.get("conferencia", {})
    if c.get("assinatura") != assinatura(cfg):
        sys.exit("PARADO: esta cor ainda não passou na verificação. Rode 'cor.py conferir --config ...'.")
    if not c.get("passou"):
        sys.exit("PARADO: a verificação reprovou esta cor: " + "; ".join(c.get("falhas", [])))


def granulado(img, m):
    """Ruído fino (códigos de 8 bits) na área escura: luma, vermelho-luma e azul-luma. Mede em blocos e fica com o quarto
    mais liso: granulado está no tecido inteiro; dobra de calça, cinto, rodapé e reflexo no chão são desenho, não ruído."""
    y = luma(img)
    k = img.shape[1] / 1080.0
    t = int(24 * k)
    a, l = m.shape[0] // t, m.shape[1] // t
    blocos = lambda p: p[:a * t, :l * t].reshape(a, t, l, t)
    dentro = blocos(m).mean((1, 3)) > 0.99
    if dentro.sum() < 20:
        return None
    r = []
    for p in (y, img[..., 0] - y, img[..., 2] - y):
        d = np.clip((p - desfoque_largo(p, 5 * k)) * 255, -40, 40)
        r.append(float(np.percentile(np.sqrt((blocos(d) ** 2).mean((1, 3)))[dentro], 25)))
    return r


def medir_quadro(img, bruto, cfg, caixas):
    """Todas as medidas da verificação num quadro final (com bordas) em resolução cheia."""
    ea = cfg["exposicao_automatica"]
    p = max(1, img.shape[1] // 540)
    Y = luma(img) * 100
    r = {}
    # rosto: mesma seleção do ajuste (imagem reduzida)
    ms = _pele_dos_rostos(bruto[::p, ::p], cfg, caixas, ea) if caixas else []
    r["rosto"] = float(np.mean([Y[::p, ::p][m].mean() for m in ms])) if ms else None
    r["claros"] = _claros(img, bruto, ea["corte_clipping"])
    teto = float(luma(ate_saida_plana(1.0, cfg)) * 100)
    r["folga_do_teto"] = teto - r["claros"]
    r["no_teto_pct"] = float((Y > teto - 2).mean() * 100)
    m = area_escura(bruto, cfg)
    m &= ~(desfoque_largo((~m).astype(F), 6 * img.shape[1] / 1080.0) > 0.05)      # longe da borda da roupa
    if m.mean() >= cfg["A0_limpeza"]["area_escura"]["area_minima"] / 2:
        r["preto"] = float(np.median(Y[m]))
        r["preto_roxo"] = float(np.median((img[..., 0] - img[..., 1])[m]) * 255)      # arroxeado = vermelho acima do verde
        r["preto_fundo"] = float(np.percentile(Y[m], 5))
        g = granulado(img, m)
        if g:
            r["ruido_luma"], r["ruido_verm"], r["ruido_azul"] = g
    return r


def ate_saida_plana(v, cfg):
    return processar(np.full((8, 8, 3), v, dtype=F), cfg, bordas=False)[4, 4]


def cmd_conferir(cfg, args):
    """Verificação obrigatória: imagem final, com as bordas, em resolução cheia e em amostras espalhadas. Reprovou, não renderiza."""
    lim, ea = cfg["verificacao"], cfg["exposicao_automatica"]
    info = sondar_entrada(cfg)
    us = quadros_usados(cfg, info)
    qs = sorted({int(us[int(round(i))]) for i in np.linspace(len(us) * .03, len(us) * .97 - 1, lim["amostras"])})
    tom = cfg.get("A0_tom_do_preto", {})
    if not tom.get("medido"):
        cmd_tom(cfg, args)
        tom = cfg["A0_tom_do_preto"]
    if tom.get("salto") and tom["salto"] > tom["salto_max"]:      # olha também os dois lados da troca de tom
        qs = sorted(set(qs) | {int(us[np.abs(us - q).argmin()]) for q in (tom["quadro_do_salto"] - 8, tom["quadro_do_salto"] + 8)})
    pasta = args.pasta or os.path.join(AQUI, "cor_prova")
    os.makedirs(pasta, exist_ok=True)
    det = detector_yunet()
    fixas = [tuple(map(float, r.split(","))) for r in args.rostos.split(";")] if args.rostos else None
    zoom = cfg["enquadramento"]["aplicar_no_video"]
    semlimpeza = dict(cfg, A0_limpeza=dict(cfg["A0_limpeza"], ligado=False))
    linhas, fundo = [], []
    c7 = cfg["exposicao_por_quadro"]
    for q in qs:
        b = ler_quadro(cfg, q, zoom)
        y = processar(b, cfg, n=q)
        p = max(1, info["w"] // 540)
        cx = fixas or (rostos_yunet(det, y[::p, ::p]) if det is not None else [])
        r = medir_quadro(y, b, cfg, cx)
        r["quadro"] = q
        linhas.append(r)
        if c7.get("modo") == "fixo" and c7.get("blocos_fundo"):
            t = y.shape[1] // 18
            fundo.append([luma(y[i * t:(i + 1) * t, j * t:(j + 1) * t]).mean() * 100 for i, j in c7["blocos_fundo"]])
        gravar_png(y, os.path.join(pasta, "conferir_%05d.png" % q))
    falhas = []
    v = lambda k: [l[k] for l in linhas if l.get(k) is not None]
    def teste(nome, valores, ok, regra):
        if not valores:
            print("  %-34s sem medida" % nome)
            return
        bom = all(ok(x) for x in valores)
        print("  %-34s %6.1f a %6.1f   %-22s %s" % (nome, min(valores), max(valores), regra, "ok" if bom else "REPROVADO"))
        if not bom:
            falhas.append("%s %.1f a %.1f (%s)" % (nome, min(valores), max(valores), regra))
    print("Verificação da imagem final (%d amostras: %s)" % (len(qs), " ".join(map(str, qs))))
    lo, hi = ea["faixa_pele_ire"]
    if not v("rosto") and not lim.get("sem_rosto"):
        falhas.append("nenhum rosto medido (passe --rostos, ou verificacao.sem_rosto: true em cena sem rosto)")
    teste("rosto (IRE)", v("rosto"), lambda x: lo <= x <= hi, "%g a %g" % (lo, hi))
    teste("claros, p98 (IRE)", v("claros"), lambda x: x <= lim["claros_max"], "até %g" % lim["claros_max"])
    teste("distância dos claros ao teto (IRE)", v("folga_do_teto"), lambda x: x >= lim["folga_do_teto_min"], "mínimo %g" % lim["folga_do_teto_min"])
    teste("área encostada no teto (%)", v("no_teto_pct"), lambda x: x <= lim["no_teto_pct_max"], "até %g" % lim["no_teto_pct_max"])
    teste("preto, mediana (IRE)", v("preto"), lambda x: lim["preto_min"] <= x <= lim["preto_max"], "%g a %g" % (lim["preto_min"], lim["preto_max"]))
    teste("preto, 5% mais escuro (IRE)", v("preto_fundo"), lambda x: x <= lim["preto_fundo_max"], "até %g" % lim["preto_fundo_max"])
    for k, n in (("ruido_luma", "luz"), ("ruido_verm", "vermelho"), ("ruido_azul", "azul")):
        teste("granulado do preto, %s" % n, v(k), lambda x, k=k: x <= lim[k + "_max"], "até %g" % lim[k + "_max"])
    teste("tom do preto, maior salto (código)", [tom["salto_final"]] if tom.get("salto_final") is not None else [],
          lambda x: x <= tom["salto_max"], "até %g" % tom["salto_max"])
    if len(v("preto_roxo")) > 1 and c7.get("modo") == "fixo":
        teste("tom do preto entre amostras", [float(np.ptp(v("preto_roxo")))], lambda x: x <= lim["preto_roxo_variacao_max"],
              "até %g" % lim["preto_roxo_variacao_max"])
    if fundo:
        fundo = np.median(np.array(fundo) - np.median(fundo, axis=0), axis=1)      # cada bloco contra ele mesmo
        teste("fundo entre amostras (IRE)", [float(np.ptp(fundo))], lambda x: x <= lim["fundo_variacao_max"], "até %g" % lim["fundo_variacao_max"])
    cfg["conferencia"] = dict(assinatura=assinatura(cfg), passou=not falhas, falhas=falhas, modo=c7.get("modo", ""), amostras=[
        {k: (round(x, 2) if isinstance(x, float) else x) for k, x in l.items()} for l in linhas])
    if not args.simular:
        salvar(cfg, args.config)
    print("Quadros em %s: abra a 100%% e olhe roupa preta, parede, testa e borda do braço. Número bom com imagem feia é reprovado." % pasta)
    if falhas:
        sys.exit("REPROVADO, não renderize:\n  - " + "\n  - ".join(falhas))
    print("APROVADO nas medidas. Falta o olho.")


def cmd_auto(cfg, args):
    """Leitura automática do clipe: modo (fixo ou curva), limpeza, balanço e a luz (rosto, claros e pretos juntos)."""
    c = cfg["exposicao_por_quadro"]
    if not c.get("modo_manual"):
        cmd_camera(cfg, args)
    cfg["A0_limpeza"]["area_escura"].update(u=[], v=[])
    amostras, pasta = _amostras(cfg, args)
    fotometria = cfg["B1_exposure"].get("automatica", True)
    if fotometria:
        cmd_exposicao(cfg, args, amostras)
    _definir_escuro(cfg)
    if cfg["A0_limpeza"]["ligado"]:
        _medir_limpeza(cfg, amostras)
        amostras, pasta = _amostras(cfg, args)      # de novo, já limpas
    cmd_tom(cfg, args)
    if cfg["B2_balance"].get("automatico", True):
        cmd_balanco(cfg, args, amostras)
    if c.get("modo") == "curva" and not args.simular:
        cmd_luz(cfg, args)
    if fotometria:
        cmd_luzes(cfg, args, amostras)
    _conferencia(cfg, amostras, pasta)


def _suavizar(v, sigma):
    r = np.arange(-int(3 * sigma) - 1, int(3 * sigma) + 2)
    k = np.exp(-0.5 * (r / max(sigma, 1e-3)) ** 2)
    return np.convolve(np.pad(v, len(r) // 2, "edge"), k / k.sum(), "valid")


def _mediana_movel(v, n):
    return np.median(np.lib.stride_tricks.sliding_window_view(np.pad(v, n // 2, "edge"), n), axis=1)


def cmd_luz(cfg, args):
    """Curva de exposição ao longo do take: mede a pele dos rostos no log original, quadro a quadro, e grava em
    exposicao_por_quadro quanto somar ao B1 em cada quadro. Depois mede o B1 de novo, já com a curva."""
    c = cfg["exposicao_por_quadro"]
    if c.get("modo") == "fixo":
        sys.exit("Este take é de ajuste único (%s). A curva não entra: ela faria a parede oscilar quando a pessoa se mexe." % c["motivo"])
    info = sondar_entrada(cfg)
    num, den = map(int, info["fps"].split("/"))
    fps = num / den
    us = quadros_usados(cfg, info)
    passo = max(1, int(round(c["passo_s"] * fps)))
    alvo = us[(us - us[0]) % passo == 0]
    det = detector_yunet()
    if det is None and not args.rostos:
        sys.exit("A curva de luz precisa do OpenCV (cv2) neste Python, ou das caixas em --rostos para rosto parado.")
    fixas = [tuple(map(float, r.split(","))) for r in args.rostos.split(";")] if args.rostos else None
    w = 540
    h = int(round(info["h"] * w / info["w"] / 2)) * 2
    e = cfg["entrada"]
    vf = (e["girar"] + "," if e.get("girar") else "") + (
        "scale=%d:%d:flags=area:in_color_matrix=%s:in_range=%s:out_range=pc,format=rgb48le" % (w, h, e["matriz"], e["faixa"]))
    previa = json.loads(json.dumps(cfg))         # imagem só para o detector: cor pronta, sem bordas
    previa["exposicao_por_quadro"]["ligado"] = False
    for k in ("B3_contrast", "B4_saturation", "B5_mixer", "B6_trim", "C2_film_look"):
        previa[k]["ligado"] = False              # basta para achar rosto e é bem mais rápido
    L2 = matriz("sgamut3cine", "rec709")
    slog = slog2_para_linear if cfg["A1_to_arri"].get("curva_de_entrada") == "slog2" else slog3_para_linear
    pele, cena = np.full(len(alvo), np.nan), np.zeros(len(alvo))
    quer = {int(q): i for i, q in enumerate(alvo)}
    blocos = np.split(us, np.flatnonzero(np.diff(us) > 1) + 1)
    for b in blocos:                            # um decodificador por trecho
        q0 = int(b[0])
        p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.6f" % max(0.0, (q0 - 0.5) * den / num),
                              "-i", e["arquivo"], "-frames:v", str(len(b)), "-vf", vf, "-f", "rawvideo", "-"],
                             stdout=subprocess.PIPE)
        for q in b:
            x = p.stdout.read(w * h * 6)
            if len(x) < w * h * 6:
                sys.exit("Faltou o quadro %d em %s" % (q, e["arquivo"]))
            i = quer.get(int(q))
            if i is None:
                continue
            x = _de_bytes(x, w, h)
            y = np.log2(np.maximum(luma(aplicar_matriz(slog(x), L2)), 1e-4) / F(0.18))
            if c.get("base_curva") == "fundo":       # câmera parada e luz mudando: segue o fundo, não o rosto
                t = y.shape[1] // 18
                cena[i] = np.median([y[a * t:(a + 1) * t, b_ * t:(b_ + 1) * t].mean() for a, b_ in c["blocos_fundo"]])
                continue
            cena[i] = np.median(y)
            cx = fixas or rostos_yunet(det, processar(x, previa, bordas=False))
            ms = _pele_dos_rostos(x, cfg, cx, cfg["exposicao_automatica"])
            if ms:
                pele[i] = np.average([y[m].mean() for m in ms], weights=[m.sum() ** 0.5 for m in ms])
        p.stdout.close()
        p.wait()
    ok = ~np.isnan(pele)
    tem_rosto = ok.mean() >= c["rosto_minimo"]
    v = np.interp(alvo, alvo[ok], pele[ok]) if tem_rosto else cena
    k = c["compensar_rosto"] if tem_rosto or c.get("base_curva") == "fundo" else c["compensar_ambiente"]
    v = _mediana_movel(v, 5)
    d = np.clip(-k * (v - np.median(v)), -c["limite_stops"], c["limite_stops"])
    d = _suavizar(d, c["suavizar_s"] * fps / passo / 2.355)      # suavizar_s = largura total da janela
    c.update(ligado=True, medida=True, base="rosto" if tem_rosto else c.get("base_curva") if c.get("base_curva") == "fundo" else "ambiente",
             quadros=[int(q) for q in alvo], desvio_stops=[round(float(z), 3) for z in d])
    final = v + d
    print("Curva de luz (%s; rosto em %.0f%% das leituras): a medida varia %.2f ponto no take -> %.2f com a curva; desvio de %+.2f a %+.2f"
          % (c["base"], ok.mean() * 100, np.ptp(v), np.ptp(final), d.min(), d.max()))
    if args.simular:
        print("  Simulação: a curva não foi gravada.")
        return
    salvar(cfg, args.config)


def cmd_folha(cfg, args):
    info = sondar_entrada(cfg)
    ref = cfg.get("referencia", {})
    nref = ref.get("quadro") if ref.get("davinci") else None      # sem referência: só original | resultado
    us = quadros_usados(cfg, info)
    quadros = [int(us[0]), int(us[len(us) // 2]), int(us[-1])] + ([nref] if nref is not None else [])
    pasta = args.pasta or os.path.join(AQUI, "cor_prova")
    os.makedirs(pasta, exist_ok=True)
    zoom = cfg["enquadramento"]["aplicar_na_comparacao"]
    lw = 720
    lh = lw * info["h"] // info["w"]
    linhas = []
    for n in quadros:
        bruto = ler_quadro(cfg, n, zoom)
        t0 = time.time()
        res = processar(bruto, cfg, n=n)
        print("  quadro %d processado em %.1f s" % (n, time.time() - t0))
        gravar_png(res, os.path.join(pasta, "resultado_%05d.png" % n))
        gravar_png(bruto, os.path.join(pasta, "original_%05d.png" % n))
        cel = [os.path.join(pasta, "original_%05d.png" % n), os.path.join(pasta, "resultado_%05d.png" % n)]
        rot = ["original %d" % n, "resultado %d" % n]
        if n == nref:
            cel.append(cfg["referencia"]["davinci"])
            rot.append("referencia DaVinci %d" % n)
        linha = os.path.join(pasta, "linha_%05d.png" % n)
        ent, fl = [], []
        for i, (c, r) in enumerate(zip(cel, rot)):
            ent += ["-i", c]
            fl.append("[%d:v]scale=%d:%d:flags=area%s[c%d]" % (i, lw, lh, _texto(r), i))
        if len(cel) < 3:
            fl.append("color=c=0x202020:s=%dx%d,format=rgb24%s[c2]" % (lw, lh, _texto("sem referencia para este quadro")))
        fl.append("[c0][c1][c2]hstack=inputs=3")
        _run(["ffmpeg", "-v", "error", "-y"] + ent + ["-filter_complex", ";".join(fl), "-frames:v", "1", linha])
        linhas.append(linha)
    # folha: uma imagem por quadro (linha_*.png) e uma folha geral
    ent = []
    for l in linhas:
        ent += ["-i", l]
    folha = os.path.join(pasta, "folha.jpg")
    _run(["ffmpeg", "-v", "error", "-y"] + ent +
         ["-filter_complex", "vstack=inputs=%d" % len(linhas), "-frames:v", "1", "-q:v", "2", folha])
    print("Folha:", folha)


_TEM_TEXTO = None


def _texto(s):
    global _TEM_TEXTO
    if _TEM_TEXTO is None:
        _TEM_TEXTO = b" drawtext " in subprocess.run(["ffmpeg", "-v", "error", "-filters"], stdout=subprocess.PIPE).stdout
    if not _TEM_TEXTO:
        return ""
    return ",drawbox=0:0:iw:44:black@0.6:t=fill,drawtext=text='%s':x=14:y=10:fontsize=26:fontcolor=white" % s


def main():
    global AQUI
    ap = argparse.ArgumentParser(description="Aplica a cor do cor.json em um vídeo, sem o DaVinci Resolve.")
    ap.add_argument("comando", choices=["auto", "camera", "exposicao", "balanco", "luz", "tom", "conferir", "folha", "quadro", "video", "zoom", "calibrar"])
    ap.add_argument("--config", default=os.path.join(AQUI, "cor.json"))
    ap.add_argument("-n", type=int, default=0, help="número do quadro (comando quadro)")
    ap.add_argument("--saida", help="arquivo de saída")
    ap.add_argument("--pasta", help="pasta da folha de prova")
    ap.add_argument("--quadros", type=int, help="processa só os primeiros N quadros (comando video)")
    ap.add_argument("--inicio", type=int, default=0, help="primeiro quadro (comando video)")
    ap.add_argument("--processos", type=int, help="processos em paralelo (comando video)")
    ap.add_argument("--iteracoes", type=int, default=500)
    ap.add_argument("--rostos", help='exposicao: caixas dos rostos "x0,x1,y0,y1;..." em fração do quadro')
    ap.add_argument("--simular", action="store_true", help="exposicao: só mostra o valor, não grava")
    ap.add_argument("--prova", action="store_true", help="video: trecho curto de prova, sem exigir a verificação")
    ap.add_argument("--bordas", action="store_true", help="calibrar: ajusta C3/C4 pelas bordas em vez do centro")
    args = ap.parse_args()
    cfg = carregar(args.config)
    AQUI = os.path.dirname(os.path.abspath(args.config))   # saídas ficam ao lado do json usado
    b1, b2 = cfg["B1_exposure"], cfg["B2_balance"]
    falta = (b1.get("automatica") and not b1.get("medida")) or (b2.get("automatico") and not b2.get("medido"))
    if args.comando in ("folha", "quadro", "video") and falta:
        print("Clipe ainda não medido: lendo o vídeo para definir exposição e balanço pela pele dos rostos...")
        simular, args.simular = args.simular, False
        cmd_auto(cfg, args)
        args.simular = simular
        cfg = carregar(args.config)
    {"zoom": cmd_zoom, "calibrar": cmd_calibrar, "exposicao": cmd_exposicao, "balanco": cmd_balanco, "auto": cmd_auto, "camera": cmd_camera, "luz": cmd_luz, "tom": cmd_tom,
     "conferir": cmd_conferir,
     "folha": cmd_folha,
     "quadro": cmd_quadro, "video": cmd_video}[args.comando](cfg, args)


if __name__ == "__main__":
    main()
