#!/usr/bin/env python3
"""Leitura (somente leitura) de WhatsApp pela Evolution API. Nunca imprime a chave.

Uso:
  evo_read.py instances
  evo_read.py chats <instancia> [--grep TEXTO] [--groups]
  evo_read.py messages <instancia> <jid> [--since ISO] [--until ISO] [--max-pages N] [--json]

ISO com fuso, ex.: 2030-01-31T00:00:00-03:00 (Brasília).

Configuração: um JSON no formato de instancias.exemplo.json, em EVO_CONFIG ou em
~/.config/whatsapp-evolution/instancias.json. Ele guarda o endereço do servidor e o NOME da
chave de cada instância. O valor da chave vem da variável de ambiente com esse nome ou de um
arquivo com esse nome dentro da pasta EVO_VAULT_DIR.
"""
import argparse, json, os, sys, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path


def die(msg):
    print("ERRO: " + msg, file=sys.stderr)
    sys.exit(2)


def carregar_config():
    caminho = Path(os.environ.get("EVO_CONFIG") or "~/.config/whatsapp-evolution/instancias.json").expanduser()
    try:
        c = json.loads(caminho.read_text(encoding="utf-8"))
    except OSError:
        die("não achei a configuração em %s. Copie instancias.exemplo.json para lá ou defina EVO_CONFIG." % caminho)
    except ValueError as e:
        die("configuração inválida em %s: %s" % (caminho, e))
    url = str(c.get("url", "")).rstrip("/")
    if not url.startswith(("https://", "http://")):
        die("falta 'url' na configuração (endereço do servidor da Evolution).")
    inst = c.get("instancias")
    if not isinstance(inst, dict) or not inst or not all(isinstance(v, dict) and v.get("chave") for v in inst.values()):
        die("falta 'instancias' na configuração, cada uma com o nome da sua 'chave'.")
    return url, {k: v["chave"] for k, v in inst.items()}, timezone(timedelta(hours=float(c.get("fuso_horas", -3))))


def api_key(instance):
    name = KEYS.get(instance)
    if not name:
        die("instância desconhecida: %r. Use uma de: %s (maiúsculas e minúsculas contam)" % (instance, ", ".join(KEYS)))
    if os.environ.get(name):
        return os.environ[name].strip()
    pasta = os.environ.get("EVO_VAULT_DIR")
    if pasta:
        try:
            return (Path(pasta).expanduser() / name).read_text().strip()
        except OSError:
            pass
    die("não achei a chave %s. Defina a variável de ambiente ou a pasta EVO_VAULT_DIR." % name)


