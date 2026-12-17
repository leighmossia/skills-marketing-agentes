"""Imagem e função que rodam na Modal. Não chame direto: use render.sh.

A imagem traz ffmpeg, Chrome, Node, HyperFrames, Python (Pillow, numpy, requests) e fontes.
O projeto é remontado lá no MESMO caminho absoluto daqui, para os scripts funcionarem sem mudança.
Para igualar o resultado ao do seu computador, aponte RENDER_FFMPEG_DIR para uma pasta com ffmpeg e
ffprobe estáticos de Linux x86-64 e RENDER_FONTES para as pastas de fontes (separadas por ":").
"""
import os
from pathlib import Path

import modal

NODE = os.environ.get("RENDER_NODE", "22.22.1")
HYPERFRAMES = os.environ.get("RENDER_HYPERFRAMES", "0.9.19")
PACOTES = os.environ.get("RENDER_PIP", "pillow numpy requests").split()
NUCLEOS = float(os.environ.get("RENDER_NUCLEOS", "2"))
GIB = float(os.environ.get("RENDER_GIB", "4"))
TEMPO = int(os.environ.get("RENDER_TEMPO", "1800"))
NOME_VOLUME = "render-remoto"  # só deste script; não guarde nada seu nele

HYPERFRAMES_SH = """#!/usr/bin/env bash
set -euo pipefail
export HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1 HYPERFRAMES_SKIP_SKILLS=1
export HYPERFRAMES_BROWSER_PATH="${HYPERFRAMES_BROWSER_PATH:-/usr/bin/google-chrome}"
exec /usr/local/bin/node /usr/local/lib/node_modules/hyperframes/bin/hyperframes.mjs "$@"
"""


def montar_imagem():
    img = (
        modal.Image.debian_slim(python_version="3.12")
        .apt_install("curl", "xz-utils", "fontconfig", "fonts-dejavu-core", "fonts-liberation", "util-linux",
                     "procps", "ca-certificates", "ffmpeg")
        .run_commands(
            "curl -fsSL -o /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"
            " && apt-get update && apt-get install -y /tmp/chrome.deb && rm /tmp/chrome.deb",
            f"curl -fsSL https://nodejs.org/dist/v{NODE}/node-v{NODE}-linux-x64.tar.xz"
            " | tar -xJ -C /usr/local --strip-components=1",
            "python -m venv /opt/render && /opt/render/bin/pip install --no-cache-dir " + " ".join(PACOTES),
            f"npm install -g --no-audit --no-fund hyperframes@{HYPERFRAMES}",
            f"rm -f /usr/local/bin/hyperframes && cat > /usr/local/bin/hyperframes <<'FIM'\n{HYPERFRAMES_SH}FIM",
            "chmod 755 /usr/local/bin/hyperframes",
        )
    )
    if modal.is_local():
        pasta = os.environ.get("RENDER_FFMPEG_DIR")
        if pasta:
            for nome in ("ffmpeg", "ffprobe"):
                img = img.add_local_file(Path(pasta).expanduser() / nome, f"/usr/local/bin/{nome}", copy=True)
            img = img.run_commands("chmod 755 /usr/local/bin/ffmpeg /usr/local/bin/ffprobe")
        fontes = [Path(p).expanduser() for p in os.environ.get("RENDER_FONTES", "").split(":") if p]
        for i, p in enumerate(fontes):
            img = img.add_local_dir(p, f"/usr/local/share/fonts/locais-{i}", copy=True)
        if fontes:
            img = img.run_commands("fc-cache -f")
    return img


app = modal.App(os.environ.get("RENDER_APP", "render-remoto"), image=montar_imagem())
volume = modal.Volume.from_name(NOME_VOLUME, create_if_missing=True, version=2)


@app.function(
    cpu=(NUCLEOS, NUCLEOS),  # pedido = teto: o custo por segundo fica fixo
    memory=(int(GIB * 1024), int(GIB * 1024)),
    timeout=TEMPO,
    retries=0,
    max_containers=1,  # um trabalho por app; o limite geral fica em render.py
    scaledown_window=2,
    volumes={"/vol": volume},
)
def executar(trabalho: str, pasta: str, comando: str, saidas: list[str], vcpus: int, limite: int,
             fuso: str):
    import hashlib
    import resource
    import shutil
    import subprocess
    import time

    inicio = time.time()
    base = Path("/vol") / trabalho
    for origem in sorted((base / "in").rglob("*")):
        if origem.is_file():
            destino = Path("/") / origem.relative_to(base / "in")
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(origem, destino)
            destino.chmod(0o755 if destino.suffix in (".sh", "") else 0o644)
    for s in saidas:
        Path(s).parent.mkdir(parents=True, exist_ok=True)
    entrada = time.time() - inicio

    env = {k: v for k, v in os.environ.items() if not k.startswith("MODAL_")}
    env.update(
        PATH="/opt/render/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        VIDEO_USE_PYTHON="/opt/render/bin/python", HOME="/root", TZ=fuso,
        LANG="C.UTF-8", LC_ALL="C.UTF-8", PYTHONUTF8="1", PYTHONUNBUFFERED="1",
        NUCLEOS_VCPU=str(vcpus), OMP_NUM_THREADS=str(vcpus), OPENBLAS_NUM_THREADS=str(vcpus),
    )
    marca = time.time()
    try:
        # taskset: ffmpeg, Node e Chrome passam a enxergar só os vCPUs contratados.
        p = subprocess.run(["taskset", "-c", f"0-{vcpus - 1}", "bash", "-c", comando],
                           cwd=pasta, env=env, timeout=limite)
        codigo = p.returncode
    except subprocess.TimeoutExpired:
        codigo = 124
    execucao = time.time() - marca

    prontos = {}
    for s in saidas:
        if Path(s).is_file():
            alvo = base / "out" / s.lstrip("/")
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(s, alvo)
            with open(s, "rb") as f:
                prontos[s] = [hashlib.file_digest(f, "md5").hexdigest(), Path(s).stat().st_size]
    volume.commit()
    uso = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(codigo=codigo, saidas=prontos, entrada=entrada, execucao=execucao,
                total=time.time() - inicio, cpu_seg=uso.ru_utime + uso.ru_stime,
                maior_processo_mib=uso.ru_maxrss / 1024)
