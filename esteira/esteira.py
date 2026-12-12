"""ESTEIRA DA VILA: programa central para as etapas MECÂNICAS de um vídeo (voz, decupagem, render, som, prévias).
Ninguém interpreta nada aqui: o script roda, confere pelos números e grava o estado. A IA (roteiro, montagem,
imagens, Fiscal) fica fora daqui; o condutor do vídeo chama este script e lê o resultado.

Uso:  python <PASTA_DA_VILA>/esteira/esteira.py <comando> ...

  novo   <key> --canal <id_canal> --pasta NN-<tema-curto> [--roteiro <roteiro.md>] [--composicao Video01] [--formato longo|short]
                                        (NN- vira o próximo número do canal, ex.: 01-tokens-ia)
         [--origem <video_key do longo>]  Short do longo: pauta e thumb já saem ok, link e roteiro do longo no estado
  set    <key> campo=valor ...          (ex.: composicao=Video01)
  voz    <key> [--refazer]              voz OmniVoice + conferência Whisper large-v3 + regera ruins + decupagem (-16 LUFS, cues.json)
  render <key> [--refazer]              render Remotion + master (-14 a -13 LUFS, pico < -1) + folha + prévias + transcrição
  checar <key>                          o que existe, o que falta e o próximo passo
  marcar <key> <etapa> ok|rodando|falhou|precisa_de_voce "<detalhe>"   etapas feitas fora do script
  painel                                todos os vídeos: etapa, situação, parado há quanto e a AÇÃO do Vigia
  sync   [<key>]                        imprime o SYNC de todos (ou de um) para copiar na tabela videos_esteira
  vez    <recurso> <key> [--espera S]   pega trava cooperativa para recurso único (ex.: montador)
  libera <recurso> <key>                libera a trava cooperativa

FONTE ÚNICA DE VERDADE: do 'novo' em diante, o estado do vídeo é SÓ o <key>.json deste script.
A tabela videos_esteira é CÓPIA: todo comando que muda estado imprime, antes do RESULTADO, uma linha
  SYNC {"sql": ..., "params": [...]}
que quem rodou passa igual para openbot.execute_data (sql e params). O Vigia roda 'sync' a cada 15 min e
corrige qualquer cópia velha.

Cada comando é idempotente: rodar de novo continua de onde parou (pula o que já está pronto e conferido).
Saída final sempre numa linha:  RESULTADO ok|falhou|precisa_de_voce: <motivo>
Estado: esteira/videos/<key>.json · log: esteira/videos/<key>.log
"""
import argparse
import ctypes
import datetime as dt
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import config_vila as cv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = cv.ESTEIRA_DIR
VIDEOS = cv.VIDEOS_DIR
TRAVA = cv.TRAVA_ARQ
REMOTION_DIR = cv.REMOTION_DIR
FERRAMENTAS = cv.FERRAMENTAS_DIR
CANAIS = cv.CANAIS_DIRS
NOME_CANAL = cv.CANAIS_NOMES
SHORT_DO_LONGO = cv.SHORT_DO_LONGO
CANAIS_OMNIVOICE = cv.CANAIS_OMNIVOICE

VOICESTUDIO = [
    Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\VoiceStudio")),
    Path(os.path.expandvars(r"%ProgramFiles%\VoiceStudio")),
]
SR = 48000
VAO, VAO_BLOCO, PAUSA = 0.10, 0.45, 1.0
SIM_REGERAR, SIM_ACEITAR = 0.85, 0.70   # abaixo de 0,85 regera; depois de 2 voltas, abaixo de 0,70 é falha
LUFS_ALVO, LUFS_MIN, LUFS_MAX, PICO_MAX = -13.5, -14.0, -13.0, -1.0
IPHONE_MB, CELULAR_MB = 7.8, 28.0
VERSOES_MAX, VERSOES_DIAS = 2, 14


# ---------------------------------------------------------------- estado e log
def agora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def validar_key(key):
    try:
        return cv.validar_identificador(key, max_len=120)
    except ValueError as ex:
        fim("falhou", f"key inválida: {ex}")


def arq(key):
    k = validar_key(key)
    p = (VIDEOS / f"{k}.json").resolve()
    if not p.is_relative_to(VIDEOS.resolve()):
        fim("falhou", f"caminho fora da pasta de vídeos para {key}")
    return p


_ORIG = {}


def ler_estado(key):
    p = arq(key)
    if not p.exists():
        fim("falhou", f"vídeo {key} não registrado: rode 'novo' primeiro")
    est = json.loads(p.read_text(encoding="utf-8"))
    _ORIG[key] = json.loads(json.dumps(est))
    return est


class _Trava:
    """Trava de arquivo entre processos (voz/render longos + marcar ao mesmo tempo)."""

    def __init__(self, key):
        self.p = VIDEOS / f"{key}.lock"

    def __enter__(self):
        fimt = time.time() + 20
        while True:
            try:
                os.close(os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.p.stat().st_mtime > 60:
                        self.p.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.time() > fimt:
                    return self
                time.sleep(0.1)

    def __exit__(self, *a):
        try:
            self.p.unlink()
        except FileNotFoundError:
            pass


def _mesclar(disco, orig, est):
    """Mescla de 3 vias: preserva alterações feitas por outros processos enquanto este rodava."""
    out = json.loads(json.dumps(disco))
    for k in set(est) | set(orig):
        if k == "etapas":
            continue
        if k not in est:
            if k in orig:
                out.pop(k, None)
        elif est[k] != orig.get(k, object()):
            out[k] = est[k]
    eo, ee, ed = orig.get("etapas", {}), est.get("etapas", {}), out.setdefault("etapas", {})
    for n in set(ee) | set(eo):
        if n not in ee:
            ed.pop(n, None)
        elif ee[n] != eo.get(n):
            ed[n] = ee[n]
    return out


def gravar(est):
    VIDEOS.mkdir(parents=True, exist_ok=True)
    key, p = est["key"], arq(est["key"])
    with _Trava(key):
        orig = _ORIG.get(key)
        if orig is not None and p.exists():
            try:
                disco = json.loads(p.read_text(encoding="utf-8"))
                novo = _mesclar(disco, orig, est)
                est.clear()
                est.update(novo)
            except Exception:
                pass
        est["atualizado_em"] = agora()
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)
        _ORIG[key] = json.loads(json.dumps(est))


_KEY = None
_MUDA_ESTADO = False


def status_tabela(est):
    """Status da tabela videos_esteira derivado do JSON (a tabela nunca decide nada)."""
    et = est.get("etapas", {})
    st = lambda n: et.get(n, {}).get("status")
    if st("publicar") == "ok":
        return "publicado"
    if est.get("arquivado"):
        return "cancelado"
    if st("aprovacao_final") == "ok":
        return "pronto_para_postar"
    cur = est.get("etapa_atual", "")
    if st(cur) == "precisa_de_voce":
        return "aguardando_voce" if cur == "aprovacao_final" else "precisa_de_voce"
    return "em_producao"