def call(instance, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"apikey": api_key(instance), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        die("HTTP %s em %s: %s" % (e.code, path, e.read()[:300].decode("utf-8", "replace")))
    except Exception as e:
        die("falha em %s: %s" % (path, e))


def parse_iso(s):
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        die("data inválida %r; use ISO com fuso, ex.: 2030-01-31T00:00:00-03:00" % s)
    if d.tzinfo is None:
        die("informe o fuso na data %r (ex.: -03:00 Brasília)" % s)
    return d


def text_of(rec):
    m = rec.get("message") or {}
    t = rec.get("messageType", "")
    for k in ("conversation",):
        if m.get(k):
            return m[k]
    if m.get("extendedTextMessage", {}).get("text"):
        return m["extendedTextMessage"]["text"]
    for k in ("imageMessage", "videoMessage", "documentMessage"):
        if k in m:
            cap = m[k].get("caption")
            return ("[%s] %s" % (k[:-7], cap)) if cap else "[%s sem legenda]" % k[:-7]
    if "audioMessage" in m:
        return "[áudio não analisado]"
    return "[%s]" % (t or "sem texto")


def cmd_instances(a):
    for inst in KEYS:
        try:
            d = call(inst, "GET", "/instance/fetchInstances")
        except SystemExit:
            print("%s: sem acesso" % inst)
            continue
        for i in d if isinstance(d, list) else []:
            print("%s: %s (%s)" % (i.get("name"), i.get("connectionStatus"), i.get("profileName")))


def cmd_chats(a):
    d = call(a.instance, "POST", "/chat/findChats/" + a.instance, {})
    out = []
    for c in d:
        jid = c.get("remoteJid", "")
        if a.groups and not jid.endswith("@g.us"):
            continue
        name = c.get("pushName") or ""
        if a.grep and a.grep.lower() not in name.lower():
            continue
        upd = c.get("updatedAt") or ""
        try:
            when = datetime.fromisoformat(upd.replace("Z", "+00:00")).astimezone(FUSO)
        except ValueError:
            when = None
        out.append((when.isoformat() if when else "", jid, name, when.strftime("%d/%m/%Y %H:%M") if when else "sem data"))
    out.sort(reverse=True)
    for _, jid, name, shown in out:
        print("%s\t%s\t%s" % (jid, shown, name))
    print("(%d chats; fuso %s)" % (len(out), FUSO), file=sys.stderr)


def cmd_messages(a):
    since = parse_iso(a.since) if a.since else None
    until = parse_iso(a.until) if a.until else None
    seen, rows, page, pages = set(), [], 1, 1
    while page <= pages and page <= a.max_pages:
        d = call(a.instance, "POST", "/chat/findMessages/" + a.instance,
                 {"where": {"key": {"remoteJid": a.jid}}, "page": page, "offset": 50})["messages"]
        pages = d.get("pages", 1)
        recs = d.get("records", [])
        if not recs:
            break
        oldest = None
        for r in recs:
            if (r.get("key") or {}).get("remoteJid") != a.jid:
                continue
            rid = r["key"]["id"]
            ts = datetime.fromtimestamp(int(r["messageTimestamp"]), timezone.utc)
            oldest = ts if oldest is None or ts < oldest else oldest
            if rid in seen:
                continue
            seen.add(rid)
            if (since and ts < since) or (until and ts > until):
                continue
            rows.append((ts, r))
        if since and oldest and oldest < since:
            break
        page += 1
    rows.sort(key=lambda x: x[0])
    if a.json:
        print(json.dumps([{"quando": t.astimezone(FUSO).isoformat(), "de": "eu" if r["key"].get("fromMe") else (r.get("pushName") or "?"),
                           "tipo": r.get("messageType"), "texto": text_of(r), "id": r["key"]["id"],
                           "arquivo": ((r.get("message") or {}).get("documentMessage") or {}).get("fileName"),
                           "status": r.get("status"), "fromMe": r["key"].get("fromMe")} for t, r in rows], ensure_ascii=False, indent=1))
    else:
        for t, r in rows:
            who = "EU" if r["key"].get("fromMe") else (r.get("pushName") or "?")
            print("%s | %s | %s" % (t.astimezone(FUSO).strftime("%d/%m %H:%M"), who, text_of(r).replace("\n", " ")))
    nao_texto = sum(1 for _, r in rows if text_of(r).startswith("["))
    print("(%d mensagens únicas, %d sem texto; fuso %s; páginas lidas: %d de %d)" % (len(rows), nao_texto, FUSO, min(page, pages), pages), file=sys.stderr)
    if len(rows) and page <= pages and page > a.max_pages:
        print("AVISO: parei no limite de %d páginas; o histórico pode ter mais mensagens na janela." % a.max_pages, file=sys.stderr)


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
s = p.add_subparsers(dest="cmd", required=True)
s.add_parser("instances").set_defaults(f=cmd_instances)
c = s.add_parser("chats"); c.add_argument("instance"); c.add_argument("--grep"); c.add_argument("--groups", action="store_true"); c.set_defaults(f=cmd_chats)
m = s.add_parser("messages"); m.add_argument("instance"); m.add_argument("jid"); m.add_argument("--since"); m.add_argument("--until")
m.add_argument("--max-pages", type=int, default=40); m.add_argument("--json", action="store_true"); m.set_defaults(f=cmd_messages)
a = p.parse_args()
BASE, KEYS, FUSO = carregar_config()
a.f(a)
