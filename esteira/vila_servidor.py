"""Vila dos Canais AO VIVO: servidor local (127.0.0.1:8766 ou porta configurada).

Recursos:
- Proteção contra CSRF / DNS rebinding (validação de Host, Origin/Sec-Fetch-Site, Content-Type e X-Vila-Token)
- Autenticação obrigatória por token quando exposto na LAN (--rede / acesso_rede_local) ou com VILA_API_TOKEN
- SSE (/api/stream, até 16 conexões) + snapshot JSON (/api/estado) atualizados a cada 2 s
- Modo demonstração via --demo ou ?demo=1
- Streaming com HTTP Range (/api/midia/<token>) restrito à allowlist do vila_estado e MIME seguro
- Leitura segura de roteiro/ficha/boletins/log (/api/texto/<token>)
- Ações interativas (/api/aprovar, /api/ajuste, /api/recado, /api/novo-video, /api/retomar, /api/portoes)
"""
import hmac
import http.cookies
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import config_vila as cv
import vila_estado as ve
import vila_ordens as vo

UI_ARQ = AQUI / "vila_ui.html"
ESTEIRA_PY = AQUI / "esteira.py"
SPRITES_DIR = cv.SPRITES_DIR
ICONS_DIR = cv.ICONS_DIR
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
MAX_POST_BYTES = 32768
MAX_SSE_CONEXOES = 16
MODO_DEMO = False
MODO_REDE = False
EXIGIR_AUTH = False

_API_TOKEN = cv.TOKEN_ACESSO or secrets.token_urlsafe(24)
_TOKEN_GERADO_NA_SESSAO = not bool(cv.TOKEN_ACESSO)
_CSRF_TOKEN = secrets.token_urlsafe(24)
_SESS_SECRET = secrets.token_bytes(32)

_AUTH_LOCK = threading.Lock()
_AUTH_FALHAS = {}
_SSE_SEM = threading.BoundedSemaphore(MAX_SSE_CONEXOES)

_CACHE_LOCK = threading.Lock()
_CACHE_ESTADO = None
_CACHE_JSON = b"{}"
_CACHE_HASH = ""
_CACHE_SEQ = 0
_COND = threading.Condition(_CACHE_LOCK)