def utc(local_txt):
    try:
        t = dt.datetime.strptime(local_txt, "%Y-%m-%d %H:%M:%S").astimezone(dt.timezone.utc)
        return t.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def linha_tabela(est):
    cur = est.get("etapa_atual", "novo")
    e = est.get("etapas", {}).get(cur, {})
    texto = f"{cur}: {e.get('status', '-')}"
    if e.get("detalhe"):
        texto += " — " + e["detalhe"][:160]
    return [
        est.get("video_key") or est["key"],
        NOME_CANAL.get(est["canal"], est["canal"]),
        est.get("formato", "longo"),
        texto,
        status_tabela(est),
        "condutor " + est["tarefa"] if est.get("tarefa") else "condutor",
        est.get("pasta_edicao") or None,
        est.get("final") or None,
        est.get("thumb") or None,
        utc(est.get("atualizado_em", "")),
    ]


def sync_sql(ests):
    cols = "video_key, canal, formato, etapa, status, responsavel, pasta, arquivo_final, thumb, atualizado_em"
    vals = ", ".join(["(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"] * len(ests))
    sql = (
        f"INSERT INTO videos_esteira ({cols}) VALUES {vals} ON CONFLICT(video_key) DO UPDATE SET "
        "etapa=excluded.etapa, status=excluded.status, responsavel=excluded.responsavel, "
        "pasta=COALESCE(excluded.pasta, videos_esteira.pasta), "
        "arquivo_final=COALESCE(excluded.arquivo_final, videos_esteira.arquivo_final), "
        "thumb=COALESCE(excluded.thumb, videos_esteira.thumb), atualizado_em=excluded.atualizado_em"
    )
    return {"sql": sql, "params": [v for est in ests for v in linha_tabela(est)]}


# ---------------------------------------------------------------- versões recusadas e correio
def _pasta_edicao_segura(est):
    canal = est.get("canal")
    raiz = CANAIS.get(canal)
    raw = est.get("pasta_edicao")
    if not raiz or not raw:
        return None, None
    try:
        ed = Path(raw).resolve()
    except (OSError, ValueError):
        return None, None
    if ed.is_symlink() or not cv.esta_dentro(ed, [raiz / "04-edicao"], estrito=True):
        return None, None
    return ed, raiz.resolve()


def guardar_versao(est, ed, nome):
    """Antes de refazer o render: guarda só a prévia de celular + folha + motivo do Fiscal (poucos MB)."""
    ed_seg, _ = _pasta_edicao_segura(est)
    if not ed_seg:
        return None
    prev, folha = ed_seg / f"{nome}-previa-celular.mp4", ed_seg / f"{nome}-folha-quadros.jpg"
    if not prev.exists():
        return None
    base = (ed_seg / "versao-anterior").resolve()
    if not cv.esta_dentro(base, [ed_seg], estrito=True):
        return None
    base.mkdir(exist_ok=True)
    n = 1 + max([int(m.group(1)) for d in base.iterdir() if (m := re.match(r"v(\d+)-", d.name))], default=0)
    dest = (base / f"v{n}-{dt.datetime.now():%Y%m%d-%H%M}").resolve()
    if not cv.esta_dentro(dest, [base], estrito=True):
        return None
    dest.mkdir()
    shutil.move(str(prev), dest / prev.name)
    if folha.exists():
        shutil.copy2(folha, dest / folha.name)
    et = est.get("etapas", {})
    motivo = "\n".join(
        f"{n_}: {et[n_].get('detalhe', '')}"
        for n_ in ("fiscal_final", "fiscal_clipes", "aprovacao_final")
        if n_ in et and et[n_].get("status") != "ok"
    ) or "(sem motivo gravado)"
    (dest / "motivo.txt").write_text(motivo + "\n", encoding="utf-8")
    for velho in sorted([d for d in base.iterdir() if d.is_dir()], key=lambda d: d.stat().st_mtime)[:-VERSOES_MAX]:
        if not velho.is_symlink() and cv.esta_dentro(velho, [base], estrito=True):
            shutil.rmtree(velho, ignore_errors=True)
    log(f"versão recusada guardada em {dest}")
    return dest


def limpar_versoes(ests):
    """Vigia (painel): apaga versões com mais de 14 dias e todas as de vídeo publicado ou cancelado."""
    apagadas = []
    limite = time.time() - VERSOES_DIAS * 86400
    for est in ests:
        ed_seg, _ = _pasta_edicao_segura(est)
        if not ed_seg:
            continue
        base = (ed_seg / "versao-anterior").resolve()
        if not base.exists() or base.is_symlink() or not cv.esta_dentro(base, [ed_seg], estrito=True):
            continue
        tudo = status_tabela(est) in ("publicado", "cancelado")
        for d in base.iterdir():
            if d.is_dir() and not d.is_symlink() and cv.esta_dentro(d, [base], estrito=True) and (tudo or d.stat().st_mtime < limite):
                shutil.rmtree(d, ignore_errors=True)
                apagadas.append(str(d))
        if base.exists() and not any(base.iterdir()):
            base.rmdir()
    return apagadas


def ligar(origem, destino):
    """Hard link (não ocupa espaço novo); se não der, copia."""
    if destino.exists():
        destino.unlink()
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def estado_correio(est):
    """Em que pé está o vídeo no correio: None = ainda não chegou."""
    et = est.get("etapas", {})
    st = lambda n: et.get(n, {}).get("status")
    if st("publicar") == "ok" or est.get("arquivado"):
        return "sair"
    if st("aprovacao_final") == "ok":
        return "APROVADO: pronto para postar (só com 'pode publicar')"
    if st("aprovacao_final") == "precisa_de_voce":
        return "ESPERANDO VOCÊ: assista à prévia e responda ao Diretor"
    return None


def correio(est):
    """Monta <canal>/07-correio/<pasta> com vídeo, prévia, thumbs (hard link), publicacao.md e STATUS.txt."""
    ed, raiz = _pasta_edicao_segura(est)
    if not ed or not raiz:
        return None
    try:
        pasta = cv.validar_pasta_simples(ed.name)
    except ValueError:
        return None
    correio_base = (raiz / "07-correio").resolve()
    dest = (correio_base / pasta).resolve()
    if not cv.esta_dentro(dest, [correio_base], estrito=True) or dest.is_symlink():
        return None
    situ = estado_correio(est)
    if situ == "sair":
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
            log(f"correio: {dest} saiu (publicado ou cancelado)")
        est.pop("correio", None)
        return None
    final = Path(est.get("final") or ed / f"{est['key']}-final.mp4")
    if not situ or not final.exists() or not cv.esta_dentro(final, [raiz]):
        return None
    status_txt = dest / "STATUS.txt"
    if (
        status_txt.exists()
        and status_txt.read_text(encoding="utf-8").splitlines()[:1] == [situ]
        and (dest / f"{pasta}.mp4").exists()
    ):
        est["correio"] = str(dest)
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    ligar(final, dest / f"{pasta}.mp4")
    prev = Path(est.get("previa_iphone") or ed / f"{est['key']}-previa-iphone.mp4")
    if prev.exists() and cv.esta_dentro(prev, [raiz]):
        ligar(prev, dest / f"{pasta}-previa-iphone.mp4")
    thumbs = (raiz / "05-thumbnails" / pasta).resolve()
    n = 0
    if thumbs.exists() and cv.esta_dentro(thumbs, [raiz / "05-thumbnails"], estrito=True):
        for t in sorted(thumbs.iterdir()):
            if t.is_file() and t.suffix.lower() in (".jpg", ".jpeg", ".png"):
                ligar(t, dest / t.name)
                n += 1
    ficha = ed / "ficha-de-publicacao.md"
    if ficha.exists() and cv.esta_dentro(ficha, [ed], estrito=True):
        shutil.copy2(ficha, dest / "publicacao.md")
    status_txt.write_text(f"{situ}\nvídeo: {est['key']}\natualizado: {agora()}\n", encoding="utf-8")
    est["correio"] = str(dest)
    log(f"correio: {dest} [{situ}] (vídeo, {n} thumb(s), {'publicacao.md' if ficha.exists() else 'SEM ficha'})")
    return dest


