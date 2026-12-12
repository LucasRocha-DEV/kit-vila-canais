"""Fila de ordens e sincronização de dados auxiliares da Vila (fila.json, notas.json, ordens_vila.jsonl).

Uso:
  python vila_ordens.py listar
  python vila_ordens.py pendentes
  python vila_ordens.py adicionar --tipo recado --texto "..." [--agente ...] [--canal ...] [--key ...] [--etapa ...] [--ja-marcado]
  python vila_ordens.py marcar-entregue <id> [nota]
  python vila_ordens.py salvar-fila <json_ou_stdin>
  python vila_ordens.py salvar-notas <json_ou_stdin>
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import threading
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import config_vila as cv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ORDENS_ARQ = cv.ORDENS_ARQ
FILA_ARQ = cv.FILA_ARQ
NOTAS_ARQ = cv.NOTAS_ARQ
_ARQ_LOCK = threading.RLock()


def _agora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sanitizar_texto(texto: str, max_len: int = 1000) -> str:
    txt = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(texto or ""))
    txt = re.sub(r"[\r\n]+", " ", txt).strip()
    return txt[:max_len]


def _escrever_atomico(caminho: Path, texto: str):
    with _ARQ_LOCK:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = caminho.with_name(f".{caminho.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            tmp.write_text(texto, encoding="utf-8")
            os.replace(tmp, caminho)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass
            raise


def ler_ordens():
    with _ARQ_LOCK:
        if not ORDENS_ARQ.exists():
            return []
        out = []
        for ln in ORDENS_ARQ.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
        return out


def gravar_ordens(ordens):
    with _ARQ_LOCK:
        linhas = [json.dumps(o, ensure_ascii=False, separators=(",", ":")) for o in ordens]
        _escrever_atomico(ORDENS_ARQ, "\n".join(linhas) + ("\n" if linhas else ""))


def adicionar_ordem(tipo, texto, agente="", canal="", key="", etapa="", ja_marcado=False, exemplo=False):
    with _ARQ_LOCK:
        ordens = ler_ordens()
        item = {
            "id": uuid.uuid4().hex[:10],
            "criado_em": _agora(),
            "tipo": tipo,
            "agente": _sanitizar_texto(agente, 80),
            "canal": _sanitizar_texto(canal, 80),
            "key": _sanitizar_texto(key, 120),
            "etapa": _sanitizar_texto(etapa, 60),
            "texto": _sanitizar_texto(texto, 1000),
            "ja_marcado": bool(ja_marcado),
            "origem": "vila_web",
            "nao_confiavel": True,
            "status": "pendente",
            "entregue_em": None,
            "nota": "",
        }
        if exemplo:
            item["exemplo"] = True
        ordens.append(item)
        if len(ordens) > 120:
            pendentes = [o for o in ordens if o.get("status") == "pendente"]
            entregues = [o for o in ordens if o.get("status") != "pendente"][-80:]
            ordens = entregues + pendentes
            ordens.sort(key=lambda o: o.get("criado_em", ""))
        gravar_ordens(ordens)
        return item


def marcar_entregue(oid, nota=""):
    with _ARQ_LOCK:
        ordens = ler_ordens()
        achou = None
        for o in ordens:
            if o.get("id") == oid:
                o["status"] = "entregue"
                o["entregue_em"] = _agora()
                if nota:
                    o["nota"] = _sanitizar_texto(nota, 400)
                achou = o
                break
        if achou:
            gravar_ordens(ordens)
        return achou


def _normalizar_linhas_query(raw):
    """Aceita lista de dicts, ou saída crua de openbot.query_data {columns, rows}."""
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        if "columns" in raw and "rows" in raw:
            cols = raw["columns"]
            return [dict(zip(cols, r)) for r in raw["rows"]]
        if isinstance(raw.get("rows"), list):
            return raw["rows"]
    raise ValueError("formato JSON inválido: esperado lista ou {columns, rows}")


def salvar_json_estruturado(destino: Path, payload_txt: str):
    raw = json.loads(payload_txt)
    linhas = _normalizar_linhas_query(raw)
    _escrever_atomico(destino, json.dumps(linhas, ensure_ascii=False, indent=1) + "\n")
    return len(linhas)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("listar")
    sub.add_parser("pendentes")

    pa = sub.add_parser("adicionar")
    pa.add_argument("--tipo", required=True, choices=["aprovacao", "ajuste", "recado", "novo_video", "retomar"])
    pa.add_argument("--texto", required=True)
    pa.add_argument("--agente", default="")
    pa.add_argument("--canal", default="")
    pa.add_argument("--key", default="")
    pa.add_argument("--etapa", default="")
    pa.add_argument("--ja-marcado", action="store_true")

    pm = sub.add_parser("marcar-entregue")
    pm.add_argument("id")
    pm.add_argument("nota", nargs="*")

    pf = sub.add_parser("salvar-fila")
    pf.add_argument("dados", nargs="?")

    pn = sub.add_parser("salvar-notas")
    pn.add_argument("dados", nargs="?")

    a = ap.parse_args()
    if a.cmd == "listar":
        print(json.dumps(ler_ordens(), ensure_ascii=False, indent=1))
    elif a.cmd == "pendentes":
        pend = [o for o in ler_ordens() if o.get("status") == "pendente"]
        print(json.dumps(pend, ensure_ascii=False, indent=1))
    elif a.cmd == "adicionar":
        item = adicionar_ordem(a.tipo, a.texto, a.agente, a.canal, a.key, a.etapa, a.ja_marcado)
        print(json.dumps(item, ensure_ascii=False))
    elif a.cmd == "marcar-entregue":
        nota = " ".join(a.nota).strip()
        item = marcar_entregue(a.id, nota)
        if not item:
            print(json.dumps({"ok": False, "erro": "ordem não encontrada"}, ensure_ascii=False))
            sys.exit(1)
        print(json.dumps({"ok": True, "ordem": item}, ensure_ascii=False))
    elif a.cmd in ("salvar-fila", "salvar-notas"):
        txt = a.dados if a.dados else sys.stdin.read()
        dest = FILA_ARQ if a.cmd == "salvar-fila" else NOTAS_ARQ
        n = salvar_json_estruturado(dest, txt)
        print(json.dumps({"ok": True, "arquivo": str(dest), "itens": n}, ensure_ascii=False))


if __name__ == "__main__":
    main()
