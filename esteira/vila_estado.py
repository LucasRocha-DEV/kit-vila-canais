"""Motor de telemetria ao vivo da Vila dos Canais (100% leitura; nunca abre .db do OpenBot diretamente).

Coleta:
- Esteira (esteira/videos/*.json, *.log, *.render.txt, 07-correio, 05-thumbnails, 01-roteiros, portoes.json, fila.json, notas.json, ordens_vila.jsonl)
- Logs em tempo real opcionais do OpenBot/provedores locais (~/.gemini/antigravity-acp, ~/.codex/sessions, ~/.claude/projects)
- Entregas recentes em Shared/Transfers (.openbot-transfer.json)
- Screenshots recentes de navegador (Agents/<id>/browser-screenshots)
- Trava da GPU (trava-placa-de-video/ocupada.json), trava cooperativa (vez/*.json) e nvidia-smi
- Allowlist segura em memória (MIDIA_MAP) para prévia de vídeo, áudio, thumbs, folha, roteiro, ficha, log e transfers
"""
import ctypes
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import config_vila as cv

SHARED_TRANSFERS = cv.TRANSFERS_DIR
AGENTS_DIR = cv.AGENTS_DIR
VIDEOS_DIR = cv.VIDEOS_DIR
VEZ_DIR = cv.VEZ_DIR
TRAVA_ARQ = cv.TRAVA_ARQ
PORTOES_ARQ = cv.PORTOES_ARQ
FILA_ARQ = cv.FILA_ARQ
NOTAS_ARQ = cv.NOTAS_ARQ
ORDENS_ARQ = cv.ORDENS_ARQ
SPRITES_DIR = cv.SPRITES_DIR

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

CANAIS = cv.CANAIS_TUPLAS
CANAIS_IDS = [c[0] for c in CANAIS]
CANAIS_DIRS = cv.CANAIS_DIRS

ORDEM = [
    "pauta", "roteiro", "fiscal_roteiro", "aprovacao_roteiro", "ficha", "thumb",
    "voz", "aprovacao_voz", "clipes", "fiscal_clipes", "montagem", "render",
    "fiscal_final", "aprovacao_final", "publicar",
]

ETAPA_PESSOA = {
    "pauta": "Pauteiro", "roteiro": "Roteirista", "ficha": "Roteirista", "thumb": "Designer",
    "fiscal_roteiro": "Fiscal", "fiscal_clipes": "Fiscal", "fiscal_final": "Fiscal",
    "voz": "Narrador", "clipes": "Carregador", "montagem": "Montador", "render": "Narrador",
    "aprovacao_final": "Diretor", "publicar": "Carregador",
    "aprovacao_roteiro": "Diretor", "aprovacao_voz": "Diretor",
}

ETAPA_NOME = {
    "pauta": "pauta", "roteiro": "roteiro", "ficha": "ficha", "thumb": "thumb",
    "fiscal_roteiro": "fiscal do roteiro", "fiscal_clipes": "fiscal dos clipes",
    "fiscal_final": "fiscal final", "voz": "gravando a voz", "clipes": "clipes",
    "montagem": "montagem", "render": "render", "aprovacao_final": "você aprova o vídeo",
    "publicar": "publicação", "aprovacao_roteiro": "você aprova o roteiro",
    "aprovacao_voz": "você aprova a voz",
}

GRUPOS = [
    ("Roteiro", ("pauta", "roteiro", "fiscal_roteiro", "aprovacao_roteiro", "ficha")),
    ("Voz/Thumb", ("thumb", "voz", "aprovacao_voz")),
    ("Edição", ("clipes", "fiscal_clipes", "montagem", "render")),
    ("Fiscal", ("fiscal_final",)),
    ("Você", ("aprovacao_final",)),
]

_AGENTES_BASE = {
    "Montador": {
        "exibicao": "Montadora",
        "cargo": "Editora no Remotion (cenas, motion e decupagem)",
        "sprite": "Montadora.png",
        "cor": "#e9605a",
        "mesa": True,
    },
    "Diretor": {
        "exibicao": "Diretor",
        "cargo": "Gerente da Vila e condutor dos vídeos",
        "sprite": "Diretor.png",
        "cor": "#1d2b6b",
        "mesa": False,
    },
    "Fiscal": {
        "exibicao": "Fiscal",
        "cargo": "Confere roteiro, clipes e vídeo final",
        "sprite": "Fiscal.png",
        "cor": "#7a1630",
        "mesa": True,
    },
    "Roteirista": {
        "exibicao": "Roteirista",
        "cargo": "Roteiro, título, descrição e ficha",
        "sprite": "Roteirista.png",
        "cor": "#d99a1e",
        "mesa": True,
    },
    "Pauteiro": {
        "exibicao": "Pauteiro",
        "cargo": "Pautas, ganchos e referências",
        "sprite": "Pauteiro.png",
        "cor": "#2f6b3a",
        "mesa": True,
    },
    "Designer": {
        "exibicao": "Designer",
        "cargo": "Miniaturas (thumbs) e identidade visual",
        "sprite": "Designer.png",
        "cor": "#7b3fe4",
        "mesa": True,
    },
    "Narrador": {
        "exibicao": "Narrador",
        "cargo": "Voz local e render na placa de vídeo",
        "sprite": "Narrador.png",
        "cor": "#0f8a8f",
        "mesa": True,
    },
    "Carregador": {
        "exibicao": "Carregador",
        "cargo": "Navegador, clipes e publicação (só com ok)",
        "sprite": "Carregador.png",
        "cor": "#6b3b1f",
        "mesa": False,
    },
    "Shorteiro": {
        "exibicao": "Shorteiro",
        "cargo": "Shorts em série a partir de referências",
        "sprite": "Shorteiro.png",
        "cor": "#e0661b",
        "mesa": False,
    },
    "Analista": {
        "exibicao": "Analista",
        "cargo": "Nota semanal dos canais e anti-flop",
        "sprite": "Analista.png",
        "cor": "#18a5c9",
        "mesa": False,
    },
    "Estrategista": {
        "exibicao": "Estrategista",
        "cargo": "Estratégia dos canais e caçador de nichos",
        "sprite": "Estrategista.png",
        "cor": "#3b2f9e",
        "mesa": False,
    },
    "Construtor": {
        "exibicao": "Construtor",
        "cargo": "Constrói e conserta a esteira e a Vila",
        "sprite": "Construtor.png",
        "cor": "#4b5563",
        "mesa": False,
    },
    "Vigia": {
        "exibicao": "Vigia",
        "cargo": "Ronda automática a cada 15 min (sincronia, fila e ordens)",
        "sprite": "",
        "cor": "#0ea5e9",
        "mesa": False,
    },
}


def _montar_agentes_info():
    ids = cv.descobrir_agentes_ids()
    info = {}
    for nome, base in _AGENTES_BASE.items():
        d = dict(base)
        d["id"] = ids.get(nome, "")
        info[nome] = d
    return info


AGENTES_INFO = _montar_agentes_info()
ID_PARA_AGENTE = {info["id"]: nome for nome, info in AGENTES_INFO.items() if info.get("id")}

_MIDIA_LOCK = threading.Lock()
_MIDIA_MAP = {}

_AG_ID_CACHE = {}
_AG_TAIL_CACHE = {}
_CX_ID_CACHE = {}
_CX_TAIL_CACHE = {}
_CL_TAIL_CACHE = {}

_SYS_LOCK = threading.Lock()
_SYS_INFO = {
    "claude_ativos": {},
    "render_procs": [],
    "gpu": None,
    "atualizado_ts": 0.0,
}