def carteiro(ests):
    """Vigia (painel): leva ao correio todo vídeo pronto que ainda não está lá e tira os publicados."""
    movidos = []
    for est in ests:
        antes = est.get("correio")
        try:
            d = correio(est)
        except Exception as ex:
            print(f"CORREIO falhou {est.get('key')}: {ex}")
            continue
        if est.get("correio") != antes:
            gravar(est)
            movidos.append(f"{est['key']} -> {d or 'saiu'}")
    return movidos


def link_publicado(est):
    m = re.search(r"https?://\S+", est.get("etapas", {}).get("publicar", {}).get("detalhe", ""))
    return m.group(0).rstrip(").,;") if m else ""


def short_pendente(est):
    """Longo publicado de canal com Short automático, cujo Short ainda não foi registrado no script."""
    vk = est.get("video_key") or est["key"]
    return (
        est.get("canal") in SHORT_DO_LONGO
        and est.get("formato") == "longo"
        and not est.get("sem_short")
        and est.get("etapas", {}).get("publicar", {}).get("status") == "ok"
        and not arq(vk + "-short").exists()
        and not arq(est["key"] + "-short").exists()
    )


def sync_short_sql(ests):
    """Coloca na fila (só na tabela, antes do 'novo') o Short de cada longo publicado. Nunca sobrescreve."""
    pend = [e for e in ests if short_pendente(e)]
    if not pend:
        return None
    vals, params = [], []
    for e in pend:
        vk = e.get("video_key") or e["key"]
        link = link_publicado(e)
        vals.append("(?, ?, 'short', ?, 'na_fila', 0, ?, 'pauta', ?, 'esteira (short do longo)', datetime('now'), datetime('now'))")
        params += [
            vk + "-short",
            NOME_CANAL.get(e["canal"], e["canal"]),
            f"Short do longo: {vk}",
            vk,
            f"Short que chama para o vídeo longo {link or vk}. Origem: {vk}. Siga a seção 'Short do longo' do PRODUCAO.md.",
        ]
    sql = (
        "INSERT INTO videos_esteira (video_key, canal, formato, tema, status, prioridade, depois_de, etapa, resumo, "
        "pedido_por, criado_em, atualizado_em) VALUES " + ", ".join(vals) + " ON CONFLICT(video_key) DO NOTHING"
    )
    return {"sql": sql, "params": params}


def imprimir_sync(ests):
    if ests:
        print("SYNC " + json.dumps(sync_sql(ests), ensure_ascii=False), flush=True)
        s = sync_short_sql(ests)
        if s:
            print("SYNC " + json.dumps(s, ensure_ascii=False), flush=True)


def log(msg):
    linha = f"[{agora()}] {msg}"
    print(linha, flush=True)
    if _KEY:
        VIDEOS.mkdir(parents=True, exist_ok=True)
        with open(VIDEOS / f"{_KEY}.log", "a", encoding="utf-8") as f:
            f.write(linha + "\n")


def etapa(est, nome, status, detalhe=""):
    est.setdefault("etapas", {})[nome] = {"status": status, "quando": agora(), "detalhe": detalhe}
    est["etapa_atual"] = nome
    gravar(est)


def fim(status, motivo, est=None, nome=None):
    if est is not None and nome:
        etapa(est, nome, status, motivo)
    if _KEY and arq(_KEY).exists() and _MUDA_ESTADO:
        imprimir_sync([json.loads(arq(_KEY).read_text(encoding="utf-8"))])
    log(f"RESULTADO {status}: {motivo}")
    soltar_trava()
    sys.exit(0 if status == "ok" else 2)


# ---------------------------------------------------------------- trava da placa
_TENHO_TRAVA = False


def pid_vivo(pid):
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


def pegar_trava(key, motivo, espera_max=3 * 3600):
    global _TENHO_TRAVA
    TRAVA.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    avisou = False
    while True:
        try:
            fd = os.open(TRAVA, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, json.dumps({"pid": os.getpid(), "key": key, "motivo": motivo, "desde": agora()}).encode())
            os.close(fd)
            _TENHO_TRAVA = True
            log(f"trava da placa: pega ({motivo})")
            return
        except FileExistsError:
            d = {}
            try:
                d = json.loads(TRAVA.read_text(encoding="utf-8"))
                velha = (dt.datetime.now() - dt.datetime.strptime(d["desde"], "%Y-%m-%d %H:%M:%S")).total_seconds() > 4 * 3600
                if not pid_vivo(d["pid"]) or velha:
                    log(f"trava esquecida de {d.get('key')} (pid {d.get('pid')}): liberando")
                    TRAVA.unlink(missing_ok=True)
                    continue
            except Exception:
                TRAVA.unlink(missing_ok=True)
                continue
            if not avisou:
                log(f"placa ocupada por {d.get('key')} ({d.get('motivo')}); esperando")
                avisou = True
            if time.time() - t0 > espera_max:
                fim("falhou", "placa de vídeo ocupada há mais de 3 h por outro trabalho")
            time.sleep(30)


def soltar_trava():
    global _TENHO_TRAVA
    if _TENHO_TRAVA:
        TRAVA.unlink(missing_ok=True)
        _TENHO_TRAVA = False


# ---------------------------------------------------------------- áudio e utilidades
def run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def tem_nvidia():
    if not shutil.which("nvidia-smi"):
        return False
    try:
        r = run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"])
        return r.returncode == 0 and bool((r.stdout or "").strip())
    except Exception:
        return False


def ler_audio(f, sr=SR):
    import numpy as np
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def medir(f):
    """(LUFS integrado, pico verdadeiro dBTP)"""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = r.stderr or ""
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)
    p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", txt)
    lufs = float(i[-1]) if i else None
    pico = float(p[-1]) if p and p[-1] != "-inf" else None
    return lufs, pico


def duracao(f):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]).stdout or 0)


def norm_txt(t):
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