_CSP_UI = (
    "default-src 'self'; img-src 'self' data:; media-src 'self'; "
    "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)
_MIDIA_INLINE_MIME = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def configurar_modo(modo_rede: bool = False, modo_demo: bool = False, token_acesso: str | None = None):
    global MODO_REDE, MODO_DEMO, EXIGIR_AUTH, _API_TOKEN, _TOKEN_GERADO_NA_SESSAO
    MODO_REDE = bool(modo_rede)
    MODO_DEMO = bool(modo_demo)
    if token_acesso is not None and str(token_acesso).strip():
        _API_TOKEN = str(token_acesso).strip()
        _TOKEN_GERADO_NA_SESSAO = False
    EXIGIR_AUTH = bool(MODO_REDE or (token_acesso and str(token_acesso).strip()) or cv.TOKEN_ACESSO)


def _assinatura_sessao() -> str:
    return hmac.new(_SESS_SECRET, _API_TOKEN.encode("utf-8"), "sha256").hexdigest()


def _atualizar_cache(incluir_sys: bool = False):
    global _CACHE_ESTADO, _CACHE_JSON, _CACHE_HASH, _CACHE_SEQ
    est = ve.demo_estado() if MODO_DEMO else ve.coletar(incluir_sistema_sync=incluir_sys)
    raw = json.dumps(est, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with _CACHE_LOCK:
        mudou = (est["hash_estado"] != _CACHE_HASH) or (_CACHE_ESTADO is None)
        _CACHE_ESTADO = est
        _CACHE_JSON = raw
        _CACHE_HASH = est["hash_estado"]
        if mudou:
            _CACHE_SEQ += 1
            _COND.notify_all()
    return est


def _loop_coletor():
    ultimo_sys = 0.0
    while True:
        try:
            agora = time.time()
            incluir_sys = (agora - ultimo_sys) >= 8.0
            if incluir_sys:
                ultimo_sys = agora
            _atualizar_cache(incluir_sys=incluir_sys)
        except Exception:
            pass
        time.sleep(2.0)


def _obter_estado_cache():
    with _CACHE_LOCK:
        if _CACHE_ESTADO is not None:
            return _CACHE_ESTADO, _CACHE_JSON, _CACHE_HASH, _CACHE_SEQ
    _atualizar_cache(incluir_sys=True)
    with _CACHE_LOCK:
        return _CACHE_ESTADO, _CACHE_JSON, _CACHE_HASH, _CACHE_SEQ


def _validar_key_video(key: str) -> bool:
    try:
        k = cv.validar_identificador(key, max_len=120)
    except ValueError:
        return False
    p = (cv.VIDEOS_DIR / f"{k}.json").resolve()
    return p.is_relative_to(cv.VIDEOS_DIR.resolve()) and p.exists()


def _ler_video_estado(key: str) -> dict | None:
    if not _validar_key_video(key):
        return None
    try:
        return json.loads((cv.VIDEOS_DIR / f"{key}.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def _sanitizar_campo(txt, max_len: int = 800) -> str:
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(txt or ""))
    return re.sub(r"[\r\n]+", " ", s).strip()[:max_len]


def _validar_url_opcional(ref: str) -> bool:
    if not ref:
        return True
    if len(ref) > 500 or any(c in ref for c in ("\r", "\n", "\x00")):
        return False
    u = urllib.parse.urlparse(ref)
    return u.scheme in ("http", "https") and bool(u.netloc)


def _parse_host_porta(valor: str):
    txt = str(valor or "").strip().lower()
    if not txt or any(c.isspace() for c in txt) or "/" in txt or "@" in txt:
        return None, None
    if txt.startswith("["):
        m = re.fullmatch(r"\[([0-9a-f:]+)\](?::(\d{1,5}))?", txt)
        if not m:
            return None, None
        host, porta = m.group(1), m.group(2)
    else:
        if txt.count(":") > 1:
            return None, None
        if ":" in txt:
            host, porta = txt.rsplit(":", 1)
        else:
            host, porta = txt, None
    if porta is not None:
        if not porta.isdigit() or not (1 <= int(porta) <= 65535):
            return None, None
    return host, porta


def _host_eh_ip_privado(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return False


def _nome_ascii_anexo(nome: str) -> str:
    limpo = re.sub(r"[^A-Za-z0-9._-]", "_", str(nome or "arquivo"))
    return (limpo[:120] or "arquivo")


_ICONES_FIXOS = {
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/apple-touch-icon-precomposed.png": ("apple-touch-icon.png", "image/png"),
    "/apple-touch-icon-180x180.png": ("apple-touch-icon.png", "image/png"),
    "/apple-touch-icon-180x180-precomposed.png": ("apple-touch-icon.png", "image/png"),
    "/favicon.ico": ("favicon.ico", "image/x-icon"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/manifest.json": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
}
_ICONE_MIME = {
    "png": "image/png",
    "ico": "image/x-icon",
    "webmanifest": "application/manifest+json; charset=utf-8",
}


def _resolver_icone(rota: str):
    raiz = ICONS_DIR.resolve()
    if rota in _ICONES_FIXOS:
        arq, mime = _ICONES_FIXOS[rota]
        p = (raiz / arq).resolve()
        if not p.is_relative_to(raiz) or p.is_symlink():
            return None, None
        return p, mime
    if rota.startswith("/icons/"):
        nome = urllib.parse.unquote(rota[len("/icons/") :])
        m = re.fullmatch(r"[A-Za-z0-9_.-]+\.(png|ico|webmanifest)", nome)
        if not m or ".." in nome:
            return None, None
        p = (raiz / nome).resolve()
        if not p.is_relative_to(raiz) or p.is_symlink():
            return None, None
        return p, _ICONE_MIME[m.group(1)]
    return None, None


class VilaHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _cabecalhos_seguranca(self, extra_headers=None):
        h = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        }
        if extra_headers:
            h.update(extra_headers)
        return h

    def _enviar_bytes(self, dados: bytes, tipo: str, code: int = 200, extra_headers=None):
        headers = self._cabecalhos_seguranca(extra_headers)
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        if not any(k.lower() == "cache-control" for k in headers):
            self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(dados)))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(dados)

    def _enviar_json(self, obj: dict, code: int = 200, extra_headers=None):
        b = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._enviar_bytes(b, "application/json; charset=utf-8", code=code, extra_headers=extra_headers)

    def _host_valido(self) -> bool:
        raw = self.headers.get("Host", "")
        host, porta = _parse_host_porta(raw)
        if not host:
            return False
        if host in ("127.0.0.1", "localhost", "::1"):
            return True
        if re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+ts\.net", host):
            return True
        norm = f"{host}:{porta}" if porta else host
        if host in cv.HOSTS_PERMITIDOS or norm in cv.HOSTS_PERMITIDOS:
            return True
        if MODO_REDE and _host_eh_ip_privado(host):
            return True
        return False

    def _mesma_origem_url(self, url_str: str) -> bool:
        h_host, h_porta = _parse_host_porta(self.headers.get("Host", ""))
        if not h_host:
            return False
        try:
            u = urllib.parse.urlparse(url_str)
        except Exception:
            return False
        if u.scheme not in ("http", "https") or not u.hostname:
            return False
        u_host = u.hostname.lower().strip("[]")
        u_porta = str(u.port) if u.port else None
        if u_host != h_host:
            return False
        if u_porta and h_porta:
            return u_porta == h_porta
        if not u_porta and not h_porta:
            return True
        porta_padrao = "443" if u.scheme == "https" else "80"
        return (u_porta or porta_padrao) == (h_porta or porta_padrao)

    def _requisicao_mesma_origem(self, exigir_em_post: bool = True) -> bool:
        sfs = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if sfs:
            if exigir_em_post and sfs not in ("same-origin", "none"):
                return False
            if not exigir_em_post and sfs == "cross-site":
                return False
        origin = (self.headers.get("Origin") or "").strip()
        if origin:
            return self._mesma_origem_url(origin)
        referer = (self.headers.get("Referer") or "").strip()
        if referer and exigir_em_post:
            return self._mesma_origem_url(referer)
        return True

    def _sessao_cookie_valida(self) -> bool:
        raw = self.headers.get("Cookie", "")
        if not raw:
            return False
        try:
            c = http.cookies.SimpleCookie()
            c.load(raw)
        except Exception:
            return False
        m = c.get("vila_sess")
        if not m:
            return False
        return hmac.compare_digest(m.value, _assinatura_sessao())

    def _autorizado_leitura(self) -> bool:
        if not EXIGIR_AUTH:
            return True
        if self._sessao_cookie_valida():
            return True
        tok = (self.headers.get("X-Vila-Token") or "").strip()
        if not tok:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                tok = auth[7:].strip()
        return bool(tok and hmac.compare_digest(tok, _API_TOKEN))

    def _autorizado_post(self) -> tuple[bool, int, str]:
        tok = (self.headers.get("X-Vila-Token") or "").strip()
        if EXIGIR_AUTH:
            if tok and hmac.compare_digest(tok, _API_TOKEN):
                return True, 200, ""
            if not self._sessao_cookie_valida():
                return False, 401, "autenticação necessária"
            if tok and hmac.compare_digest(tok, _CSRF_TOKEN):
                return True, 200, ""
            return False, 403, "token CSRF ausente ou inválido"
        if tok and (hmac.compare_digest(tok, _CSRF_TOKEN) or hmac.compare_digest(tok, _API_TOKEN)):
            return True, 200, ""
        return False, 403, "token CSRF ausente ou inválido"

    def _auth_rate_limited(self, ip: str) -> bool:
        agora = time.time()
        with _AUTH_LOCK:
            hist = [t for t in _AUTH_FALHAS.get(ip, []) if agora - t < 60.0]
            _AUTH_FALHAS[ip] = hist
            return len(hist) >= 10

    def _registrar_falha_auth(self, ip: str):
        agora = time.time()
        with _AUTH_LOCK:
            hist = [t for t in _AUTH_FALHAS.get(ip, []) if agora - t < 60.0]
            hist.append(agora)
            _AUTH_FALHAS[ip] = hist

    def _limpar_falhas_auth(self, ip: str):
        with _AUTH_LOCK:
            _AUTH_FALHAS.pop(ip, None)

    def _ler_json_post(self):
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            return None, ("Content-Type deve ser application/json", 415)
        try:
            cl = int(self.headers.get("Content-Length", "0"))
        except Exception:
            return None, ("Content-Length inválido", 400)
        if cl <= 0 or cl > MAX_POST_BYTES:
            return None, ("corpo vazio ou maior que 32 KB", 400)
        raw = self.rfile.read(cl)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return None, ("JSON inválido", 400)
        if not isinstance(data, dict):
            return None, ("esperado objeto JSON", 400)
        return data, None

    def _servir_arquivo_range(self, path: Path, head_only: bool = False):
        sz = path.stat().st_size
        ext = path.suffix.lower()
        inline = ext in _MIDIA_INLINE_MIME
        mime = _MIDIA_INLINE_MIME.get(ext, "application/octet-stream")
        rng = self.headers.get("Range")
        start, end = 0, sz - 1
        code = 200
        headers = self._cabecalhos_seguranca({"Accept-Ranges": "bytes", "Cache-Control": "no-store"})
        if not inline:
            headers["Content-Disposition"] = f'attachment; filename="{_nome_ascii_anexo(path.name)}"'
            headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
        if rng and sz > 0:
            m = re.match(r"bytes=(\d*)-(\d*)", rng.strip())
            if m:
                s_str, e_str = m.groups()
                if s_str:
                    start = int(s_str)
                    end = int(e_str) if e_str else sz - 1
                elif e_str:
                    suf = int(e_str)
                    start = max(0, sz - suf)
                    end = sz - 1
                if start >= sz or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{sz}")
                    self.send_header("Content-Length", "0")
                    for k, v in self._cabecalhos_seguranca().items():
                        self.send_header(k, v)
                    self.end_headers()
                    return
                end = min(end, sz - 1)
                code = 206
                headers["Content-Range"] = f"bytes {start}-{end}/{sz}"
        comp = max(0, end - start + 1)
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(comp))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if head_only:
            return
        try:
            with path.open("rb") as f:
                f.seek(start)
                rest = comp
                while rest > 0:
                    chunk = f.read(min(65536, rest))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    rest -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _servir_sse(self):
        if not _SSE_SEM.acquire(blocking=False):
            return self._enviar_json({"ok": False, "erro": "limite de conexões ao vivo atingido"}, 429)
        try:
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            for k, v in self._cabecalhos_seguranca().items():
                self.send_header(k, v)
            self.end_headers()

            _, raw, _, seq = _obter_estado_cache()
            self.wfile.write(b"data: " + raw + b"\n\n")
            self.wfile.flush()
            ultimo_ping = time.time()

            while True:
                with _COND:
                    _COND.wait(timeout=10.0)
                    novo_seq = _CACHE_SEQ
                    nova_raw = _CACHE_JSON
                agora = time.time()
                try:
                    if novo_seq != seq:
                        seq = novo_seq
                        self.wfile.write(b"data: " + nova_raw + b"\n\n")
                        self.wfile.flush()
                        ultimo_ping = agora
                    elif agora - ultimo_ping >= 15.0:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        ultimo_ping = agora
                except (BrokenPipeError, ConnectionResetError, OSError):
                    break
        finally:
            _SSE_SEM.release()

    def do_HEAD(self):
        try:
            if not self._host_valido():
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            u = urllib.parse.urlparse(self.path)
            rota = u.path
            if rota.startswith("/api/midia/"):
                if not self._autorizado_leitura():
                    self.send_response(401)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                tok = rota[len("/api/midia/") :].strip("/")
                _obter_estado_cache()
                p = ve.resolver_midia(tok)
                if not p:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                return self._servir_arquivo_range(p, head_only=True)
            ico, mime = _resolver_icone(rota)
            if ico is not None or rota.startswith("/icons/"):
                if not ico or not ico.exists():
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Content-Length", str(ico.stat().st_size))
                for k, v in self._cabecalhos_seguranca().items():
                    self.send_header(k, v)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", "0")
            for k, v in self._cabecalhos_seguranca().items():
                self.send_header(k, v)
            self.end_headers()
        except Exception:
            pass

    def do_GET(self):
        try:
            if not self._host_valido():
                return self._enviar_json({"ok": False, "erro": "Host não autorizado"}, 403)
            u = urllib.parse.urlparse(self.path)
            rota = u.path
            qs = urllib.parse.parse_qs(u.query)

            if rota in ("/", "/index.html"):
                meta_auth = '<meta name="vila-auth-required" content="1">' if EXIGIR_AUTH else f'<meta name="vila-csrf" content="{_CSRF_TOKEN}">'
                html_txt = UI_ARQ.read_text(encoding="utf-8").replace("<!--VILA_META_AUTH-->", meta_auth, 1)
                return self._enviar_bytes(
                    html_txt.encode("utf-8"),
                    "text/html; charset=utf-8",
                    extra_headers={"Content-Security-Policy": _CSP_UI},
                )

            if rota.startswith("/api/") or rota == "/versao":
                if not self._requisicao_mesma_origem(exigir_em_post=False):
                    return self._enviar_json({"ok": False, "erro": "origem cruzada bloqueada"}, 403)
                if not self._autorizado_leitura():
                    return self._enviar_json({"ok": False, "erro": "autenticação necessária", "auth_required": True}, 401)

            if rota == "/api/estado":
                extra = {"X-Vila-CSRF": _CSRF_TOKEN} if (EXIGIR_AUTH and self._sessao_cookie_valida()) else None
                if "demo" in qs or MODO_DEMO:
                    b = json.dumps(ve.demo_estado(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    return self._enviar_bytes(b, "application/json; charset=utf-8", extra_headers=extra)
                _, raw, _, _ = _obter_estado_cache()
                return self._enviar_bytes(raw, "application/json; charset=utf-8", extra_headers=extra)

            if rota == "/api/stream":
                return self._servir_sse()

            if rota == "/versao":
                _, _, h, _ = _obter_estado_cache()
                return self._enviar_bytes(h.encode("utf-8"), "text/plain; charset=utf-8")

            if rota.startswith("/sprites/"):
                nome = urllib.parse.unquote(rota[len("/sprites/") :])
                if not re.fullmatch(r"[A-Za-z0-9_.-]+\.png", nome) or ".." in nome:
                    return self._enviar_json({"ok": False, "erro": "sprite inválido"}, 404)
                raiz_spr = SPRITES_DIR.resolve()
                p = (raiz_spr / nome).resolve()
                if not p.is_relative_to(raiz_spr) or p.is_symlink() or not p.exists():
                    return self._enviar_json({"ok": False, "erro": "sprite não encontrado"}, 404)
                return self._enviar_bytes(p.read_bytes(), "image/png", extra_headers={"Cache-Control": "public, max-age=3600"})

            if rota.startswith("/api/midia/"):
                tok = rota[len("/api/midia/") :].strip("/")
                _obter_estado_cache()
                p = ve.resolver_midia(tok)
                if not p:
                    return self._enviar_json({"ok": False, "erro": "mídia não autorizada"}, 404)
                return self._servir_arquivo_range(p)

            if rota.startswith("/api/texto/"):
                tok = rota[len("/api/texto/") :].strip("/")
                _obter_estado_cache()
                p = ve.resolver_midia(tok, modo="texto")
                if not p:
                    return self._enviar_json({"ok": False, "erro": "arquivo de texto não autorizado"}, 404)
                raw = p.read_bytes()[:250000]
                try:
                    txt = raw.decode("utf-8")
                except UnicodeDecodeError:
                    txt = raw.decode("latin-1", errors="replace")
                return self._enviar_json({"ok": True, "nome": p.name, "tamanho": p.stat().st_size, "texto": txt})

            ico, mime = _resolver_icone(rota)
            if ico is not None or rota.startswith("/icons/"):
                if not ico or not ico.exists():
                    return self._enviar_json({"ok": False, "erro": "ícone não encontrado"}, 404)
                return self._enviar_bytes(ico.read_bytes(), mime, extra_headers={"Cache-Control": "public, max-age=3600"})

            self.send_response(404)
            self.send_header("Content-Length", "0")
            for k, v in self._cabecalhos_seguranca().items():
                self.send_header(k, v)
            self.end_headers()
        except Exception:
            try:
                self._enviar_json({"ok": False, "erro": "erro interno do servidor"}, 500)
            except Exception:
                pass

    def do_POST(self):
        try:
            if not self._host_valido():
                return self._enviar_json({"ok": False, "erro": "Host não autorizado"}, 403)
            if not self._requisicao_mesma_origem(exigir_em_post=True):
                return self._enviar_json({"ok": False, "erro": "origem da requisição recusada"}, 403)

            u = urllib.parse.urlparse(self.path)
            rota = u.path

            data, err = self._ler_json_post()
            if err:
                msg, code = err
                return self._enviar_json({"ok": False, "erro": msg}, code)

            if rota == "/api/auth":
                ip = self.client_address[0] if self.client_address else "?"
                if self._auth_rate_limited(ip):
                    return self._enviar_json({"ok": False, "erro": "muitas tentativas; aguarde 1 minuto"}, 429)
                tok = str(data.get("token") or "").strip()
                if not tok or not hmac.compare_digest(tok, _API_TOKEN):
                    self._registrar_falha_auth(ip)
                    return self._enviar_json({"ok": False, "erro": "token de acesso inválido"}, 403)
                self._limpar_falhas_auth(ip)
                cookie = f"vila_sess={_assinatura_sessao()}; HttpOnly; SameSite=Strict; Path=/"
                if (self.headers.get("X-Forwarded-Proto") or "").strip().lower() == "https":
                    cookie += "; Secure"
                return self._enviar_json(
                    {"ok": True, "csrf": _CSRF_TOKEN},
                    extra_headers={"Set-Cookie": cookie},
                )

            ok_auth, code_auth, msg_auth = self._autorizado_post()
            if not ok_auth:
                return self._enviar_json({"ok": False, "erro": msg_auth, "auth_required": code_auth == 401}, code_auth)

            if rota == "/api/aprovar":
                key = str(data.get("key") or "").strip()
                etapa = str(data.get("etapa") or "").strip()
                est = _ler_video_estado(key)
                if not est:
                    return self._enviar_json({"ok": False, "erro": "vídeo inválido"}, 400)
                if etapa not in ("aprovacao_roteiro", "aprovacao_voz", "aprovacao_final", "pauta"):
                    return self._enviar_json({"ok": False, "erro": "etapa não aprovável por aqui"}, 400)
                st_et = (est.get("etapas") or {}).get(etapa, {}).get("status")
                if (etapa == "pauta" and st_et == "ok") or (etapa != "pauta" and st_et != "precisa_de_voce"):
                    return self._enviar_json({"ok": False, "erro": "etapa não está aguardando sua aprovação"}, 400)

                tit = str(data.get("titulo") or "").strip()
                th = str(data.get("thumb") or "").strip()
                obs = _sanitizar_campo(data.get("obs"), 800)
                if tit not in ("", "1", "2", "3") or th not in ("", "A", "B", "C"):
                    return self._enviar_json({"ok": False, "erro": "escolha de título ou thumb inválida"}, 400)

                partes = []
                if etapa == "aprovacao_final":
                    if tit:
                        partes.append(f"título {tit}")
                    if th:
                        partes.append(f"thumb {th}")
                if obs:
                    partes.append(f"obs: {obs}")
                detalhe = "aprovado pela Vila" + (" — " + ", ".join(partes) if partes else "")

                kw = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
                r = subprocess.run(
                    [sys.executable, "-I", "-X", "utf8", str(ESTEIRA_PY), "marcar", key, etapa, "ok", detalhe],
                    capture_output=True, text=True, timeout=30, encoding="utf-8", errors="ignore", env=os.environ.copy(), **kw
                )
                if r.returncode != 0 or "RESULTADO ok" not in (r.stdout or ""):
                    msg_err = (r.stdout or r.stderr or "falha no esteira.py").strip().splitlines()[-1]
                    return self._enviar_json({"ok": False, "erro": msg_err}, 400)

                texto_ordem = f"Criador aprovou {etapa} de {key}" + (f" ({', '.join(partes)})" if partes else "") + "."
                ordem = vo.adicionar_ordem("aprovacao", texto_ordem, agente="Diretor", key=key, etapa=etapa, ja_marcado=True)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "resultado_esteira": r.stdout.strip(), "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/ajuste":
                key = str(data.get("key") or "").strip()
                etapa = str(data.get("etapa") or "").strip()
                txt = _sanitizar_campo(data.get("texto"), 800)
                if not _validar_key_video(key) or not txt:
                    return self._enviar_json({"ok": False, "erro": "vídeo e descrição do ajuste são obrigatórios"}, 400)
                if etapa and etapa not in ve.ORDEM:
                    return self._enviar_json({"ok": False, "erro": "etapa inválida"}, 400)
                texto_ordem = f"Pedido de ajuste em {key} ({etapa or 'etapa atual'}): {txt}"
                ordem = vo.adicionar_ordem("ajuste", texto_ordem, agente="Diretor", key=key, etapa=etapa, ja_marcado=False)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/recado":
                txt = _sanitizar_campo(data.get("texto"), 800)
                agente = str(data.get("agente") or "").strip()
                key = str(data.get("key") or "").strip()
                if key and not _validar_key_video(key):
                    return self._enviar_json({"ok": False, "erro": "vídeo inválido"}, 400)
                if agente and agente not in ve.AGENTES_INFO:
                    return self._enviar_json({"ok": False, "erro": "agente inválido"}, 400)
                if not txt:
                    return self._enviar_json({"ok": False, "erro": "escreva um recado"}, 400)
                prefixo = f"Recado para {agente}" if agente else "Recado"
                if key:
                    prefixo += f" sobre {key}"
                texto_ordem = f"{prefixo}: {txt}"
                ordem = vo.adicionar_ordem("recado", texto_ordem, agente=agente or "Diretor", key=key)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/retomar":
                key = str(data.get("key") or "").strip()
                if not _validar_key_video(key):
                    return self._enviar_json({"ok": False, "erro": "vídeo inválido"}, 400)
                texto_ordem = f"Pedido para retomar o vídeo {key}: rode E checar {key} e faça o PROXIMO."
                ordem = vo.adicionar_ordem("retomar", texto_ordem, agente="Diretor", key=key)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/novo-video":
                canal = str(data.get("canal") or "").strip()
                formato = str(data.get("formato") or "longo").strip()
                tema = _sanitizar_campo(data.get("tema"), 240)
                ref = str(data.get("ref") or "").strip()
                if canal not in ve.CANAIS_DIRS:
                    return self._enviar_json({"ok": False, "erro": "canal inválido"}, 400)
                if formato not in ("longo", "short"):
                    return self._enviar_json({"ok": False, "erro": "formato inválido"}, 400)
                if not tema:
                    return self._enviar_json({"ok": False, "erro": "informe o tema do vídeo"}, 400)
                if not _validar_url_opcional(ref):
                    return self._enviar_json({"ok": False, "erro": "link de referência inválido (use http:// ou https://)"}, 400)
                texto_ordem = f"Novo vídeo na fila ({canal}, {formato}): {tema}" + (f" | Ref: {ref}" if ref else "")
                ordem = vo.adicionar_ordem("novo_video", texto_ordem, agente="Diretor", canal=canal)
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "ordem": ordem, "texto_copiar": texto_ordem})

            if rota == "/api/portoes":
                if not isinstance(data.get("aprovacao_roteiro"), bool) or not isinstance(data.get("aprovacao_voz"), bool):
                    return self._enviar_json({"ok": False, "erro": "valores booleanos obrigatórios"}, 400)
                novo = {
                    "aprovacao_roteiro": data["aprovacao_roteiro"],
                    "aprovacao_voz": data["aprovacao_voz"],
                    "_leia": "Portões humanos: quando true, roteiro e voz passam por aprovação manual. Ponha false quando quiser automatizar direto pelo Fiscal.",
                }
                vo._escrever_atomico(ve.PORTOES_ARQ, json.dumps(novo, ensure_ascii=False, indent=2) + "\n")
                _atualizar_cache(incluir_sys=False)
                return self._enviar_json({"ok": True, "portoes": {"aprovacao_roteiro": novo["aprovacao_roteiro"], "aprovacao_voz": novo["aprovacao_voz"]}})

            return self._enviar_json({"ok": False, "erro": "rota desconhecida"}, 404)
        except Exception:
            return self._enviar_json({"ok": False, "erro": "erro interno do servidor"}, 500)


def no_ar(porta: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=1):
            return True
    except OSError:
        return False


def ip_local() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "?"


if __name__ == "__main__":
    porta = int(sys.argv[sys.argv.index("--porta") + 1]) if "--porta" in sys.argv else cv.PORTA_PADRAO
    rede = "--rede" in sys.argv or cv.ACESSO_REDE_LOCAL
    demo = "--demo" in sys.argv
    configurar_modo(modo_rede=rede, modo_demo=demo)

    if "--garantir" in sys.argv:
        if not no_ar(porta):
            if os.name == "nt":
                flags_base = 0x00000008 | 0x00000200 | CREATE_NO_WINDOW
                for flags in (flags_base | 0x01000000, flags_base):
                    try:
                        subprocess.Popen(
                            [sys.executable, "-I", "-X", "utf8", os.path.abspath(__file__), "--porta", str(porta)],
                            creationflags=flags, close_fds=True, cwd=str(AQUI), env=os.environ.copy(),
                        )
                        break
                    except OSError:
                        continue
            else:
                subprocess.Popen(
                    [sys.executable, "-X", "utf8", os.path.abspath(__file__), "--porta", str(porta)],
                    start_new_session=True, close_fds=True, cwd=str(AQUI), env=os.environ.copy(),
                )
        sys.exit(0)

    _atualizar_cache(incluir_sys=True)
    t = threading.Thread(target=_loop_coletor, daemon=True)
    t.start()
    host = "0.0.0.0" if rede else "127.0.0.1"
    srv = VilaHTTPServer((host, porta), H)
    print(
        f"Vila ao vivo: http://127.0.0.1:{porta}"
        + ("  [DEMO]" if MODO_DEMO else "")
        + (f"  |  Wi-Fi: http://{ip_local()}:{porta}" if rede else ""),
        flush=True,
    )
    if EXIGIR_AUTH:
        print("[SEGURANÇA] Autenticação obrigatória ativa.", flush=True)
        if _TOKEN_GERADO_NA_SESSAO:
            print(f"[SEGURANÇA] Token temporário desta sessão (cole na tela de login da Vila): {_API_TOKEN}", flush=True)
        else:
            print("[SEGURANÇA] Usando token configurado em VILA_API_TOKEN / config.json.", flush=True)
        if rede:
            print("[AVISO] Servidor exposto na rede local (0.0.0.0). Use apenas em rede confiável ou Tailscale privado (nunca tailscale funnel).", flush=True)
    srv.serve_forever()