def sem_caminho(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"[A-Za-z]:\\(?:[^\\;,()\[\]\n\"]+\\)*([^\\;,()\[\]\s\"]+)", r"\1", str(s))
    s = re.sub(r"/(?:[^/\s;,()\[\]\"]+/)*([^/\s;,()\[\]\"]+)", r"\1", s)
    return s


def _unquote_json(val):
    if isinstance(val, str):
        s = val.strip()
        if (s.startswith('"') and s.endswith('"')) or (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
            try:
                return json.loads(s)
            except Exception:
                return val
    return val


def _tail_lines(path: Path, max_bytes: int = 65536):
    try:
        sz = path.stat().st_size
        with path.open("rb") as f:
            if sz > max_bytes:
                f.seek(sz - max_bytes)
                raw = f.read()
                nl = raw.find(b"\n")
                if nl >= 0:
                    raw = raw[nl + 1 :]
            else:
                raw = f.read()
        return [ln for ln in raw.decode("utf-8", errors="ignore").splitlines() if ln.strip()]
    except Exception:
        return []


def _parse_iso_ts(s: str):
    if not s:
        return None
    try:
        s = str(s).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return dt.datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def _pid_vivo(pid) -> bool:
    try:
        pid = int(pid)
        if pid <= 0:
            return False
    except Exception:
        return False
    if os.name == "nt":
        try:
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            try:
                code = ctypes.c_ulong()
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == 259
                return True
            finally:
                k32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return False


def _inferir_canal_e_assunto(texto: str):
    t = (texto or "").lower()
    canal = ""
    for c in cv.CANAIS_LISTA:
        cid = str(c.get("id") or "").lower()
        nome = str(c.get("nome") or "").lower()
        pasta = str(c.get("pasta") or "").lower()
        if cid and (cid in t or (nome and nome in t) or (pasta and pasta in t)):
            canal = c["id"]
            break

    assunto = ""
    for pat in (
        r"([a-z0-9_]+-20\d\d-\d\d-[a-z0-9-]+)",
        r"(video\s*\d+)",
        r"(short\s*\d+)",
    ):
        m = re.search(pat, t)
        if m:
            assunto = m.group(1).strip("[]().:,;\"'")
            break
    return canal, assunto


def _traduzir_acao_openbot(act: str) -> str:
    mapa = {
        "send_message": "enviando mensagem para a equipe",
        "query_data": "consultando tabela da esteira",
        "execute_data": "atualizando tabela da esteira",
        "attach_files_to_response": "anexando arquivos de entrega",
        "generate_image": "gerando imagem",
        "list_agents": "verificando equipe",
        "list_routines": "lendo rotinas",
        "update_routine": "atualizando rotina",
        "dashboard": "atualizando painel",
        "start_task": "abrindo tarefa de vídeo",
        "message_task": "avisando condutor",
    }
    return mapa.get(act, f"usando {act}")


def _traduzir_tool_ag(tc: dict) -> str:
    name = tc.get("name") or ""
    args = tc.get("args") or {}
    if not isinstance(args, dict):
        args = {}
    args = {k: _unquote_json(v) for k, v in args.items()}

    if name == "call_mcp_tool":
        tname = str(args.get("ToolName") or "")
        sname = str(args.get("ServerName") or "")
        inner = _unquote_json(args.get("Arguments"))
        if tname in ("tool_call", "tool_describe") and isinstance(inner, dict):
            sub_name = inner.get("name") or ""
            if sub_name.startswith("openbot_browser."):
                act = sub_name.split(".", 1)[1]
                mapa = {
                    "snapshot": "inspecionando página no navegador",
                    "navigate": "abrindo site no navegador",
                    "click": "clicando na página",
                    "type": "digitando no navegador",
                    "run_script": "analisando página no navegador",
                    "open": "abrindo aba do navegador",
                    "list_tabs": "verificando abas do navegador",
                    "screenshot": "tirando print no navegador",
                }
                return mapa.get(act, f"usando navegador ({act})")
            if sub_name.startswith("openbot."):
                return _traduzir_acao_openbot(sub_name.split(".", 1)[1])
            return sub_name or sname or "chamando ferramenta"
        if sname == "openbot" and tname:
            return _traduzir_acao_openbot(tname)
        if sname == "openbot_browser" and tname:
            return f"usando navegador ({tname})"
        return f"ferramenta {sname}.{tname}".strip(".")

    if name == "run_command":
        ts = args.get("toolSummary")
        return str(ts)[:55] if ts else "executando comando no PC"
    if name in ("edit_file", "write_file"):
        p = args.get("Path") or ""
        fn = os.path.basename(str(p)) if p else "arquivo"
        return f"editando {fn}"[:55]
    if name == "read_file":
        p = args.get("Path") or ""
        fn = os.path.basename(str(p)) if p else "arquivo"
        return f"lendo {fn}"[:55]
    if name == "search_web":
        return "pesquisando na web"
    if name == "invoke_subagent":
        return "coordenando subagente"
    return f"executando {name}"[:55] if name else "trabalhando"


def _coletar_antigravity(agora_ts: float):
    if not cv.telemetria_ativa("ler_logs_provedores_locais") or not ID_PARA_AGENTE:
        return []
    base = Path.home() / ".gemini" / "antigravity-acp" / "brain"
    if not base.exists():
        return []
    achados = []
    lim_24h = agora_ts - 86400
    for tr in base.glob("*/.system_generated/logs/transcript.jsonl"):
        try:
            st = tr.stat()
        except Exception:
            continue
        if st.st_mtime < lim_24h:
            continue
        cid = tr.parent.parent.parent.name
        ag_id = _AG_ID_CACHE.get(cid)
        if ag_id is None:
            ag_id = ""
            full = tr.with_name("transcript_full.jsonl")
            fonte = full if full.exists() else tr
            try:
                with fonte.open(encoding="utf-8", errors="ignore") as f:
                    l1 = f.readline()
                m = re.search(r'"id"\s*:\s*"(agent-[0-9a-f-]+)"', l1)
                if not m:
                    m = re.search(r"OpenBot[\\/]+Agents[\\/]+(agent-[0-9a-f-]+)", l1)
                if m:
                    ag_id = m.group(1)
            except Exception:
                pass
            _AG_ID_CACHE[cid] = ag_id
        if not ag_id or ag_id not in ID_PARA_AGENTE:
            continue

        cached = _AG_TAIL_CACHE.get(str(tr))
        if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
            parsed = cached[2]
        else:
            lines = _tail_lines(tr, 65536)
            parsed = {"last_ts": st.st_mtime, "ativo": False, "acao": "", "resumo": "", "canal": "", "assunto": ""}
            if lines:
                objs = []
                for ln in lines[-20:]:
                    try:
                        objs.append(json.loads(ln))
                    except Exception:
                        pass
                if objs:
                    last = objs[-1]
                    ltype = last.get("type", "")
                    lstatus = last.get("status", "")
                    tcs = last.get("tool_calls") or []
                    last_ts = _parse_iso_ts(last.get("created_at")) or st.st_mtime
                    parsed["last_ts"] = last_ts

                    acao, resumo, tudo_txt = "", "", []
                    for o in reversed(objs):
                        if not acao and o.get("tool_calls"):
                            acao = _traduzir_tool_ag(o["tool_calls"][0])
                        c = str(o.get("content") or o.get("text") or "")
                        if c:
                            tudo_txt.append(c[:400])
                        if not resumo and o.get("type") == "PLANNER_RESPONSE" and not o.get("tool_calls") and c.strip():
                            resumo = sem_caminho(c.strip().splitlines()[0])[:110]
                        if o.get("tool_calls"):
                            tudo_txt.append(json.dumps(o["tool_calls"][0], ensure_ascii=False)[:400])
                    canal, assunto = _inferir_canal_e_assunto(" ".join(tudo_txt))
                    parsed["canal"] = canal
                    parsed["assunto"] = assunto
                    parsed["acao"] = acao or "em atividade"
                    parsed["resumo"] = resumo or acao or "em atividade"

                    idade = agora_ts - st.st_mtime
                    if (
                        (ltype == "PLANNER_RESPONSE" and bool(tcs) and idade < 900)
                        or (ltype in ("GENERIC", "USER_INPUT") and idade < 180)
                        or (lstatus and lstatus != "DONE" and idade < 180)
                    ):
                        parsed["ativo"] = True
            _AG_TAIL_CACHE[str(tr)] = (st.st_mtime, st.st_size, parsed)

        idade = max(0.0, agora_ts - parsed["last_ts"])
        ativo = bool(parsed["ativo"] and (agora_ts - st.st_mtime) < 900)
        achados.append(
            {
                "agente": ID_PARA_AGENTE[ag_id],
                "provider": "antigravity",
                "ativo": ativo,
                "ultimo_ts": parsed["last_ts"],
                "ha_seg": int(idade),
                "acao": parsed["acao"],
                "resumo": parsed["resumo"],
                "canal": parsed["canal"],
                "assunto": parsed["assunto"],
            }
        )
    return achados


def _traduzir_tool_cx(name: str) -> str:
    if not name:
        return "trabalhando"
    mapa = {
        "shell": "rodando comando",
        "run_command": "rodando comando",
        "read_file": "lendo arquivo",
        "write_file": "escrevendo arquivo",
        "edit_file": "editando arquivo",
        "send_message": "enviando mensagem para a equipe",
        "attach_files_to_response": "anexando arquivos de entrega",
        "query_data": "consultando banco de dados",
        "execute_data": "atualizando tabela da esteira",
        "start_task": "abrindo tarefa de vídeo",
        "message_task": "avisando condutor do vídeo",
        "openbot_browser.snapshot": "lendo tela do navegador",
        "openbot_browser.navigate": "abrindo página no navegador",
        "openbot_browser.click": "clicando no navegador",
        "openbot_browser.type": "digitando no navegador",
    }
    if name in mapa:
        return mapa[name]
    if "browser" in name:
        return "usando navegador"
    return f"usando {name}"[:50]


def _coletar_codex(agora_ts: float):
    if not cv.telemetria_ativa("ler_logs_provedores_locais") or not ID_PARA_AGENTE:
        return []
    base = Path.home() / ".codex" / "sessions"
    if not base.exists():
        return []
    hoje = dt.datetime.now()
    ontem = hoje - dt.timedelta(days=1)
    pastas = [base / f"{d.year:04d}" / f"{d.month:02d}" / f"{d.day:02d}" for d in (hoje, ontem)]
    achados = []
    for pdir in pastas:
        if not pdir.exists():
            continue
        for f in pdir.glob("rollout-*.jsonl"):
            try:
                st = f.stat()
            except Exception:
                continue
            if agora_ts - st.st_mtime > 86400:
                continue
            ag_id = _CX_ID_CACHE.get(str(f))
            if ag_id is None:
                ag_id = ""
                try:
                    with f.open(encoding="utf-8", errors="ignore") as fp:
                        l1 = fp.readline()
                    m = re.search(r"OpenBot[\\/]+Agents[\\/]+(agent-[0-9a-f-]+)", l1)
                    if m:
                        ag_id = m.group(1)
                except Exception:
                    pass
                _CX_ID_CACHE[str(f)] = ag_id
            if not ag_id or ag_id not in ID_PARA_AGENTE:
                continue

            cached = _CX_TAIL_CACHE.get(str(f))
            if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
                parsed = cached[2]
            else:
                lines = _tail_lines(f, 65536)
                parsed = {"last_ts": st.st_mtime, "started_ts": 0.0, "ended_ts": 0.0, "acao": "", "resumo": "", "canal": "", "assunto": ""}
                tudo = []
                for ln in lines[-40:]:
                    try:
                        o = json.loads(ln)
                    except Exception:
                        continue
                    ts = _parse_iso_ts(o.get("timestamp")) or st.st_mtime
                    parsed["last_ts"] = max(parsed["last_ts"], ts)
                    otype = o.get("type")
                    pl = o.get("payload") or {}
                    ptype = pl.get("type")
                    if otype == "event_msg" and ptype == "task_started":
                        parsed["started_ts"] = max(parsed["started_ts"], ts)
                    elif otype == "event_msg" and ptype in ("task_complete", "turn_aborted"):
                        parsed["ended_ts"] = max(parsed["ended_ts"], ts)
                        msg = str(pl.get("last_agent_message") or "").strip()
                        if msg:
                            parsed["resumo"] = sem_caminho(msg.splitlines()[0])[:110]
                            tudo.append(msg[:350])
                    elif otype == "response_item" and ptype == "function_call":
                        parsed["acao"] = _traduzir_tool_cx(pl.get("name", ""))
                        tudo.append(str(pl.get("arguments") or "")[:350])
                    elif otype == "response_item" and ptype == "message":
                        c = pl.get("content")
                        if isinstance(c, list):
                            for item in c:
                                if isinstance(item, dict) and item.get("text"):
                                    tudo.append(str(item["text"])[:250])
                canal, assunto = _inferir_canal_e_assunto(" ".join(tudo))
                parsed["canal"] = canal
                parsed["assunto"] = assunto
                if not parsed["acao"]:
                    parsed["acao"] = "analisando" if parsed["started_ts"] > parsed["ended_ts"] else "respondeu"
                if not parsed["resumo"]:
                    parsed["resumo"] = parsed["acao"]
                _CX_TAIL_CACHE[str(f)] = (st.st_mtime, st.st_size, parsed)

            ativo = (parsed["started_ts"] > parsed["ended_ts"]) and ((agora_ts - st.st_mtime) < 300)
            idade = max(0.0, agora_ts - parsed["last_ts"])
            achados.append(
                {
                    "agente": ID_PARA_AGENTE[ag_id],
                    "provider": "codex",
                    "ativo": ativo,
                    "ultimo_ts": parsed["last_ts"],
                    "ha_seg": int(idade),
                    "acao": parsed["acao"],
                    "resumo": parsed["resumo"],
                    "canal": parsed["canal"],
                    "assunto": parsed["assunto"],
                }
            )
    return achados


def _coletar_claude_logs(agora_ts: float):
    if not cv.telemetria_ativa("ler_logs_provedores_locais") or not ID_PARA_AGENTE:
        return []
    base = Path.home() / ".claude" / "projects"
    if not base.exists():
        return []
    achados = []
    lim_24h = agora_ts - 86400
    for d in base.glob("*-OpenBot-Agents-agent-*"):
        m = re.search(r"(agent-[0-9a-f-]+)$", d.name)
        if not m or m.group(1) not in ID_PARA_AGENTE:
            continue
        agente = ID_PARA_AGENTE[m.group(1)]
        for f in d.glob("*.jsonl"):
            try:
                st = f.stat()
            except Exception:
                continue
            if st.st_mtime < lim_24h:
                continue
            cached = _CL_TAIL_CACHE.get(str(f))
            if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
                parsed = cached[2]
            else:
                lines = _tail_lines(f, 32768)
                parsed = {"last_ts": st.st_mtime, "ativo": False, "acao": "respondeu", "resumo": "", "canal": "", "assunto": ""}
                tudo = []
                last_role = ""
                has_tool_use = False
                for ln in lines[-12:]:
                    try:
                        o = json.loads(ln)
                    except Exception:
                        continue
                    ts = _parse_iso_ts(o.get("timestamp"))
                    if ts:
                        parsed["last_ts"] = max(parsed["last_ts"], ts)
                    msg = o.get("message") or {}
                    if msg.get("role"):
                        last_role = msg["role"]
                        c = msg.get("content")
                        if isinstance(c, list):
                            has_tool_use = any(isinstance(x, dict) and x.get("type") == "tool_use" for x in c)
                            for x in c:
                                if isinstance(x, dict):
                                    if x.get("type") == "tool_use":
                                        parsed["acao"] = f"usando {x.get('name', 'ferramenta')}"[:50]
                                    elif x.get("text"):
                                        txt = str(x["text"]).strip()
                                        if txt:
                                            parsed["resumo"] = sem_caminho(txt.splitlines()[0])[:110]
                                            tudo.append(txt[:300])
                canal, assunto = _inferir_canal_e_assunto(" ".join(tudo))
                parsed["canal"] = canal
                parsed["assunto"] = assunto
                parsed["ativo"] = (has_tool_use or last_role == "user") and ((agora_ts - st.st_mtime) < 180)
                _CL_TAIL_CACHE[str(f)] = (st.st_mtime, st.st_size, parsed)
            idade = max(0.0, agora_ts - parsed["last_ts"])
            achados.append(
                {
                    "agente": agente,
                    "provider": "claude",
                    "ativo": bool(parsed["ativo"] and (agora_ts - st.st_mtime) < 180),
                    "ultimo_ts": parsed["last_ts"],
                    "ha_seg": int(idade),
                    "acao": parsed["acao"],
                    "resumo": parsed["resumo"] or parsed["acao"],
                    "canal": parsed["canal"],
                    "assunto": parsed["assunto"],
                }
            )
    return achados


def _coletar_browser_screenshots(agora_ts: float):
    if not cv.telemetria_ativa("ler_screenshots_navegador") or not AGENTS_DIR.exists():
        return []
    achados = []
    for nome, info in AGENTES_INFO.items():
        if not info.get("id"):
            continue
        bdir = AGENTS_DIR / info["id"] / "browser-screenshots"
        if not bdir.exists():
            continue
        try:
            itens = list(bdir.iterdir())
        except Exception:
            continue
        if not itens:
            continue
        mais_novo = max((p.stat().st_mtime for p in itens if p.is_file()), default=0.0)
        if mais_novo and (agora_ts - mais_novo) < 86400:
            idade = agora_ts - mais_novo
            achados.append(
                {
                    "agente": nome,
                    "provider": "navegador",
                    "ativo": idade < 120,
                    "ultimo_ts": mais_novo,
                    "ha_seg": int(idade),
                    "acao": "inspecionando no navegador",
                    "resumo": f"print no navegador há {int(idade // 60)} min" if idade >= 60 else "inspecionando tela no navegador agora",
                    "canal": "",
                    "assunto": "",
                }
            )
    return achados


EXTS_MIDIA_SEGURA = {".mp4", ".webm", ".mp3", ".wav", ".ogg", ".png", ".jpg", ".jpeg", ".webp"}
EXTS_TEXTO_SEGURO = {".md", ".txt", ".log", ".json", ".jsonl", ".csv", ".yml", ".yaml", ".srt", ".vtt"}


def _registrar_midia(caminho: Path, raizes_permitidas: list[Path], modo: str | None = None) -> str:
    if not caminho or not raizes_permitidas:
        return ""
    try:
        if caminho.is_symlink():
            return ""
        real = caminho.resolve()
    except (OSError, ValueError):
        return ""
    if not real.exists() or not real.is_file() or not cv.esta_dentro(real, raizes_permitidas):
        return ""
    ext = real.suffix.lower()
    if modo == "midia":
        modo_efetivo = "midia" if ext in EXTS_MIDIA_SEGURA else "anexo"
    elif modo == "texto":
        if ext not in EXTS_TEXTO_SEGURO:
            return ""
        modo_efetivo = "texto"
    else:
        if ext in EXTS_MIDIA_SEGURA:
            modo_efetivo = "midia"
        elif ext in EXTS_TEXTO_SEGURO:
            modo_efetivo = "texto"
        else:
            modo_efetivo = "anexo"
    norm = os.path.normcase(str(real))
    tok = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:14]
    with _MIDIA_LOCK:
        _MIDIA_MAP[tok] = {"path": real, "modo": modo_efetivo}
    return tok