# ---------------------------------------------------------------- comandos
def cmd_novo(a):
    validar_key(a.key)
    if a.canal not in CANAIS:
        fim("falhou", f"canal desconhecido {a.canal}; use {', '.join(CANAIS)}")
    raiz = CANAIS[a.canal].resolve()
    try:
        pasta_nome = cv.validar_pasta_simples(a.pasta)
    except ValueError as ex:
        fim("falhou", f"nome de pasta inválido: {ex}")
    if arq(a.key).exists() and pasta_nome.startswith("NN-"):
        ant = json.loads(arq(a.key).read_text(encoding="utf-8"))
        pasta_nome = Path(ant["pasta_edicao"]).name
    elif pasta_nome.startswith("NN-"):
        nums = [
            int(m.group(1))
            for sub in ("01-roteiros", "02-gravacoes-brutas", "04-edicao")
            if (raiz / sub).exists()
            for x in (raiz / sub).iterdir()
            if (m := re.match(r"(\d{2})-", x.name))
        ]
        pasta_nome = f"{max(nums, default=0) + 1:02d}-{pasta_nome[3:]}"
    try:
        pasta_nome = cv.validar_pasta_simples(pasta_nome)
    except ValueError as ex:
        fim("falhou", f"nome de pasta inválido: {ex}")

    comp = ""
    if a.composicao:
        try:
            comp = cv.validar_composicao(a.composicao)
        except ValueError as ex:
            fim("falhou", f"composição inválida: {ex}")

    roteiro = None
    if a.roteiro:
        try:
            roteiro = Path(a.roteiro).resolve()
        except (OSError, ValueError):
            fim("falhou", f"roteiro inválido: {a.roteiro}")
        if not roteiro.is_file() or not cv.esta_dentro(roteiro, [raiz, cv.ROOT]):
            fim("falhou", f"roteiro inexistente ou fora da pasta permitida: {a.roteiro}")

    pasta_bruta = (raiz / "02-gravacoes-brutas" / pasta_nome).resolve()
    pasta_edicao = (raiz / "04-edicao" / pasta_nome).resolve()
    if not cv.esta_dentro(pasta_bruta, [raiz / "02-gravacoes-brutas"], estrito=True) or not cv.esta_dentro(pasta_edicao, [raiz / "04-edicao"], estrito=True):
        fim("falhou", "pasta de saída fora da fronteira do canal")

    est = {
        "key": a.key,
        "canal": a.canal,
        "formato": a.formato,
        "roteiro": str(roteiro) if roteiro else "",
        "pasta_bruta": str(pasta_bruta),
        "pasta_edicao": str(pasta_edicao),
        "composicao": comp,
        "criado_em": agora(),
        "etapas": {},
        "etapa_atual": "novo",
        "portoes": True,
    }
    if arq(a.key).exists():
        velho = json.loads(arq(a.key).read_text(encoding="utf-8"))
        velho.update({k: v for k, v in est.items() if k not in ("etapas", "criado_em", "etapa_atual") and v})
        est = velho
    if a.origem:
        origem_key = validar_key(a.origem)
        org = next(
            (
                json.loads(p.read_text(encoding="utf-8"))
                for p in VIDEOS.glob("*.json")
                if json.loads(p.read_text(encoding="utf-8")).get("video_key") == origem_key or p.stem == origem_key
            ),
            None,
        )
        if not org:
            fim("falhou", f"longo de origem {origem_key} não está registrado no script")
        est["origem"] = origem_key
        est["link_longo"] = link_publicado(org)
        est["roteiro_longo"] = org.get("roteiro", "")
        est["pasta_longo"] = org.get("pasta_edicao", "")
        est.setdefault(
            "etapas",
            {},
        ).setdefault(
            "pauta",
            {"status": "ok", "quando": agora(), "detalhe": f"Short do longo {origem_key} ({est['link_longo']})"},
        )
    if est.get("formato") == "short":
        est.setdefault("etapas", {}).setdefault(
            "thumb",
            {"status": "ok", "quando": agora(), "detalhe": "Short: sem thumb separada (quadro escolhido no Studio)"},
        )
    Path(est["pasta_bruta"]).mkdir(parents=True, exist_ok=True)
    Path(est["pasta_edicao"]).mkdir(parents=True, exist_ok=True)
    gravar(est)
    fim("ok", f"registrado {a.key}: bruta={est['pasta_bruta']} edicao={est['pasta_edicao']}")


CAMPOS_SET_PERMITIDOS = {"composicao", "roteiro", "tarefa", "video_key", "sem_short", "arquivado", "thumb", "formato"}


def _parse_bool_campo(v: str):
    vl = v.strip().lower()
    if vl in ("1", "true", "sim"):
        return True
    if vl in ("0", "false", "nao", "não"):
        return False
    raise ValueError(f"esperado booleano (0/1/true/false), recebido {v!r}")


def cmd_set(a):
    est = ler_estado(a.key)
    raiz = CANAIS.get(est.get("canal"))
    raizes_canal = [raiz.resolve(), cv.ROOT] if raiz else [cv.ROOT]
    atualizados = []
    for par in a.pares:
        if "=" not in par:
            fim("falhou", f"par inválido (use campo=valor): {par}")
        k, _, v = par.partition("=")
        k = k.strip()
        v = v.strip()
        if k not in CAMPOS_SET_PERMITIDOS:
            fim("falhou", f"campo não permitido em 'set': {k}; permitidos: {', '.join(sorted(CAMPOS_SET_PERMITIDOS))}")
        try:
            if k == "composicao":
                est[k] = cv.validar_composicao(v)
            elif k == "roteiro":
                p = Path(v).resolve()
                if not p.is_file() or not cv.esta_dentro(p, raizes_canal):
                    raise ValueError(f"roteiro inexistente ou fora da fronteira: {v}")
                est[k] = str(p)
            elif k == "thumb":
                p = Path(v).resolve()
                if p.is_file() and cv.esta_dentro(p, raizes_canal):
                    est[k] = str(p)
                else:
                    est[k] = cv.validar_pasta_simples(v)
            elif k == "tarefa":
                if not re.fullmatch(r"[A-Za-z0-9._:-]{1,120}", v):
                    raise ValueError(f"tarefa inválida: {v!r}")
                est[k] = v
            elif k == "video_key":
                est[k] = cv.validar_identificador(v, max_len=120)
            elif k == "formato":
                if v not in ("longo", "short"):
                    raise ValueError("formato deve ser 'longo' ou 'short'")
                est[k] = v
            elif k == "sem_short":
                est[k] = 1 if _parse_bool_campo(v) else 0
            elif k == "arquivado":
                est[k] = _parse_bool_campo(v)
        except (ValueError, OSError) as ex:
            fim("falhou", f"valor inválido para {k}: {ex}")
        atualizados.append(f"{k}={est[k]}")
    gravar(est)
    fim("ok", "atualizado: " + ", ".join(atualizados))


def voicestudio_cli():
    for p in VOICESTUDIO:
        c = p / r"resources\cli\voicestudio.exe"
        if c.exists():
            return c, p
    return None, None


def garantir_voicestudio():
    cli, raiz = voicestudio_cli()
    if not cli:
        fim("precisa_de_voce", "VoiceStudio não está instalado neste PC (instale ou gere a narração manualmente e marque voz ok)")
    if "is running" in (run([str(cli), "status"]).stdout or ""):
        return cli
    exe = next((x for x in raiz.glob("*.exe") if "unins" not in x.name.lower()), None)
    if not exe:
        fim("precisa_de_voce", "não achei o executável do VoiceStudio para abrir")
    log(f"VoiceStudio fechado: abrindo {exe.name}")
    if os.name == "nt":
        subprocess.Popen(["explorer.exe", str(exe)])
    else:
        subprocess.Popen([str(exe)])
    for _ in range(36):
        time.sleep(5)
        if "is running" in (run([str(cli), "status"]).stdout or ""):
            log("VoiceStudio aberto")
            time.sleep(10)
            return cli
    fim("precisa_de_voce", "VoiceStudio não abriu sozinho em 3 min: abra o app e me mande 'segue'")


