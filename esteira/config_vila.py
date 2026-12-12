"""Configuração portável da Vila dos Canais.

Lê config.json na raiz do kit (com fallback para config.exemplo.json) e expõe
todos os caminhos, canais, preferências de voz e IDs de agentes sem depender de
caminhos fixos de usuário.
"""
import json
import os
import re
import unicodedata
from pathlib import Path

_ENV_HOME = os.environ.get("VILA_HOME", "").strip()
ROOT = Path(_ENV_HOME).expanduser().resolve() if _ENV_HOME else Path(__file__).resolve().parent.parent

CONFIG_PATH = ROOT / "config.json"
CONFIG_EXEMPLO_PATH = ROOT / "config.exemplo.json"

_CANAIS_PADRAO = [
    {
        "id": "canal_tech",
        "nome": "Canal Tech",
        "casa": "Casa 1 · Tech",
        "cor": "#2563eb",
        "pasta": "canal-01-tech",
        "short_do_longo": True,
        "usar_omnivoice": True,
    },
    {
        "id": "canal_financas",
        "nome": "Canal Finanças",
        "casa": "Casa 2 · Finanças",
        "cor": "#16a34a",
        "pasta": "canal-02-financas",
        "short_do_longo": False,
        "usar_omnivoice": True,
    },
    {
        "id": "canal_curiosidades",
        "nome": "Canal Curiosidades",
        "casa": "Casa 3 · Curiosidades",
        "cor": "#d97706",
        "pasta": "canal-03-curiosidades",
        "short_do_longo": False,
        "usar_omnivoice": True,
    },
    {
        "id": "canal_negocios",
        "nome": "Canal Negócios",
        "casa": "Casa 4 · Negócios",
        "cor": "#9333ea",
        "pasta": "canal-04-negocios",
        "short_do_longo": False,
        "usar_omnivoice": True,
    },
]

_AGENTES_PADRAO = [
    "Diretor", "Vigia", "Pauteiro", "Roteirista", "Fiscal", "Designer",
    "Montador", "Carregador", "Narrador", "Shorteiro", "Analista",
    "Estrategista", "Construtor",
]


def carregar_config() -> dict:
    for p in (CONFIG_PATH, CONFIG_EXEMPLO_PATH):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {}


def resolver_caminho(valor, padrao: str | Path, base: Path = ROOT) -> Path:
    txt = str(valor or "").strip() or str(padrao)
    txt = os.path.expanduser(os.path.expandvars(txt))
    p = Path(txt)
    return p if p.is_absolute() else (base / p).resolve()


def _resolver_pasta_canal(valor, canal_id: str, base_canais: Path) -> Path:
    txt = str(valor or "").strip() or canal_id
    txt_exp = os.path.expanduser(os.path.expandvars(txt))
    p = Path(txt_exp)
    if p.is_absolute():
        return p
    if txt.startswith("./") or txt.startswith(".\\") or txt.startswith(".."):
        return (ROOT / p).resolve()
    return (base_canais / p).resolve()


CFG = carregar_config()

ESTEIRA_DIR = ROOT / "esteira"
VIDEOS_DIR = ESTEIRA_DIR / "videos"
VEZ_DIR = ESTEIRA_DIR / "vez"
FERRAMENTAS_DIR = ESTEIRA_DIR / "ferramentas"
SPRITES_DIR = ROOT / "pixel" / "sprites"
ICONS_DIR = ROOT / "pixel" / "icons"

TRAVA_DIR = resolver_caminho(CFG.get("pasta_trava_gpu"), "./trava-placa-de-video")
TRAVA_ARQ = TRAVA_DIR / "ocupada.json"
PORTOES_ARQ = ESTEIRA_DIR / "portoes.json"
FILA_ARQ = ESTEIRA_DIR / "fila.json"
NOTAS_ARQ = ESTEIRA_DIR / "notas.json"
ORDENS_ARQ = ESTEIRA_DIR / "ordens_vila.jsonl"

REMOTION_DIR = resolver_caminho(CFG.get("pasta_remotion"), "./remotion")
CANAIS_BASE_DIR = resolver_caminho(CFG.get("pasta_canais"), "./canais")

_cfg_agents = str(CFG.get("pasta_openbot_agents") or "").strip()
AGENTS_DIR = resolver_caminho(_cfg_agents, Path.home() / "OpenBot" / "Agents") if _cfg_agents else (Path.home() / "OpenBot" / "Agents")

_cfg_transfers = str(CFG.get("pasta_openbot_transfers") or "").strip()
TRANSFERS_DIR = resolver_caminho(_cfg_transfers, Path.home() / "OpenBot" / "Shared" / "Transfers") if _cfg_transfers else (Path.home() / "OpenBot" / "Shared" / "Transfers")

CANAIS_LISTA = CFG.get("canais") or _CANAIS_PADRAO
CANAIS_DIRS = {c["id"]: _resolver_pasta_canal(c.get("pasta"), c["id"], CANAIS_BASE_DIR) for c in CANAIS_LISTA if c.get("id")}
CANAIS_NOMES = {c["id"]: c.get("nome") or c["id"] for c in CANAIS_LISTA if c.get("id")}
CANAIS_TUPLAS = [(c["id"], c.get("casa") or f"Casa {c.get('nome') or c['id']}", c.get("cor") or "#2563eb") for c in CANAIS_LISTA if c.get("id")]
SHORT_DO_LONGO = {c["id"] for c in CANAIS_LISTA if c.get("id") and c.get("short_do_longo")}
CANAIS_OMNIVOICE = {c["id"] for c in CANAIS_LISTA if c.get("id") and c.get("usar_omnivoice", True)}