def resolver_midia_info(token: str, modo: str | None = None):
    if not token or not re.match(r"^[0-9a-f]{10,20}$", token):
        return None, None
    with _MIDIA_LOCK:
        item = _MIDIA_MAP.get(token)
    if not isinstance(item, dict):
        return None, None
    p = item.get("path")
    m = item.get("modo") or "anexo"
    if modo and m != modo:
        return None, None
    if p and p.exists() and p.is_file():
        return p, m
    return None, None


def resolver_midia(token: str, modo: str | None = None):
    p, _ = resolver_midia_info(token, modo=modo)
    return p


def _coletar_transfers(agora_ts: float):
    if not cv.telemetria_ativa("ler_transfers_openbot") or not SHARED_TRANSFERS.exists():
        return []
    raiz_transfers = SHARED_TRANSFERS.resolve()
    entregas = []
    lim = agora_ts - 86400
    for meta in SHARED_TRANSFERS.glob("*/.openbot-transfer.json"):
        try:
            meta_dir = meta.parent.resolve()
            if not cv.esta_dentro(meta_dir, [raiz_transfers], estrito=True):
                continue
            st = meta.stat()
            if st.st_mtime < lim:
                continue
            d = json.loads(meta.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        if d.get("kind") != "message-transfer":
            continue
        sender_id = (d.get("sender") or {}).get("agentId", "")
        de = ID_PARA_AGENTE.get(sender_id, "")
        if not de:
            continue
        recips = [ID_PARA_AGENTE.get(r, r) for r in (d.get("recipientAgentIds") or [])]
        para = recips[0] if recips else "Equipe"
        ts = _parse_iso_ts(d.get("createdAt")) or st.st_mtime
        arqs = []
        canal_inf, assunto_inf = "", ""
        for att in d.get("attachments") or []:
            rel = str(att.get("relativePath") or att.get("name") or "").strip()
            if not rel:
                continue
            cand = meta_dir / rel
            try:
                if cand.is_symlink():
                    continue
                ap = cand.resolve()
            except (OSError, ValueError):
                continue
            if not ap.exists() or not ap.is_file() or not cv.esta_dentro(ap, [meta_dir], estrito=True):
                continue
            tok = _registrar_midia(ap, [meta_dir])
            if not tok:
                continue
            c1, a1 = _inferir_canal_e_assunto(att.get("name", ""))
            canal_inf = canal_inf or c1
            assunto_inf = assunto_inf or a1
            arqs.append(
                {
                    "nome": att.get("name") or ap.name,
                    "kind": att.get("previewKind") or att.get("kind") or "file",
                    "mime": att.get("mimeType") or "",
                    "bytes": att.get("size") or ap.stat().st_size,
                    "token": tok,
                }
            )
        if not arqs:
            continue
        dt_loc = dt.datetime.fromtimestamp(ts)
        entregas.append(
            {
                "id": d.get("transferId") or meta.parent.name,
                "de": de,
                "de_exibicao": AGENTES_INFO[de]["exibicao"],
                "para": para,
                "para_exibicao": AGENTES_INFO.get(para, {}).get("exibicao", para),
                "ts": ts,
                "hora": dt_loc.strftime("%H:%M"),
                "ha_min": max(0, int((agora_ts - ts) // 60)),
                "canal": canal_inf or (CANAIS_IDS[0] if CANAIS_IDS else ""),
                "assunto": assunto_inf or (arqs[0]["nome"][:32]),
                "arquivos": arqs,
            }
        )
    entregas.sort(key=lambda x: x["ts"], reverse=True)
    return entregas[:15]


def atualizar_sistema_bg():
    """Coleta processos ativos (opt-in) e nvidia-smi (opt-in) sem bloquear HTTP."""
    agora_ts = time.time()
    claude_ativos = {}
    render_procs = []
    if os.name == "nt" and cv.telemetria_ativa("inspecionar_processos_windows"):
        ps_cmd = (
            "Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('claude.exe','ffmpeg.exe','chrome-headless-shell.exe') } | "
            "Select-Object ProcessId, Name, CommandLine | ConvertTo-Json -Compress"
        )
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True, text=True, timeout=6, creationflags=CREATE_NO_WINDOW, encoding="utf-8", errors="ignore"
            )
            txt = (r.stdout or "").strip()
            if txt:
                rows = json.loads(txt)
                if isinstance(rows, dict):
                    rows = [rows]
                for row in rows:
                    name = (row.get("Name") or "").lower()
                    cmd = row.get("CommandLine") or ""
                    pid = row.get("ProcessId")
                    if name == "claude.exe":
                        m = re.search(r"--add-dir=[^\s]*?(agent-[0-9a-f-]+)", cmd)
                        if m and m.group(1) in ID_PARA_AGENTE:
                            ag = ID_PARA_AGENTE[m.group(1)]
                            claude_ativos[ag] = {"pid": pid, "ts": agora_ts}
                    elif name in ("ffmpeg.exe", "chrome-headless-shell.exe"):
                        render_procs.append({"pid": pid, "nome": name})
        except Exception:
            pass

    gpu = None
    if cv.telemetria_ativa("consultar_gpu_nvidia"):
        try:
            kw = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=4, encoding="utf-8", errors="ignore", **kw
            )
            ln = (r.stdout or "").strip().splitlines()
            if ln:
                partes = [p.strip() for p in ln[0].split(",")]
                if len(partes) >= 4:
                    gpu = {
                        "uso": int(float(partes[0])),
                        "vram_usada": int(float(partes[1])),
                        "vram_total": int(float(partes[2])),
                        "temp": int(float(partes[3])),
                    }
        except Exception:
            pass

    with _SYS_LOCK:
        _SYS_INFO["claude_ativos"] = claude_ativos
        _SYS_INFO["render_procs"] = render_procs
        _SYS_INFO["gpu"] = gpu
        _SYS_INFO["atualizado_ts"] = agora_ts


def _ler_placa():
    if not TRAVA_ARQ.exists():
        return None
    try:
        d = json.loads(TRAVA_ARQ.read_text(encoding="utf-8"))
        pid = d.get("pid")
        if pid and not _pid_vivo(pid):
            return None
        return d
    except Exception:
        return None


def _ler_vez():
    out = {}
    if not VEZ_DIR.exists():
        return out
    for f in VEZ_DIR.glob("*.json"):
        try:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
    return out


def _ler_portoes():
    try:
        d = json.loads(PORTOES_ARQ.read_text(encoding="utf-8"))
        return {
            "aprovacao_roteiro": bool(d.get("aprovacao_roteiro", True)),
            "aprovacao_voz": bool(d.get("aprovacao_voz", True)),
        }
    except Exception:
        return {"aprovacao_roteiro": True, "aprovacao_voz": True}


def _ler_fila():
    try:
        if not FILA_ARQ.exists():
            return None, None
        st = FILA_ARQ.stat()
        idade_h = (time.time() - st.st_mtime) / 3600.0
        if idade_h > 48.0:
            return None, dt.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m %H:%M")
        d = json.loads(FILA_ARQ.read_text(encoding="utf-8"))
        rows = d if isinstance(d, list) else d.get("rows", [])
        return rows, dt.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m %H:%M")
    except Exception:
        return None, None


def _ler_notas():
    try:
        if not NOTAS_ARQ.exists():
            return {}
        if time.time() - NOTAS_ARQ.stat().st_mtime > 30 * 86400:
            return {}
        rows = json.loads(NOTAS_ARQ.read_text(encoding="utf-8"))
        rows = rows if isinstance(rows, list) else rows.get("rows", [])
    except Exception:
        return {}
    mapa_canal = {}
    for cid, casa_nome, _ in CANAIS:
        mapa_canal[cid.lower()] = cid
        mapa_canal[casa_nome.replace("Casa ", "").lower()] = cid
        mapa_canal[cv.CANAIS_NOMES.get(cid, "").lower()] = cid
    out = {}
    for r in sorted(rows, key=lambda x: x.get("criado_em") or ""):
        c = mapa_canal.get((r.get("canal") or "").lower())
        if not c:
            continue
        obs = r.get("observacao") or ""
        sem = obs.lower().startswith("sem dados") or (r.get("nota") in (None, "", "?") and all(r.get(k) is None for k in ("views_7d", "ctr_medio", "retencao_media")))
        out[c] = {
            "n": "?" if sem else (r.get("nota") or "?"),
            "obs": "sem dados do YouTube" if sem else obs[:90],
            "sem": r.get("semana") or "",
        }
    return out


def _ler_ordens():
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
    return list(reversed(out[-25:]))


def _caminho_seguro(raw, raizes: list[Path]) -> Path | None:
    if not raw or not raizes:
        return None
    try:
        p = Path(str(raw))
        if p.is_symlink():
            return None
        r = p.resolve()
    except (OSError, ValueError):
        return None
    return r if cv.esta_dentro(r, raizes) else None


def _coletar_ativos_video(d: dict):
    ativos = {
        "roteiro": None,
        "audio_voz": None,
        "previa_iphone": None,
        "previa_celular": None,
        "folha": None,
        "thumbs": [],
        "ficha": None,
        "boletins": [],
        "log": None,
        "titulos_sugeridos": [],
    }

    canal_dir = CANAIS_DIRS.get(d.get("canal", ""))
    raizes_canal = [canal_dir.resolve()] if (canal_dir and canal_dir.exists()) else []

    p_rot = _caminho_seguro(d.get("roteiro"), raizes_canal)
    if p_rot and p_rot.exists():
        tok = _registrar_midia(p_rot, raizes_canal, modo="texto")
        if tok:
            ativos["roteiro"] = {"nome": p_rot.name, "token": tok}

    ed = _caminho_seguro(d.get("pasta_edicao"), raizes_canal)
    br = _caminho_seguro(d.get("pasta_bruta"), raizes_canal)
    cor = _caminho_seguro(d.get("correio"), raizes_canal)
    tema_pasta = ed.name if ed else ""

    if br and br.exists():
        mp3 = br / "narracao-previa-iphone.mp3"
        wav = _caminho_seguro(d.get("narracao"), raizes_canal) if d.get("narracao") else (br / "narracao-completa.wav")
        if mp3.exists():
            tok = _registrar_midia(mp3, raizes_canal, modo="midia")
            if tok:
                ativos["audio_voz"] = {"nome": mp3.name, "token": tok, "mime": "audio/mpeg"}
        elif wav and wav.exists():
            tok = _registrar_midia(wav, raizes_canal, modo="midia")
            if tok:
                ativos["audio_voz"] = {"nome": wav.name, "token": tok, "mime": "audio/wav"}

    for k_est, k_att, suf in (
        ("previa_iphone", "previa_iphone", "-previa-iphone.mp4"),
        ("previa_celular", "previa_celular", "-previa-celular.mp4"),
    ):
        cand = _caminho_seguro(d.get(k_est), raizes_canal)
        if (not cand or not cand.exists()) and cor and cor.exists() and k_att == "previa_iphone":
            hits = list(cor.glob("*-previa-iphone.mp4"))
            if hits:
                cand = _caminho_seguro(hits[0], raizes_canal)
        if (not cand or not cand.exists()) and ed and ed.exists():
            hits = list(ed.glob(f"*{suf}"))
            if hits:
                cand = _caminho_seguro(hits[0], raizes_canal)
        if cand and cand.exists():
            tok = _registrar_midia(cand, raizes_canal, modo="midia")
            if tok:
                ativos[k_att] = {
                    "nome": cand.name,
                    "token": tok,
                    "mb": round(cand.stat().st_size / (1024 * 1024), 1),
                }

    folha = _caminho_seguro(d.get("folha"), raizes_canal)
    if (not folha or not folha.exists()) and ed and ed.exists():
        hits = list(ed.glob("*folha*.jpg")) + list(ed.glob("*folha*.png"))
        if hits:
            folha = _caminho_seguro(hits[0], raizes_canal)
    if folha and folha.exists():
        tok = _registrar_midia(folha, raizes_canal, modo="midia")
        if tok:
            ativos["folha"] = {"nome": folha.name, "token": tok}

    thumb_pastas = []
    if cor and cor.exists():
        thumb_pastas.append(cor)
    if canal_dir and canal_dir.exists() and tema_pasta:
        tp_cand = _caminho_seguro(canal_dir / "05-thumbnails" / tema_pasta, raizes_canal)
        if tp_cand and tp_cand.exists():
            thumb_pastas.append(tp_cand)
    vistos_thumb = set()
    for tp in thumb_pastas:
        if not tp.exists():
            continue
        for img in sorted(tp.glob("*.jpg")) + sorted(tp.glob("*.png")) + sorted(tp.glob("*.webp")):
            if "folha" in img.name.lower() or img.name in vistos_thumb:
                continue
            tok = _registrar_midia(img, raizes_canal, modo="midia")
            if not tok:
                continue
            vistos_thumb.add(img.name)
            m = re.search(r"thumb[-_]?([A-C1-3])", img.name, re.I)
            letra = {"1": "A", "2": "B", "3": "C"}.get(m.group(1).upper(), m.group(1).upper()) if m else ""
            ativos["thumbs"].append({"letra": letra, "nome": img.name, "token": tok})

    ficha_cands = []
    if cor and cor.exists():
        ficha_cands.append(cor / "publicacao.md")
    if ed and ed.exists():
        ficha_cands.extend([ed / "ficha-de-publicacao.md", ed / "publicacao.md"])
    if p_rot:
        ficha_cands.append(p_rot.with_name("ficha-de-publicacao.md"))
    for fc in ficha_cands:
        fc_seg = _caminho_seguro(fc, raizes_canal)
        if fc_seg and fc_seg.exists():
            tok = _registrar_midia(fc_seg, raizes_canal, modo="texto")
            if not tok:
                continue
            ativos["ficha"] = {"nome": fc_seg.name, "token": tok}
            try:
                txt = fc_seg.read_text(encoding="utf-8", errors="ignore")
                tits = re.findall(r"(?m)^(?:#+\s*|[-*]\s*|\*\*)?(?:T[íi]tulo\s*)?([123])[\).:\-\*]+\s*(.+)$", txt)
                if tits:
                    seen = {}
                    for num, t in tits:
                        if num not in seen and len(t.strip()) > 6:
                            seen[num] = t.strip().strip("*`")[:100]
                    ativos["titulos_sugeridos"] = [{"num": k, "titulo": seen[k]} for k in ("1", "2", "3") if k in seen]
            except Exception:
                pass
            break

    if ed and ed.exists():
        for b in sorted(ed.glob("*fiscal*.md")) + sorted(ed.glob("*boletim*.md")):
            tok = _registrar_midia(b, raizes_canal, modo="texto")
            if tok:
                ativos["boletins"].append({"nome": b.name, "token": tok})

    raw_key = str(d.get("key") or "")
    try:
        key_seg = cv.validar_identificador(raw_key, max_len=120)
        log_p = VIDEOS_DIR / f"{key_seg}.log"
        if log_p.exists():
            tok = _registrar_midia(log_p, [VIDEOS_DIR.resolve()], modo="texto")
            if tok:
                ativos["log"] = {"nome": log_p.name, "token": tok}
    except ValueError:
        pass

    return ativos


def _progresso_render_vivo(key: str):
    try:
        k = cv.validar_identificador(key, max_len=120)
    except ValueError:
        return ""
    rt = (VIDEOS_DIR / f"{k}.render.txt").resolve()
    if not rt.is_relative_to(VIDEOS_DIR.resolve()) or not rt.exists():
        return ""
    lines = _tail_lines(rt, 8192)
    for ln in reversed(lines):
        m = re.search(r"(\d+\s*/\s*\d+|\d+%|\d+:\d+)", ln)
        if m:
            return sem_caminho(ln.strip())[:80]
    return ""


def _ler_videos_e_correio(pl: dict):
    vids, publicados, correio = [], [], []
    if not VIDEOS_DIR.exists():
        return vids, publicados, correio

    for f in sorted(VIDEOS_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = d.get("key") or f.stem
        et = d.get("etapas", {})
        if d.get("arquivado"):
            continue
        if et.get("publicar", {}).get("status") == "ok":
            pub_det = et.get("publicar", {}).get("detalhe") or ""
            m_url = re.search(r"https?://\S+", pub_det)
            publicados.append(
                {
                    "key": key,
                    "nome_curto": key.split("-", 3)[-1] if "-" in key else key,
                    "canal": d.get("canal", ""),
                    "formato": d.get("formato", "longo"),
                    "quando": et.get("publicar", {}).get("quando", ""),
                    "link": m_url.group(0).rstrip(").,]") if m_url else "",
                }
            )
            continue

        atual = d.get("etapa_atual") or next((k for k in ORDEM if et.get(k, {}).get("status") != "ok"), None)
        if not atual:
            continue
        if all(et.get(nm, {}).get("status") == "ok" for nm in ORDEM):
            continue
        if et.get(atual, {}).get("status") == "ok":
            prox = next((nm for nm in ORDEM if et.get(nm, {}).get("status") != "ok"), None)
            if not prox:
                continue
            atual = prox

        st = et.get(atual, {})
        oks = sorted((v.get("quando", ""), k) for k, v in et.items() if v.get("status") == "ok" and v.get("quando"))
        de = de_et = ha = None
        if oks:
            de_et = oks[-1][1]
            de = ETAPA_PESSOA.get(de_et)
            try:
                ha = int((dt.datetime.now() - dt.datetime.strptime(oks[-1][0], "%Y-%m-%d %H:%M:%S")).total_seconds() // 60)
            except Exception:
                ha = None

        conversa = None
        for k, v in et.items():
            if k.startswith("fiscal") and v.get("status") == "falhou" and v.get("quando"):
                try:
                    m = int((dt.datetime.now() - dt.datetime.strptime(v["quando"], "%Y-%m-%d %H:%M:%S")).total_seconds() // 60)
                except Exception:
                    continue
                if conversa is None or m < conversa["min"]:
                    conversa = {"de": "Fiscal", "min": m, "txt": sem_caminho(v.get("detalhe") or "")[:90]}

        espera = bool(
            pl and atual in ("voz", "render") and st.get("status") == "rodando"
            and pl.get("key") != key and "placa" in (st.get("detalhe") or "").lower()
        )
        etapas_lista = []
        for nm in ORDEM:
            ev = et.get(nm) or {}
            etapas_lista.append(
                {
                    "id": nm,
                    "nome": ETAPA_NOME.get(nm, nm),
                    "quem": ETAPA_PESSOA.get(nm, "Diretor"),
                    "status": ev.get("status", "pendente"),
                    "quando": ev.get("quando", ""),
                    "detalhe": sem_caminho(ev.get("detalhe") or "")[:260],
                }
            )

        detalhe_limpo = sem_caminho(st.get("detalhe") or "")[:260]
        if atual == "render" and st.get("status") == "rodando" and not espera:
            prog = _progresso_render_vivo(key)
            if prog:
                detalhe_limpo = f"render ao vivo: {prog}"

        quem = ETAPA_PESSOA.get(atual, "Diretor")
        v_obj = {
            "key": key,
            "nome_curto": key.split("-", 3)[-1] if "-" in key else key,
            "canal": d.get("canal", ""),
            "formato": d.get("formato", "longo"),
            "etapa": atual,
            "etapa_nome": ETAPA_NOME.get(atual, atual),
            "status": st.get("status", ""),
            "detalhe": detalhe_limpo,
            "quem": quem,
            "quem_exibicao": AGENTES_INFO.get(quem, {}).get("exibicao", quem),
            "feitas": sum(1 for v in et.values() if v.get("status") == "ok"),
            "total": len(ORDEM),
            "de": de,
            "de_exibicao": AGENTES_INFO.get(de, {}).get("exibicao", de) if de else None,
            "de_etapa": ETAPA_NOME.get(de_et, de_et) if de_et else None,
            "ha": ha,
            "conversa": conversa,
            "espera": espera,
            "thumb_ok": et.get("thumb", {}).get("status") == "ok",
            "etapas": etapas_lista,
            "ativos": _coletar_ativos_video(d),
            "atualizado_em": d.get("atualizado_em", ""),
            "correio": bool(d.get("correio")),
        }
        vids.append(v_obj)

        if d.get("correio"):
            aprovado = et.get("aprovacao_final", {}).get("status") == "ok"
            correio.append(
                {
                    "key": key,
                    "nome_curto": v_obj["nome_curto"],
                    "canal": d.get("canal", ""),
                    "situ": "aprovado, falta 'pode publicar'" if aprovado else "esperando você",
                    "aprovado": aprovado,
                    "ativos": v_obj["ativos"],
                }
            )

    publicados.sort(key=lambda x: x.get("quando", ""), reverse=True)
    return vids, publicados[:5], correio


def _ler_eventos(n: int = 16, dias: int = 3):
    ev = []
    lim = time.time() - dias * 86400
    verbo_map = {
        "aprovacao_final": ("Você", "aprovou"),
        "publicar": ("Carregador", "publicou"),
        "aprovacao_roteiro": ("Você", "aprovou o roteiro"),
        "aprovacao_voz": ("Você", "aprovou a voz"),
        "voz": ("Narrador", "entregou a voz"),
    }
    if not VIDEOS_DIR.exists():
        return []
    for f in VIDEOS_DIR.glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = d.get("key", f.stem)
        curto = key.split("-", 3)[-1]
        for k, v in d.get("etapas", {}).items():
            if v.get("status") != "ok" or not v.get("quando"):
                continue
            if (v.get("detalhe") or "").startswith(("dispensado", "Short: sem thumb", "Short do longo")):
                continue
            quem, verbo = verbo_map.get(k, (ETAPA_PESSOA.get(k, "Diretor"), "entregou " + ETAPA_NOME.get(k, k)))
            ev.append((v["quando"], quem, verbo, d.get("canal", ""), curto, key))
        logf = f.with_suffix(".log")
        if logf.exists():
            try:
                for ln in logf.read_text(encoding="utf-8", errors="ignore").splitlines():
                    m = re.match(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] correio: .*\[([^\]]+)\]", ln)
                    if m and not m.group(2).startswith("sair"):
                        ev.append((m.group(1), "Carteiro", "levou ao correio", d.get("canal", ""), curto, key))
            except Exception:
                pass
    out = []
    for q, quem, verbo, canal, curto, key in sorted(set(ev), reverse=True):
        try:
            t = dt.datetime.strptime(q, "%Y-%m-%d %H:%M:%S")
        except Exception:
            continue
        if t.timestamp() < lim:
            continue
        out.append(
            {
                "t": t.strftime("%d/%m %H:%M"),
                "quem": quem,
                "quem_exibicao": AGENTES_INFO.get(quem, {}).get("exibicao", quem),
                "txt": verbo,
                "canal": canal,
                "v": curto,
                "key": key,
            }
        )
        if len(out) >= n:
            break
    return out


def _consolidar_agentes(vids: list, sinais: list, claude_ativos: dict, placa: dict, vez: dict):
    agentes = {}
    for nome, info in AGENTES_INFO.items():
        agentes[nome] = {
            "nome": nome,
            "exibicao": info["exibicao"],
            "cargo": info["cargo"],
            "sprite": info["sprite"],
            "cor": info["cor"],
            "mesa": info["mesa"],
            "estado": "livre",
            "acao": "",
            "resumo": "",
            "canal": "",
            "assunto": "",
            "ha_seg": None,
            "ha_min": None,
            "ultimo_ts": 0.0,
            "fonte": "",
            "videos": [],
        }

    for s in sinais:
        ag = agentes.get(s["agente"])
        if not ag:
            continue
        score_novo = (1 if s["ativo"] else 0, s["ultimo_ts"])
        score_atual = (1 if ag["estado"] == "trabalhando" else 0, ag["ultimo_ts"])
        if score_novo > score_atual:
            ag["ultimo_ts"] = s["ultimo_ts"]
            ag["ha_seg"] = s["ha_seg"]
            ag["ha_min"] = max(0, int(s["ha_seg"] // 60))
            ag["acao"] = s["acao"]
            ag["resumo"] = s["resumo"]
            ag["canal"] = s["canal"] or ag["canal"]
            ag["assunto"] = s["assunto"] or ag["assunto"]
            ag["fonte"] = s["provider"]
            if s["ativo"]:
                ag["estado"] = "trabalhando"
            elif s["ha_seg"] < 900 and ag["estado"] == "livre":
                ag["estado"] = "recente"

    for nome, pinfo in claude_ativos.items():
        ag = agentes.get(nome)
        if ag:
            ag["estado"] = "trabalhando"
            ag["ultimo_ts"] = max(ag["ultimo_ts"], pinfo["ts"])
            ag["ha_seg"] = 0
            ag["ha_min"] = 0
            if not ag["acao"]:
                ag["acao"] = "rodando rotina no OpenBot"
                ag["resumo"] = "executando em segundo plano"
            ag["fonte"] = ag["fonte"] or "claude-proc"

    for v in vids:
        quem = v["quem"]
        ag = agentes.get(quem)
        if not ag:
            continue
        ag["videos"].append(v["key"])
        if v["status"] == "precisa_de_voce" and ag["estado"] != "trabalhando":
            ag["estado"] = "esperando_voce"
            ag["acao"] = f"esperando você: {v['etapa_nome']}"
            ag["resumo"] = v["detalhe"] or v["nome_curto"]
            ag["canal"] = v["canal"]
            ag["assunto"] = v["nome_curto"]
        elif v["status"] == "rodando" and not v["espera"]:
            ag["estado"] = "trabalhando"
            ag["acao"] = v["etapa_nome"]
            ag["resumo"] = v["detalhe"] or v["nome_curto"]
            ag["canal"] = v["canal"]
            ag["assunto"] = v["nome_curto"]
            ag["fonte"] = ag["fonte"] or "esteira"

    if placa:
        ag = agentes["Narrador"]
        ag["estado"] = "trabalhando"
        ag["acao"] = placa.get("motivo") or "usando placa de vídeo"
        ag["resumo"] = f"{placa.get('motivo', '')} · {placa.get('key', '').split('-', 3)[-1]}"
        ag["canal"] = (placa.get("key") or "").split("-", 1)[0]
        ag["assunto"] = (placa.get("key") or "").split("-", 3)[-1]

    if "montador" in vez and agentes["Montador"]["estado"] == "livre":
        d = vez["montador"]
        agentes["Montador"]["estado"] = "trabalhando"
        agentes["Montador"]["acao"] = "montando no Remotion"
        agentes["Montador"]["assunto"] = (d.get("key") or "").split("-", 3)[-1]
        agentes["Montador"]["canal"] = (d.get("key") or "").split("-", 1)[0]

    return agentes


def _trabalhos_fora_esteira(agentes: dict, vids: list, entregas: list):
    keys_esteira = {v["key"] for v in vids}
    extras = []
    vistos = set()
    canal_padrao = CANAIS_IDS[0] if CANAIS_IDS else ""

    for nome, ag in agentes.items():
        if ag["estado"] in ("trabalhando", "recente") and not ag["videos"] and nome not in ("Construtor", "Vigia"):
            ass = ag["assunto"] or ag["acao"]
            if ass and not any(ass in k for k in keys_esteira):
                canal = ag["canal"] or canal_padrao
                chave = (nome, canal)
                if chave not in vistos:
                    vistos.add(chave)
                    extras.append(
                        {
                            "agente": nome,
                            "exibicao": ag["exibicao"],
                            "canal": canal,
                            "assunto": ass,
                            "acao": ag["acao"],
                            "resumo": ag["resumo"],
                            "estado": ag["estado"],
                            "ha_min": ag["ha_min"],
                        }
                    )

    for ent in entregas[:6]:
        if ent["ha_min"] <= 120:
            chave = (ent["de"], ent["canal"])
            if chave not in vistos:
                vistos.add(chave)
                extras.append(
                    {
                        "agente": ent["de"],
                        "exibicao": ent["de_exibicao"],
                        "canal": ent["canal"],
                        "assunto": ent["assunto"],
                        "acao": f"entregou para {ent['para_exibicao']}",
                        "resumo": ", ".join(a["nome"] for a in ent["arquivos"][:2]),
                        "estado": "recente",
                        "ha_min": ent["ha_min"],
                    }
                )
    return extras


def coletar(incluir_sistema_sync: bool = False):
    """Coleta todo o estado ao vivo da Vila."""
    if incluir_sistema_sync:
        atualizar_sistema_bg()

    agora_ts = time.time()
    with _SYS_LOCK:
        claude_ativos = dict(_SYS_INFO["claude_ativos"])
        render_procs = list(_SYS_INFO["render_procs"])
        gpu = dict(_SYS_INFO["gpu"]) if _SYS_INFO["gpu"] else None

    pl = _ler_placa()
    vez = _ler_vez()
    portoes = _ler_portoes()
    fila_rows, fila_em = _ler_fila()
    notas = _ler_notas()
    ordens = _ler_ordens()
    vids, publicados, correio = _ler_videos_e_correio(pl)
    entregas = _coletar_transfers(agora_ts)
    eventos = _ler_eventos()

    sinais = (
        _coletar_antigravity(agora_ts)
        + _coletar_codex(agora_ts)
        + _coletar_claude_logs(agora_ts)
        + _coletar_browser_screenshots(agora_ts)
    )
    agentes = _consolidar_agentes(vids, sinais, claude_ativos, pl, vez)
    fora_esteira = _trabalhos_fora_esteira(agentes, vids, entregas)

    canais_out = []
    for cid, nome, cor in CANAIS:
        cont = [[g, sum(1 for v in vids if v["canal"] == cid and v["etapa"] in ets)] for g, ets in GRUPOS]
        cor_n = sum(1 for c in correio if c["canal"] == cid)
        canais_out.append(
            {
                "id": cid,
                "nome": nome,
                "cor": cor,
                "esteira": cont + [["Correio", cor_n]],
                "nota": notas.get(cid),
            }
        )

    pendencias = [v for v in vids if v["status"] == "precisa_de_voce"]

    base_hash = {
        "v": [(v["key"], v["etapa"], v["status"], v["detalhe"], v["espera"], v["feitas"]) for v in vids],
        "ag": [(n, a["estado"], a["acao"], a["assunto"]) for n, a in sorted(agentes.items())],
        "ent": [e["id"] for e in entregas],
        "cor": [(c["key"], c["situ"]) for c in correio],
        "fl": fila_rows,
        "pt": portoes,
        "ord": [(o.get("id"), o.get("status")) for o in ordens],
        "pl": pl.get("key") if pl else None,
        "gpu_uso": gpu["uso"] if gpu else None,
    }
    hash_estado = hashlib.sha1(json.dumps(base_hash, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    sprites_disp = sorted(p.name for p in SPRITES_DIR.glob("*.png")) if SPRITES_DIR.exists() else []

    return {
        "gerado": dt.datetime.now().strftime("%d/%m %H:%M:%S"),
        "hora_servidor": dt.datetime.now().strftime("%H:%M:%S"),
        "hash_estado": hash_estado,
        "sprites_disponiveis": sprites_disp,
        "placa": (pl.get("motivo", "") + " · " + pl.get("key", "").split("-", 3)[-1]) if pl else "",
        "placa_detalhe": pl,
        "gpu": gpu,
        "render_procs": render_procs,
        "portoes": portoes,
        "canais": canais_out,
        "videos": vids,
        "pendencias": pendencias,
        "publicados_recentes": publicados,
        "correio": correio,
        "fila": fila_rows,
        "fila_atualizada_em": fila_em,
        "ordens": ordens,
        "agentes": agentes,
        "entregas_recentes": entregas,
        "fora_esteira": fora_esteira,
        "eventos": eventos,
    }


def demo_estado():
    """Dados de exemplo ao vivo para /?demo=1 ou servidor --demo, animando as 4 casas."""
    base = coletar(incluir_sistema_sync=False)
    base["demo"] = True
    base["gerado"] = "MODO DEMO · " + base["gerado"]
    c_ids = [c["id"] for c in base["canais"]]
    c1 = c_ids[0] if len(c_ids) > 0 else "canal_tech"
    c2 = c_ids[1] if len(c_ids) > 1 else c1
    c3 = c_ids[2] if len(c_ids) > 2 else c1
    c4 = c_ids[3] if len(c_ids) > 3 else c2

    atividades = [
        ("Roteirista", "trabalhando", "escrevendo bloco 3", "automacao-ia", c1, 0),
        ("Designer", "trabalhando", "gerando 3 thumbs", "juros-compostos", c2, 0),
        ("Montador", "trabalhando", "montando cenas Remotion", "oceano-profundo", c3, 0),
        ("Fiscal", "recente", "aprovou roteiro (8,8)", "modelos-recorrencia", c4, 3),
        ("Narrador", "trabalhando", "render GPU (240/900)", "juros-compostos", c2, 0),
        ("Pauteiro", "recente", "levantou 5 referências", "automacao-ia", c1, 5),
    ]
    for nome, est, acao, ass, can, ha in atividades:
        if nome in base["agentes"]:
            base["agentes"][nome]["estado"] = est
            base["agentes"][nome]["acao"] = acao
            base["agentes"][nome]["assunto"] = ass
            base["agentes"][nome]["canal"] = can
            base["agentes"][nome]["ha_min"] = ha
            base["agentes"][nome]["resumo"] = f"{acao} ({ass})"

    base["hash_estado"] = "demo-" + dt.datetime.now().strftime("%H%M%S")
    return base


if __name__ == "__main__":
    d = coletar(incluir_sistema_sync=True)
    ativos = {k: (v["estado"], v["acao"], v["ha_min"]) for k, v in d["agentes"].items() if v["estado"] != "livre"}
    print(
        json.dumps(
            {
                "gerado": d["gerado"],
                "gpu": d["gpu"],
                "videos": len(d["videos"]),
                "pendencias": len(d["pendencias"]),
                "fila": len(d["fila"]) if d["fila"] is not None else None,
                "entregas_recentes": len(d["entregas_recentes"]),
                "agentes_ativos_ou_recentes": ativos,
                "fora_esteira": d["fora_esteira"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