def gerar_trechos(est, pasta_tr):
    script = FERRAMENTAS / "narrar_omnivoice.py"
    p = subprocess.Popen(
        [sys.executable, "-I", "-X", "utf8", str(script), est["roteiro"], str(pasta_tr)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for linha in p.stdout:
        if linha.strip():
            log("  voz: " + linha.strip())
    return p.wait()


def conferir(trechos, pasta_tr, modelo):
    rel = []
    for i, tr in enumerate(trechos):
        f = pasta_tr / f"{i:03d}.wav"
        if not f.exists():
            rel.append({"i": i, "bloco": tr["bloco"], "sim": 0, "erro": "faltando", "texto": tr["texto"]})
            continue
        a16 = ler_audio(f, 16000)
        segs, _ = modelo.transcribe(a16, language="pt", beam_size=5)
        ouvido = " ".join(s.text.strip() for s in segs)
        sim = difflib.SequenceMatcher(None, norm_txt(tr["texto"]), norm_txt(ouvido)).ratio()
        d = len(a16) / 16000
        ppm = len(tr["texto"].split()) / max(d, 0.1) * 60
        alerta = []
        if sim < SIM_REGERAR:
            alerta.append(f"texto {sim:.0%}")
        if ppm < 110 or ppm > 260:
            alerta.append(f"ritmo {ppm:.0f} pal/min")
        rel.append(
            {
                "i": i,
                "bloco": tr["bloco"],
                "sim": round(sim, 2),
                "dur": round(d, 1),
                "ppm": round(ppm),
                "alerta": alerta,
                "texto": tr["texto"],
                "ouvido": ouvido,
            }
        )
        if i % 10 == 9:
            log(f"  conferidos {i + 1}/{len(trechos)}")
    return rel


def decupar(trechos, pasta_tr, saida_wav, cues_json):
    import numpy as np
    import soundfile as sf

    def apara(a, limiar=0.01):
        idx = np.where(np.abs(a) > limiar)[0]
        if len(idx) == 0:
            return a
        return a[max(0, idx[0] - int(0.02 * SR)) : min(len(a), idx[-1] + int(0.03 * SR))].copy()

    def rampa(a, n=int(0.01 * SR)):
        if len(a) > 2 * n:
            r = np.linspace(0, 1, n, dtype=np.float32)
            a[:n] *= r
            a[-n:] *= r[::-1]
        return a

    partes, cues, t, ant = [], [], 0.0, None
    for i, tr in enumerate(trechos):
        a = rampa(apara(ler_audio(pasta_tr / f"{i:03d}.wav")))
        if ant is not None:
            v = VAO_BLOCO if tr["bloco"] != ant else VAO
            partes.append(np.zeros(int(v * SR), dtype=np.float32))
            t += v
        ini = t
        partes.append(a)
        t += len(a) / SR
        cues.append({"i": i, "bloco": tr["bloco"], "inicio": round(ini, 3), "fim": round(t, 3), "texto": tr["texto"]})
        if tr["pausa"]:
            partes.append(np.zeros(int(PAUSA * SR), dtype=np.float32))
            t += PAUSA
        ant = tr["bloco"]
    full = np.concatenate(partes)
    tmp = str(saida_wav) + ".tmp.wav"
    sf.write(tmp, full, SR)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", tmp, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", str(saida_wav)],
        check=True,
    )
    os.remove(tmp)
    blocos = {}
    for c in cues:
        b = blocos.setdefault(c["bloco"], {"bloco": c["bloco"], "inicio": c["inicio"], "fim": c["fim"]})
        b["fim"] = c["fim"]
    with open(cues_json, "w", encoding="utf-8") as f:
        json.dump({"duracao": round(len(full) / SR, 3), "blocos": list(blocos.values()), "trechos": cues}, f, ensure_ascii=False, indent=1)
    return len(full) / SR


def cmd_voz(a):
    est = ler_estado(a.key)
    if est["canal"] not in CANAIS_OMNIVOICE:
        fim("falhou", "este canal não usa OmniVoice local no config.json; gere a voz externa e marque voz ok", est, "voz")
    if not est.get("roteiro") or not Path(est["roteiro"]).exists():
        fim("falhou", "falta o roteiro: rode 'set <key> roteiro=<caminho do .md>'", est, "voz")
    if aplicar_portoes(est):
        gravar(est)
    if portao_pendente(est, "voz"):
        fim("precisa_de_voce", "o roteiro ainda não foi aprovado (aprovacao_roteiro): aprove antes da voz")
    bruta = Path(est["pasta_bruta"])
    pasta_tr = bruta / "trechos"
    saida = bruta / "narracao-completa.wav"
    cues = bruta / "cues.json"
    e = est.get("etapas", {}).get("voz", {})
    if e.get("status") == "ok" and saida.exists() and not a.refazer:
        fim("ok", f"voz já pronta e conferida: {saida}")
    est["pid_script"] = os.getpid()
    etapa(est, "voz", "rodando", "gerando trechos")
    pegar_trava(a.key, "voz")
    garantir_voicestudio()
    pasta_tr.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(FERRAMENTAS))
    rel = []
    for volta in range(3):
        etapa(est, "voz", "rodando", f"gerando trechos (volta {volta + 1})")
        gerar_trechos(est, pasta_tr)
        with open(pasta_tr / "trechos.json", encoding="utf-8") as f:
            trechos = json.load(f)
        faltam = [i for i in range(len(trechos)) if not (pasta_tr / f"{i:03d}.wav").exists()]
        if faltam:
            log(f"faltam {len(faltam)} trechos depois da geração: {faltam[:10]}")
            if volta == 2:
                fim("falhou", f"VoiceStudio não gerou {len(faltam)} trechos: {faltam[:10]}", est, "voz")
            continue
        from whisper_melhor import carregar
        modelo, info = carregar()
        log(f"conferência: {info}")
        etapa(est, "voz", "rodando", f"conferindo {len(trechos)} trechos com {info}")
        rel = conferir(trechos, pasta_tr, modelo)
        del modelo
        ruins = [r for r in rel if r.get("sim", 0) < SIM_REGERAR or r.get("erro")]
        with open(pasta_tr / "conferencia.json", "w", encoding="utf-8") as f:
            json.dump(rel, f, ensure_ascii=False, indent=1)
        log(f"volta {volta + 1}: {len(ruins)} trechos abaixo de {SIM_REGERAR:.0%}: " + ", ".join(f"{r['i']:03d}({r.get('sim', 0):.0%})" for r in ruins))
        if not ruins or volta == 2:
            break
        for r in ruins:
            (pasta_tr / f"{r['i']:03d}.wav").unlink(missing_ok=True)
    graves = [r for r in rel if r.get("sim", 0) < SIM_ACEITAR or r.get("erro")]
    if graves:
        fim(
            "falhou",
            "trechos com texto errado depois de 3 tentativas: "
            + "; ".join(f"{r['i']:03d} {r.get('sim', 0):.0%} esperado='{r['texto'][:60]}' ouvido='{r.get('ouvido', '')[:60]}'" for r in graves[:6]),
            est,
            "voz",
        )
    soltar_trava()
    etapa(est, "voz", "rodando", "decupagem")
    dur = decupar(trechos, pasta_tr, saida, cues)
    lufs, pico = medir(saida)
    alertas = [f"{r['i']:03d} {r.get('sim', 0):.0%}" for r in rel if r.get("sim", 0) < SIM_REGERAR]
    if lufs is None or abs(lufs + 16) > 1.0:
        fim("falhou", f"narração saiu em {lufs} LUFS (alvo -16)", est, "voz")
    est["narracao"] = str(saida)
    est["cues"] = str(cues)
    est["duracao_narracao"] = round(dur, 2)
    fim(
        "ok",
        f"narração {dur / 60:.1f} min, {len(trechos)} trechos, {lufs:.1f} LUFS, pico {pico} dBFS; "
        f"arquivo {saida}; cues {cues}" + (f"; para ouvir (Whisper diferente, provável pronúncia): {', '.join(alertas)}" if alertas else ""),
        est,
        "voz",
    )


