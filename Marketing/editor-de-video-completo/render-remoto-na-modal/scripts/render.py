"""Roda um comando de render na Modal e traz o resultado conferido. Use pelo render.sh."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ESTADO = Path(os.environ.get("RENDER_ESTADO") or "~/.local/state/render-remoto").expanduser()
CUSTOS = ESTADO / "custos.tsv"


def numero(nome, padrao):
    try:
        v = float(os.environ.get(nome) or padrao)
    except ValueError:
        sys.exit(f"{nome} precisa ser um número.")
    if not v >= 0:
        sys.exit(f"{nome} precisa ser um número maior ou igual a zero.")
    return v


TETO = numero("RENDER_TETO_USD", 0)       # US$ no mês; obrigatório, quem define é o dono do orçamento
VAGAS = max(1, int(numero("RENDER_VAGAS", 2)))  # renders ao mesmo tempo neste computador
PRECO_NUCLEO = numero("RENDER_PRECO_NUCLEO", 0.0473)  # US$ por núcleo e hora; confira em modal.com/pricing
PRECO_GIB = numero("RENDER_PRECO_GIB", 0.008)         # US$ por GiB e hora
SOBRA = 4                # segundos cobrados além da função (estimativa)
PISO_DISCO = int(numero("RENDER_DISCO_MIN_GB", 5) * 1e9)
FORA = {".git", ".v2", "node_modules", "__pycache__", ".hyperframes", ".venv"}
COLUNAS = ["data", "video", "etapa", "nucleos", "gib", "segundos", "custo_estimado_usd",
           "gasto_mes_usd", "resultado", "execucao_s", "app"]


def por_hora(nucleos, gib):
    return nucleos * PRECO_NUCLEO + gib * PRECO_GIB


def gasto_contador():
    """Consumo bruto do mês (UTC) na Modal, antes do crédito grátis.

    O total do resumo oscila e atrasa alguns minutos. Por isso vale o maior
    entre total, soma das partes, soma do relatório por app e a maior leitura já vista no mês.
    """
    import modal
    agora = datetime.now(timezone.utc)
    inicio = agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    amanha = agora.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    contas = modal.Workspace.from_context().billing
    resumo = contas.summary()
    itens = contas.report(start=inicio, end=amanha, resolution="d")
    marca = ESTADO / f"maior-leitura-{agora:%Y-%m}"
    antes = float(marca.read_text()) if marca.exists() else 0.0
    valor = max(float(resumo.metered_cost), float(sum(resumo.metered_cost_breakdown.values())),
                float(sum(i.cost for i in itens)), antes)
    if valor > antes:
        marca.write_text(f"{valor:.8f}")
    return valor


def gasto_anotado():
    """Soma das nossas estimativas do mês: cobre o atraso do contador."""
    if not CUSTOS.exists():
        return 0.0
    mes = datetime.now(timezone.utc).strftime("%Y-%m")
    with CUSTOS.open() as f:
        return sum(float(r["custo_estimado_usd"]) for r in csv.DictReader(f, delimiter="\t")
                   if datetime.fromisoformat(r["data"]).astimezone(timezone.utc).strftime("%Y-%m") == mes)


@contextmanager
def tranca(nome):
    with (ESTADO / nome).open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield f


def vagas_em_uso():
    """Trabalhos vivos: a trava cai sozinha se o processo morrer."""
    vivos = []
    for i in range(1, VAGAS + 1):
        with (ESTADO / f"vaga-{i}").open("a+") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                f.seek(0)
                vivos.append(json.loads(f.read() or "{}"))
    return vivos


def ocupar_vaga(dados, pior_caso):
    """Espera uma vaga, confere o teto contando o pior caso dos renders em curso e reserva."""
    avisou = False
    while True:
        with tranca("geral"):
            vivos = vagas_em_uso()
            if len(vivos) < VAGAS:
                contador = gasto_contador()
                base = max(contador, gasto_anotado())
                reservado = sum(v.get("pior_caso", 0) for v in vivos)
                previsto = base + reservado + pior_caso
                if previsto > TETO:
                    sys.exit(f"RECUSADO: gasto do mês US$ {base:.2f} + em curso US$ {reservado:.2f} + este "
                             f"render (pior caso) US$ {pior_caso:.2f} passa de US$ {TETO:.2f}.")
                limpar_orfaos({v.get("trabalho") for v in vivos})
                for i in range(1, VAGAS + 1):
                    f = (ESTADO / f"vaga-{i}").open("a+")
                    try:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        f.close()
                        continue
                    f.seek(0)
                    f.truncate()
                    f.write(json.dumps({**dados, "pior_caso": pior_caso}))
                    f.flush()
                    print(f"Gasto do mês: US$ {contador:.4f} no contador, US$ {gasto_anotado():.4f} anotado aqui.",
                          flush=True)
                    return f
        if not avisou:
            print(f"As {VAGAS} vagas estão em uso; esperando.", flush=True)
            avisou = True
        time.sleep(15)


def limpar_orfaos(vivos):
    """Apaga do Volume restos de trabalhos que morreram. O Volume é só deste comando."""
    import modal
    try:
        itens = [e.path.strip("/") for e in VOLUME.listdir("/")]
    except modal.exception.NotFoundError:
        return
    for nome in itens:
        if re.fullmatch(r"t-\d{8}-\d{6}-[\w-]+", nome) and nome not in vivos:
            VOLUME.remove_file("/" + nome, recursive=True)
            print(f"Resto antigo apagado do Volume: {nome}", flush=True)


def juntar(projeto, inclui, extras, saidas):
    """Lista (arquivo real, caminho absoluto esperado lá). Links viram arquivos."""
    raizes = [projeto / i for i in inclui] if inclui else [projeto]
    raizes += [Path(os.path.abspath(e)) for e in extras]
    achados = {}
    for raiz in raizes:
        if not raiz.exists():
            sys.exit(f"Não existe: {raiz}")
        if raiz.is_file():
            achados[str(raiz)] = raiz.resolve()
            continue
        for d, subs, nomes in os.walk(raiz, followlinks=True):
            subs[:] = [s for s in subs if s not in FORA]
            for n in nomes:
                p = Path(d) / n
                if p.is_file() and str(p) not in saidas:
                    achados[str(p)] = p.resolve()
    suspeitos = [p for p in achados if re.search(r"(^|/)(\.env[^/]*|credentials[^/]*\.json|[^/]*\.pem)$", p)]
    if suspeitos:
        sys.exit("Parece segredo, não envio: " + ", ".join(suspeitos))
    return achados


def md5(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "md5").hexdigest()


def livre(pasta):
    return shutil.disk_usage(pasta).free


def anotar(linha):
    with tranca("custos"):
        novo = not CUSTOS.exists()
        with CUSTOS.open("a", newline="") as f:
            w = csv.DictWriter(f, COLUNAS, delimiter="\t", lineterminator="\n")
            if novo:
                w.writeheader()
            w.writerow(linha)


def main():
    ap = argparse.ArgumentParser(description="Render na Modal com teto de gasto e conferência por md5.")
    ap.add_argument("--video", help="nome curto do vídeo, para a planilha de custos")
    ap.add_argument("--etapa", default="render", help="ex.: motion, montagem")
    ap.add_argument("--projeto", type=Path, help="pasta do projeto; o comando roda nela")
    ap.add_argument("--comando", help="comando de shell, igual ao que rodaria aqui")
    ap.add_argument("--saida", action="append", default=[], help="arquivo gerado (repita para vários)")
    ap.add_argument("--inclui", action="append", default=[],
                    help="só estas pastas ou arquivos do projeto (repita). Sem isso, vai o projeto todo")
    ap.add_argument("--extra", action="append", default=[], help="pasta ou arquivo fora do projeto (repita)")
    ap.add_argument("--destino", type=Path, help="pasta local das saídas (padrão: o próprio caminho da saída)")
    ap.add_argument("--nucleos", type=int, default=2, help="núcleos físicos, 1 a 8 (1 núcleo = 2 vCPU)")
    ap.add_argument("--gib", type=int, default=4, help="memória, 2 a 32")
    ap.add_argument("--minutos", type=int, default=30, help="limite de tempo, até 120")
    ap.add_argument("--so-listar", action="store_true", help="mostra o que subiria e o pior custo, sem rodar")
    ap.add_argument("--gasto", action="store_true", help="só mostra o gasto do mês")
    a = ap.parse_args()
    ESTADO.mkdir(parents=True, exist_ok=True)

    if a.gasto:
        teto = f"US$ {TETO:.2f}" if TETO else "não definido"
        print(f"Contador da Modal: US$ {gasto_contador():.4f} | anotado aqui: US$ {gasto_anotado():.4f} "
              f"| teto: {teto} | renders em curso: {len(vagas_em_uso())}")
        return
    if not (a.video and a.projeto and a.comando and a.saida):
        ap.error("faltam --video, --projeto, --comando ou --saida")
    if not (1 <= a.nucleos <= 8 and 2 <= a.gib <= 32 and 2 <= a.minutos <= 120):
        ap.error("fora do limite: núcleos 1-8, GiB 2-32, minutos 2-120")

    if not TETO and not a.so_listar:
        sys.exit("Defina o teto do mês em dólares antes de renderizar: export RENDER_TETO_USD=<valor>.")
    projeto = Path(os.path.abspath(a.projeto))
    saidas = [os.path.normpath(projeto / s) for s in a.saida]
    destinos = {s: (a.destino.resolve() / Path(s).name if a.destino else Path(s)) for s in saidas}
    if len(set(destinos.values())) < len(saidas):
        sys.exit("Duas saídas cairiam no mesmo arquivo local.")
    for d in destinos.values():
        if d.exists():
            sys.exit(f"Já existe e não sobrescrevo: {d}")
    arquivos = juntar(projeto, a.inclui, a.extra, set(saidas))
    peso = sum(p.stat().st_size for p in arquivos.values())
    pior = por_hora(a.nucleos, a.gib) * (a.minutos * 60 + SOBRA) / 3600
    if peso > 3e9 and not a.inclui:
        sys.exit(f"O projeto inteiro tem {peso / 1e9:.1f} GB. Escolha só o necessário com --inclui.")
    print(f"Sobem {len(arquivos)} arquivos, {peso / 1e6:.1f} MB. Pior custo: US$ {pior:.3f}.", flush=True)
    if a.so_listar:
        for p in sorted(arquivos):
            print("  ", p)
        return

    slug = re.sub(r"[^a-z0-9]+", "-", a.video.lower()).strip("-")[:30] or "video"
    trabalho = f"t-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{slug}-{os.getpid()}"
    os.environ.update(RENDER_NUCLEOS=str(a.nucleos), RENDER_GIB=str(a.gib), RENDER_TEMPO=str(a.minutos * 60),
                      RENDER_APP=f"render-{slug}-{os.getpid()}")
    sys.path.insert(0, str(AQUI))
    import modal
    import nuvem
    global VOLUME
    VOLUME = nuvem.volume

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    signal.signal(signal.SIGHUP, lambda *_: sys.exit(129))
    vaga = ocupar_vaga({"trabalho": trabalho, "video": a.video}, pior)
    inicio, resposta, app_id, chamou = time.time(), None, "", None
    resultado = "falhou"
    try:
        try:
            with VOLUME.batch_upload() as lote:
                for destino, real in arquivos.items():
                    lote.put_file(real, f"/{trabalho}/in{destino}")
            subida = time.time() - inicio
            # A Modal limita quantos apps nascem por minuto: espera e tenta de novo, só antes de rodar.
            for espera in (10, 20, 40, 60, 90, None):
                try:
                    with modal.enable_output(), nuvem.app.run():
                        app_id, chamou = nuvem.app.app_id, time.time()
                        resposta = nuvem.executar.remote(trabalho, str(projeto), a.comando, saidas,
                                                         a.nucleos * 2, a.minutos * 60 - 60,
                                                         os.environ.get("RENDER_FUSO", "America/Sao_Paulo"))
                        volta = time.time() - chamou
                    break
                except modal.exception.ResourceExhaustedError:
                    if chamou or espera is None:
                        raise
                    print(f"A Modal pediu calma ao criar o app; nova tentativa em {espera} s.", flush=True)
                    time.sleep(espera)
            faltam = [s for s in saidas if s not in resposta["saidas"]]
            if resposta["codigo"] or faltam:
                resultado = f"erro {resposta['codigo']}"
                print(f"O comando terminou com código {resposta['codigo']}. Saídas ausentes: {faltam}", flush=True)
            else:
                for s, (soma, tamanho) in resposta["saidas"].items():
                    d = destinos[s]
                    d.parent.mkdir(parents=True, exist_ok=True)
                    if livre(d.parent) - tamanho < PISO_DISCO:
                        raise RuntimeError("Sem espaço: o disco cairia abaixo de RENDER_DISCO_MIN_GB.")
                    parcial = d.with_name(d.name + ".parcial")
                    try:
                        with parcial.open("wb") as f:
                            VOLUME.read_file_into_fileobj(f"/{trabalho}/out{s}", f)
                        if md5(parcial) != soma:
                            raise RuntimeError(f"md5 diferente na chegada: {d.name}")
                        os.link(parcial, d)  # falha se alguém criou o arquivo nesse meio-tempo
                    finally:
                        parcial.unlink(missing_ok=True)
                    print(f"OK {d} ({tamanho / 1e6:.1f} MB, md5 {soma})", flush=True)
                resultado = "ok"
                print(f"Tempos: subida {subida:.0f} s, fila+máquina+render {volta:.0f} s, render "
                      f"{resposta['execucao']:.0f} s, tudo {time.time() - inicio:.0f} s. Processador usado: "
                      f"{resposta['cpu_seg'] / max(resposta['execucao'], 1) / 2:.1f} de {a.nucleos} núcleos. "
                      f"Maior processo: {resposta['maior_processo_mib']:.0f} MiB.", flush=True)
        finally:
            try:
                VOLUME.remove_file("/" + trabalho, recursive=True)
            except modal.exception.NotFoundError:
                pass
    finally:
        if chamou:
            seg = resposta["total"] if resposta else time.time() - chamou
            custo = por_hora(a.nucleos, a.gib) * (seg + SOBRA) / 3600
            try:
                mes = f"{gasto_contador():.4f}"
            except Exception:
                mes = "sem leitura"
            anotar(dict(data=datetime.now().astimezone().isoformat(timespec="seconds"),
                        video=a.video, etapa=a.etapa, nucleos=a.nucleos, gib=a.gib, segundos=f"{seg:.1f}",
                        custo_estimado_usd=f"{custo:.5f}", gasto_mes_usd=mes, resultado=resultado,
                        execucao_s=f"{resposta['execucao']:.1f}" if resposta else "", app=app_id))
            print(f"Custo estimado: US$ {custo:.4f}. Contador do mês: US$ {mes} (atrasa alguns minutos).", flush=True)
        vaga.close()
    sys.exit(0 if resultado == "ok" else 1)


if __name__ == "__main__":
    main()