VOZ_CONF = CFG.get("voz") or {
    "engine": "omnivoice",
    "voice_id": "SEU_ID_DE_VOZ_NO_VOICESTUDIO",
    "idioma": "pt",
}

LIMITE_PARALELO = max(1, int(CFG.get("limite_paralelo", 2)))
PORTA_PADRAO = int(CFG.get("porta_servidor", 8766))
ACESSO_REDE_LOCAL = bool(CFG.get("acesso_rede_local", False))
TOKEN_ACESSO = os.environ.get("VILA_API_TOKEN", "").strip() or str(CFG.get("token_acesso") or "").strip()
HOSTS_PERMITIDOS = [str(h).strip().lower() for h in (CFG.get("hosts_permitidos") or []) if str(h).strip()]
AJUSTAR_PREFERENCIA_GPU_WINDOWS = bool(CFG.get("ajustar_preferencia_gpu_windows", False))
NOME_CRIADOR = str(CFG.get("nome_criador") or "Criador")

_TELEMETRIA_PADRAO = {
    "descobrir_agentes_openbot": False,
    "ler_logs_provedores_locais": False,
    "ler_transfers_openbot": False,
    "ler_screenshots_navegador": False,
    "inspecionar_processos_windows": False,
    "consultar_gpu_nvidia": True,
}
_tel_cfg = CFG.get("telemetria_externa")
if not isinstance(_tel_cfg, dict):
    _tel_cfg = {}
TELEMETRIA_EXTERNA = {k: bool(_tel_cfg.get(k, padrao)) for k, padrao in _TELEMETRIA_PADRAO.items()}


def telemetria_ativa(chave: str) -> bool:
    if chave == "consultar_gpu_nvidia":
        return bool(TELEMETRIA_EXTERNA.get(chave, True))
    if os.environ.get("VILA_SEM_SCAN_HOME") == "1":
        return False
    return bool(TELEMETRIA_EXTERNA.get(chave, False))


NOMES_RESERVADOS_WIN = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def validar_identificador(valor: str, max_len: int = 120) -> str:
    txt = str(valor or "").strip()
    if (
        not txt
        or len(txt) > max_len
        or ".." in txt
        or "/" in txt
        or "\\" in txt
        or "\x00" in txt
        or not re.fullmatch(rf"[A-Za-z0-9][A-Za-z0-9._-]{{0,{max_len - 1}}}", txt)
    ):
        raise ValueError(f"identificador inválido: {valor!r}")
    base = txt.split(".", 1)[0].lower()
    if base in NOMES_RESERVADOS_WIN:
        raise ValueError(f"nome reservado do sistema: {valor!r}")
    return txt


def validar_pasta_simples(valor: str) -> str:
    return validar_identificador(valor, max_len=100)


def validar_composicao(valor: str) -> str:
    txt = str(valor or "").strip()
    if not txt or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", txt):
        raise ValueError(f"composição inválida: {valor!r}")
    base = txt.split(".", 1)[0].lower()
    if base in NOMES_RESERVADOS_WIN:
        raise ValueError(f"nome reservado do sistema: {valor!r}")
    return txt


def validar_recurso(valor: str) -> str:
    txt = str(valor or "").strip()
    if not txt or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", txt):
        raise ValueError(f"recurso inválido: {valor!r}")
    if txt.lower() in NOMES_RESERVADOS_WIN:
        raise ValueError(f"nome reservado do sistema: {valor!r}")
    return txt


def esta_dentro(caminho: Path, raizes: list[Path], estrito: bool = False) -> bool:
    if not raizes:
        return False
    try:
        alvo = Path(caminho).resolve()
    except (OSError, ValueError):
        return False
    for raiz in raizes:
        if not raiz:
            continue
        try:
            r = Path(raiz).resolve()
            if estrito and alvo == r:
                continue
            if alvo.is_relative_to(r):
                return True
        except (OSError, ValueError):
            continue
    return False


def _norm_simples(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def descobrir_agentes_ids(cfg: dict = CFG, agents_dir: Path = AGENTS_DIR) -> dict:
    """Retorna {nome_agente: agent_id} combinando config.json e detecção opt-in na pasta do OpenBot."""
    mapa = {k: str(v).strip() for k, v in (cfg.get("agentes_ids") or {}).items() if str(v).strip()}
    if not telemetria_ativa("descobrir_agentes_openbot") or not agents_dir.exists():
        return mapa

    aliases = {_norm_simples(n): n for n in _AGENTES_PADRAO}
    aliases["montadora"] = "Montador"
    faltam = {n for n in _AGENTES_PADRAO if not mapa.get(n)}
    if not faltam:
        return mapa

    for pdir in agents_dir.glob("agent-*"):
        if not pdir.is_dir():
            continue
        aid = pdir.name
        achou = ""
        for fname in ("AGENTS.md", "CLAUDE.md"):
            fp = pdir / fname
            if not fp.exists():
                continue
            try:
                primeira = fp.read_text(encoding="utf-8", errors="ignore").splitlines()[:4]
            except Exception:
                continue
            for ln in primeira:
                m = re.match(r"^#+\s*([A-Za-zÀ-ÿ0-9_-]+)", ln.strip())
                if m:
                    chave = _norm_simples(m.group(1))
                    if chave in aliases:
                        achou = aliases[chave]
                        break
            if achou:
                break
        if achou and achou in faltam:
            mapa[achou] = aid
            faltam.discard(achou)
            if not faltam:
                break
    return mapa