def master(entrada, saida):
    lufs, pico = medir(entrada)
    if lufs is None:
        return None, None, "sem áudio no render"
    ganho = LUFS_ALVO - lufs
    l2, p2 = lufs, pico
    for tentativa in range(3):
        af = f"volume={ganho:.2f}dB,alimiter=limit=0.79:level=disabled"
        r = run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(entrada),
                "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k",
                "-ar", "48000", "-movflags", "+faststart", str(saida),
            ]
        )
        if r.returncode:
            return None, None, (r.stderr or "")[-300:]
        l2, p2 = medir(saida)
        log(f"master tentativa {tentativa + 1}: ganho {ganho:+.2f} dB -> {l2} LUFS, pico {p2}")
        if l2 is not None and LUFS_MIN <= l2 <= LUFS_MAX and (p2 is None or p2 < PICO_MAX):
            return l2, p2, ""
        ganho += LUFS_ALVO - (l2 if l2 is not None else LUFS_ALVO)
    return l2, p2, "fora da faixa depois de 3 ajustes"


def previa(entrada, saida, alvo_mb, largura, altura, audio_kbps, canais):
    d = max(duracao(entrada), 1)
    total = int(alvo_mb * 8000 / d * 0.95)
    kbps = max(50, min(total - audio_kbps, 4000))
    filtro = (
        f"scale={largura}:{altura}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,"
        f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )
    candidatos = ([["-c:v", "h264_nvenc", "-preset", "p5"]] if tem_nvidia() else []) + [["-c:v", "libx264", "-preset", "fast"]]
    for vcodec_args in candidatos:
        r = run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(entrada), "-vf", filtro,
                *vcodec_args, "-pix_fmt", "yuv420p", "-b:v", f"{kbps}k",
                "-maxrate", f"{int(kbps * 1.2)}k", "-bufsize", f"{kbps * 2}k",
                "-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ac", str(canais),
                "-ar", "48000", "-movflags", "+faststart", str(saida),
            ]
        )
        if r.returncode == 0 and saida.exists():
            return True, saida.stat().st_size / 1e6
    return False, 0


def usar_nvidia():
    """Notebook híbrido Windows (opt-in): configura GPU dedicada para o headless do Remotion."""
    if os.name != "nt" or not cv.AJUSTAR_PREFERENCIA_GPU_WINDOWS or not REMOTION_DIR.exists():
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\DirectX\UserGpuPreferences") as k:
            for exe in Path(REMOTION_DIR).glob("node_modules/.remotion/chrome-headless-shell/**/chrome-headless-shell.exe"):
                winreg.SetValueEx(k, str(exe), 0, winreg.REG_SZ, "GpuPreference=2;")
    except Exception:
        pass


def escrever_transcricao(modelo, audio, destino):
    segs, _ = modelo.transcribe(audio, language="pt", beam_size=5, condition_on_previous_text=False)
    with open(destino, "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"[{int(s.start // 60):02d}:{s.start % 60:05.2f}] {s.text.strip()}\n")


def cmd_render(a):
    est = ler_estado(a.key)
    comp = str(est.get("composicao") or "").strip()
    if not comp:
        fim("falhou", "falta a composição do Remotion: rode 'set <key> composicao=VideoNN'", est, "render")
    try:
        comp = cv.validar_composicao(comp)
    except ValueError as ex:
        fim("falhou", f"composição inválida: {ex}", est, "render")
    ed, _ = _pasta_edicao_segura(est)
    if not ed:
        fim("falhou", "pasta de edição inválida ou fora da fronteira do canal", est, "render")
    if not REMOTION_DIR.exists():
        fim("falhou", f"pasta do projeto Remotion não encontrada em {REMOTION_DIR}; configure 'pasta_remotion' no config.json", est, "render")
    npx_cmd = shutil.which("npx.cmd" if os.name == "nt" else "npx")
    if not npx_cmd:
        fim("falhou", "Node.js / npx não encontrado no PATH", est, "render")
    usar_nvidia()

    ed.mkdir(parents=True, exist_ok=True)
    nome = est["key"]
    bruto, final = ed / f"{nome}-render.mp4", ed / f"{nome}-final.mp4"
    est["pid_script"] = os.getpid()
    etapa(est, "render", "rodando", "checagem de tipos")
    r = run([npx_cmd, "tsc", "--noEmit", "-p", "."], cwd=REMOTION_DIR)
    pasta_comp = comp.lower()
    erros_meus = [
        ln for ln in (r.stdout or "").splitlines()
        if "error" in ln and (f"src/{pasta_comp}/" in ln.replace("\\", "/").lower())
    ]
    if erros_meus:
        fim("falhou", "erros de tipo na composição: " + " | ".join(erros_meus[:3]), est, "render")

    if a.refazer or not bruto.exists() or bruto.stat().st_size < 1000:
        if a.refazer:
            guardar_versao(est, ed, nome)
        pegar_trava(a.key, "render")
        etapa(est, "render", "rodando", f"render {comp}")
        log(f"render {comp} -> {bruto}")
        cmd_rem = [npx_cmd, "remotion", "render", comp, str(bruto), "--gl=angle", "--concurrency=4", "--video-bitrate=12M"]
        if tem_nvidia():
            cmd_rem.append("--hardware-acceleration=required")
        with open(VIDEOS / f"{nome}.render.txt", "w", encoding="utf-8") as lf:
            p = subprocess.run(cmd_rem, cwd=REMOTION_DIR, stdout=lf, stderr=subprocess.STDOUT)
        soltar_trava()
        if p.returncode != 0 or not bruto.exists():
            cauda = (VIDEOS / f"{nome}.render.txt").read_text(encoding="utf-8", errors="replace")[-500:]
            fim("falhou", f"render falhou: {cauda}", est, "render")
    else:
        log(f"render já existe: {bruto} (use --refazer para refazer)")

    etapa(est, "render", "rodando", "master")
    lufs, pico, erro = master(bruto, final)
    if erro:
        fim("falhou", f"master: {erro} ({lufs} LUFS, pico {pico})", est, "render")
    etapa(est, "render", "rodando", "folha de quadros e prévias")
    d = duracao(final)
    folha = ed / f"{nome}-folha-quadros.jpg"
    passo = max(1, int(d / 40))
    run(["ffmpeg", "-y", "-v", "error", "-i", str(final), "-vf", f"fps=1/{passo},scale=320:-1,tile=8x5", "-frames:v", "1", str(folha)])
    vertical = est.get("formato") == "short"
    ok1, mb1 = previa(final, ed / f"{nome}-previa-iphone.mp4", IPHONE_MB, 540, 960, 66, 1)
    cel_largura, cel_altura = (720, 1280) if vertical else (1280, 720)
    ok2, mb2 = previa(final, ed / f"{nome}-previa-celular.mp4", CELULAR_MB, cel_largura, cel_altura, 128, 2)
    if not ok1 or mb1 > 9 or not ok2 or mb2 > 30:
        fim("falhou", f"prévias fora do tamanho: iPhone {mb1:.1f} MB, celular {mb2:.1f} MB", est, "render")

    etapa(est, "render", "rodando", "transcrição final")
    sys.path.insert(0, str(FERRAMENTAS))
    transcricao = ed / f"{nome}-transcricao-final.txt"
    try:
        pegar_trava(a.key, "transcrição final")
        from whisper_melhor import carregar, audio_array
        modelo, _ = carregar()
        escrever_transcricao(modelo, audio_array(str(final)), transcricao)
        soltar_trava()
    except Exception as ex:
        soltar_trava()
        log(f"transcrição final falhou: {ex}")
    est.update(
        {
            "final": str(final),
            "previa_iphone": str(ed / f"{nome}-previa-iphone.mp4"),
            "previa_celular": str(ed / f"{nome}-previa-celular.mp4"),
            "folha": str(folha),
            "transcricao_final": str(transcricao),
            "lufs": lufs,
            "pico": pico,
            "duracao_final": round(d, 1),
        }
    )
    fim(
        "ok",
        f"final {final} ({d / 60:.1f} min, {lufs} LUFS, pico {pico}); prévia iPhone {mb1:.1f} MB; "
        f"celular {mb2:.1f} MB; folha {folha}; transcrição {transcricao}",
        est,
        "render",
    )


ORDEM = [
    "pauta", "roteiro", "fiscal_roteiro", "aprovacao_roteiro", "ficha", "thumb",
    "voz", "aprovacao_voz", "clipes", "fiscal_clipes", "montagem", "render",
    "fiscal_final", "aprovacao_final", "publicar",
]

PORTOES_JSON = cv.PORTOES_ARQ
PORTOES = ("aprovacao_roteiro", "aprovacao_voz")


def portoes_ligados():
    try:
        d = json.loads(PORTOES_JSON.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    return {g: bool(d.get(g, True)) for g in PORTOES}


def portao_pendente(est, nome_etapa):
    """Portão ligado e ainda não aprovado antes desta etapa (rode aplicar_portoes antes)."""
    lig, et = portoes_ligados(), est.get("etapas", {})
    i = ORDEM.index(nome_etapa) if nome_etapa in ORDEM else -1
    for g in PORTOES:
        if lig[g] and ORDEM.index(g) < i and et.get(g, {}).get("status") != "ok":
            return g
    return None


def aplicar_portoes(est):
    """Desligado -> ok automático. Devolve True se mudou algo."""
    lig, et, mudou = portoes_ligados(), est.setdefault("etapas", {}), False
    for g in PORTOES:
        if et.get(g, {}).get("status") == "ok":
            continue
        depois = [n for n in ORDEM[ORDEM.index(g) + 1 :] if n in et]
        if not lig[g]:
            et[g] = {"status": "ok", "quando": agora(), "detalhe": "dispensado (portão desligado)"}
            mudou = True
        elif not est.get("portoes") and depois:
            et[g] = {"status": "ok", "quando": agora(), "detalhe": "dispensado (vídeo já tinha passado deste ponto)"}
            mudou = True
    return mudou


def previa_voz(est):
    """MP3 leve da narração para ouvir rápido no celular."""
    w = Path(est.get("narracao") or Path(est.get("pasta_bruta", "")) / "narracao-completa.wav")
    if not w.exists():
        return None
    mp3 = w.with_name("narracao-previa-iphone.mp3")
    if not mp3.exists() or mp3.stat().st_mtime < w.stat().st_mtime:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w), "-ac", "1", "-b:a", "96k", str(mp3)], check=False)
    return mp3 if mp3.exists() else None


def cmd_checar(a):
    est = ler_estado(a.key)
    if aplicar_portoes(est):
        gravar(est)
        imprimir_sync([est])
    print(json.dumps({k: v for k, v in est.items() if k != "etapas"}, ensure_ascii=False, indent=1))
    feitas = est.get("etapas", {})
    for n in ORDEM:
        e = feitas.get(n)
        print(f"  {n:17} {e['status'] if e else '-':15} {e['quando'] if e else '':19} {(e or {}).get('detalhe', '')[:110]}")
    prox = next((n for n in ORDEM if feitas.get(n, {}).get("status") != "ok"), "fim")
    print(f"PROXIMO {prox}")
    if prox == "aprovacao_roteiro":
        print(
            f"PORTAO roteiro: mande o roteiro {est.get('roteiro', '?')} (anexo) com a nota do Fiscal para aprovação; "
            f"marque aprovacao_roteiro precisa_de_voce e termine o turno. Ficha, thumb e voz só depois da aprovação."
        )
    if prox == "aprovacao_voz":
        mp3 = previa_voz(est)
        print(
            f"PORTAO voz: mande o áudio {mp3 or est.get('narracao', '?')} (anexo) para aprovação; "
            f"marque aprovacao_voz precisa_de_voce e termine o turno. Clipes e montagem esperam."
        )


def cmd_marcar(a):
    """O condutor marca etapas que não são deste script (roteiro, thumb, montagem, fiscal...)."""
    est = ler_estado(a.key)
    if a.etapa not in ORDEM:
        fim("falhou", f"etapa desconhecida {a.etapa}; use {', '.join(ORDEM)}")
    aplicar_portoes(est)
    g = portao_pendente(est, a.etapa)
    if g and a.status in ("ok", "rodando"):
        fim("falhou", f"{a.etapa} só depois da aprovação em {g}: envie para aprovação e marque {g} precisa_de_voce")
    est.pop("pid_script", None)
    etapa(est, a.etapa, a.status, a.detalhe or "")
    extra = ""
    if a.etapa in ("aprovacao_final", "publicar"):
        dest = correio(est)
        if dest:
            gravar(est)
            extra = f"; correio {dest}"
    imprimir_sync([est])
    print(f"RESULTADO ok: {a.etapa}={a.status}{extra}")


def todos_estados():
    VIDEOS.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(VIDEOS.glob("*.json")):
        est = json.loads(p.read_text(encoding="utf-8"))
        _ORIG[est.get("key", p.stem)] = json.loads(json.dumps(est))
        out.append(est)
    return out


PARADO_MIN = 45


def placa_de(key):
    """True se a trava da placa é deste vídeo e o processo dono ainda vive."""
    try:
        d = json.loads(TRAVA.read_text(encoding="utf-8"))
        return d.get("key") == key and pid_vivo(d["pid"])
    except Exception:
        return False


def acao_vigia(est, minutos):
    """O que o Vigia faz com o vídeo. Decidido aqui, não pela leitura do agente."""
    s = status_tabela(est)
    if s in ("publicado", "cancelado", "pronto_para_postar"):
        return "nada"
    if s in ("aguardando_voce", "precisa_de_voce"):
        return "avisar_criador"
    if placa_de(est["key"]):
        return "nada"
    n, pid = est.get("etapa_atual"), est.get("pid_script")
    morto = (
        n in ("voz", "render")
        and pid
        and est.get("etapas", {}).get(n, {}).get("status") == "rodando"
        and not pid_vivo(pid)
    )
    if morto and minutos >= 2:
        return "retomar" if est.get("tarefa") else "sem_condutor"
    if minutos < PARADO_MIN:
        return "nada"
    return "retomar" if est.get("tarefa") else "sem_condutor"


def cmd_painel(a):
    print(f"{'video':44} {'etapa':16} {'status':16} {'parado ha':>9}  {'ACAO':14} tarefa | detalhe")
    for est in todos_estados():
        if est.get("arquivado") or status_tabela(est) == "publicado":
            continue
        n = est.get("etapa_atual", "?")
        e = est.get("etapas", {}).get(n, {})
        arqs = (arq(est["key"]), VIDEOS / f"{est['key']}.log", VIDEOS / f"{est['key']}.render.txt")
        ult = max([os.path.getmtime(x) for x in arqs if x.exists()], default=time.time())
        minutos = int((time.time() - ult) / 60)
        print(
            f"{est['key']:44} {n:16} {e.get('status', '?'):16} {minutos:>6} min  {acao_vigia(est, minutos):14} "
            f"{est.get('tarefa', '-')} | {e.get('detalhe', '')[:90]}"
        )
    try:
        for m in carteiro(todos_estados()):
            print(f"CORREIO {m}")
        for d in limpar_versoes(todos_estados()):
            print(f"LIMPEZA versão recusada apagada: {d}")
    except Exception as ex:
        print(f"LIMPEZA falhou: {ex}")
    if TRAVA.exists():
        print("PLACA ocupada: " + TRAVA.read_text(encoding="utf-8"))
    else:
        print("PLACA livre")


def cmd_sync(a):
    ests = [ler_estado(a.key)] if a.key else todos_estados()
    imprimir_sync(ests)
    print(f"RESULTADO ok: {len(ests)} vídeo(s) no SYNC; passe sql e params iguais para openbot.execute_data")


# ---------------------------------------------------------------- vez (recurso cooperativo único)
VEZ = cv.VEZ_DIR


def _arquivo_vez(recurso: str, key: str):
    try:
        rec = cv.validar_recurso(recurso)
    except ValueError as ex:
        fim("falhou", f"recurso inválido: {ex}")
    k = validar_key(key)
    f = (VEZ / f"{rec}.json").resolve()
    if not f.is_relative_to(VEZ.resolve()):
        fim("falhou", f"recurso fora da pasta permitida: {recurso}")
    return rec, k, f


def cmd_vez(a):
    """Espera o recurso ficar livre e pega a vez para este vídeo. Vale até `libera` ou 3 h."""
    VEZ.mkdir(parents=True, exist_ok=True)
    rec, key, f = _arquivo_vez(a.recurso, a.key)
    t0 = time.time()
    while True:
        try:
            fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, json.dumps({"key": key, "desde": agora()}).encode())
            os.close(fd)
            print(f"RESULTADO ok vez de {rec} é sua ({key}). No fim rode: libera {rec} {key}")
            return
        except FileExistsError:
            d = {}
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                if d.get("key") == key:
                    print(f"RESULTADO ok vez de {rec} já era sua ({key})")
                    return
                velha = (dt.datetime.now() - dt.datetime.strptime(d["desde"], "%Y-%m-%d %H:%M:%S")).total_seconds() > 3 * 3600
                if velha:
                    f.unlink(missing_ok=True)
                    continue
            except Exception:
                f.unlink(missing_ok=True)
                continue
            if time.time() - t0 > a.espera:
                print(f"RESULTADO ocupado {rec} está com {d.get('key')} desde {d.get('desde')}. Rode o mesmo comando de novo.")
                return
            time.sleep(15)


def cmd_libera(a):
    rec, key, f = _arquivo_vez(a.recurso, a.key)
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        print(f"RESULTADO ok {rec} já estava livre")
        return
    if d.get("key") != key:
        print(f"RESULTADO falhou a vez de {rec} é de {d.get('key')}, não de {key}: não mexi")
        return
    f.unlink(missing_ok=True)
    print(f"RESULTADO ok {rec} livre")


def main():
    global _KEY, _MUDA_ESTADO
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("novo")
    p.add_argument("key")
    p.add_argument("--canal", required=True)
    p.add_argument("--pasta", required=True)
    p.add_argument("--roteiro")
    p.add_argument("--composicao")
    p.add_argument("--formato", default="longo", choices=["longo", "short"])
    p.add_argument("--origem", help="video_key do longo publicado (Short do longo)")

    p = sub.add_parser("set")
    p.add_argument("key")
    p.add_argument("pares", nargs="+")

    p = sub.add_parser("voz")
    p.add_argument("key")
    p.add_argument("--refazer", action="store_true")

    p = sub.add_parser("render")
    p.add_argument("key")
    p.add_argument("--refazer", action="store_true")

    p = sub.add_parser("checar")
    p.add_argument("key")

    p = sub.add_parser("marcar")
    p.add_argument("key")
    p.add_argument("etapa")
    p.add_argument("status", choices=["ok", "rodando", "falhou", "precisa_de_voce"])
    p.add_argument("detalhe", nargs="?")

    sub.add_parser("painel")

    p = sub.add_parser("sync")
    p.add_argument("key", nargs="?")

    p = sub.add_parser("vez")
    p.add_argument("recurso")
    p.add_argument("key")
    p.add_argument("--espera", type=int, default=540)

    p = sub.add_parser("libera")
    p.add_argument("recurso")
    p.add_argument("key")

    a = ap.parse_args()
    raw_key = getattr(a, "key", None)
    if raw_key is not None:
        validar_key(raw_key)
    _KEY = raw_key
    _MUDA_ESTADO = a.cmd in ("novo", "set", "voz", "render")
    try:
        {
            "novo": cmd_novo,
            "set": cmd_set,
            "voz": cmd_voz,
            "render": cmd_render,
            "checar": cmd_checar,
            "marcar": cmd_marcar,
            "painel": cmd_painel,
            "sync": cmd_sync,
            "vez": cmd_vez,
            "libera": cmd_libera,
        }[a.cmd](a)
    except SystemExit:
        raise
    except Exception as ex:
        import traceback
        log(traceback.format_exc()[-1500:])
        if _KEY and arq(_KEY).exists() and a.cmd in ("voz", "render"):
            fim("falhou", f"erro inesperado: {ex}", ler_estado(_KEY), a.cmd)
        fim("falhou", f"erro inesperado: {ex}")
    finally:
        soltar_trava()


if __name__ == "__main__":
    main()
