"""Gera e remove dados fictícios de demonstração da Vila dos Canais.

Todo vídeo criado aqui leva `"exemplo": true` e a lista `arquivos_exemplo` para que
`python instalar.py --limpar-exemplos` remova apenas os dados de teste sem tocar
em nenhum vídeo real criado por você.
"""
import datetime as dt
import json
import shutil
import struct
import zlib
from pathlib import Path


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)


def _gerar_png_gradiente(destino: Path, cor1: tuple, cor2: tuple, largura: int = 320, altura: int = 180):
    """Cria uma imagem PNG válida (16:9) em Python puro, sem dependências externas."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    linhas = []
    for y in range(altura):
        t = y / max(1, altura - 1)
        r = int(cor1[0] * (1 - t) + cor2[0] * t)
        g = int(cor1[1] * (1 - t) + cor2[1] * t)
        b = int(cor1[2] * (1 - t) + cor2[2] * t)
        # Faixa de destaque no centro para simular barra de título em miniatura
        if 64 <= y <= 116:
            r = min(255, r + 42)
            g = min(255, g + 42)
            b = min(255, b + 42)
        row = b"\x00" + bytes([r, g, b]) * largura
        linhas.append(row)
    raw = b"".join(linhas)
    ihdr = struct.pack("!IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw, level=6))
        + _png_chunk(b"IEND", b"")
    )
    destino.write_bytes(png)


def _ler_cfg_e_canais(root: Path):
    import sys
    est_dir = root / "esteira"
    if str(est_dir) not in sys.path:
        sys.path.insert(0, str(est_dir))
    import config_vila as cv
    return cv


def criar_exemplos(root: Path) -> list:
    cv = _ler_cfg_e_canais(root)
    canais = cv.CANAIS_LISTA
    if not canais:
        return []

    subpastas = (
        "01-roteiros", "02-gravacoes-brutas", "03-referencias",
        "04-edicao", "05-thumbnails", "06-publicados", "07-correio",
    )
    for c in canais:
        cdir = cv.CANAIS_DIRS[c["id"]]
        for sub in subpastas:
            (cdir / sub).mkdir(parents=True, exist_ok=True)

    agora_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    videos_dir = cv.VIDEOS_DIR
    videos_dir.mkdir(parents=True, exist_ok=True)

    c0 = canais[0]
    c1 = canais[1] if len(canais) > 1 else c0
    c2 = canais[2] if len(canais) > 2 else c0
    c3 = canais[3] if len(canais) > 3 else c1

    criados = []

    # 1) Vídeo aguardando aprovação de roteiro (para testar leitura de roteiro, boletim e botão Aprovar na Vila)
    d0 = cv.CANAIS_DIRS[c0["id"]]
    pasta0 = "01-automacao-ia"
    rot0 = d0 / "01-roteiros" / f"{pasta0}.md"
    rot0.parent.mkdir(parents=True, exist_ok=True)
    rot0.write_text(
        "# Exemplo · Como automatizar vídeos sem perder qualidade\n\n"
        "## Bloco 1 — Abertura\n\n"
        "> Olha o que acontece quando você separa criação de execução.\n"
        "> Enquanto a IA escreve e revisa, um script cuida de toda a parte repetitiva.\n\n"
        "## Bloco 2 — A regra de ouro\n\n"
        "> Cada vídeo tem um único arquivo JSON de estado.\n"
        "> Se cair no meio, ele retoma exatamente de onde parou.\n\n"
        "## Bloco 3 — Fechamento\n\n"
        "> Comece com um único canal, treine o Fiscal e só automatize os portões quando confiar no resultado.\n",
        encoding="utf-8",
    )
    ed0 = d0 / "04-edicao" / pasta0
    br0 = d0 / "02-gravacoes-brutas" / pasta0
    ed0.mkdir(parents=True, exist_ok=True)
    br0.mkdir(parents=True, exist_ok=True)
    bol0 = ed0 / "boletim-fiscal-roteiro.md"
    bol0.write_text(
        "# Boletim Fiscal (Exemplo)\n\n"
        "**Decisão:** APROVADO (`status ok`)\n"
        "**Média:** 8,8 (mínima 8,2)\n\n"
        "- Gancho nos primeiros 3 s: 9,0\n"
        "- Clareza e ritmo de fala: 8,8\n"
        "- Originalidade e estrutura: 8,6\n",
        encoding="utf-8",
    )
    k0 = f"{c0['id']}-2026-01-automacao-ia"
    est0 = {
        "key": k0,
        "canal": c0["id"],
        "formato": "longo",
        "roteiro": str(rot0),
        "pasta_bruta": str(br0),
        "pasta_edicao": str(ed0),
        "composicao": "Video01",
        "criado_em": agora_str,
        "atualizado_em": agora_str,
        "etapa_atual": "aprovacao_roteiro",
        "portoes": True,
        "exemplo": True,
        "arquivos_exemplo": [str(rot0), str(bol0), str(ed0), str(br0)],
        "etapas": {
            "pauta": {"status": "ok", "quando": agora_str, "detalhe": "3 referências verificadas (exemplo)"},
            "roteiro": {"status": "ok", "quando": agora_str, "detalhe": rot0.name},
            "fiscal_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "Média 8,8 (boletim-fiscal-roteiro.md)"},
            "aprovacao_roteiro": {"status": "precisa_de_voce", "quando": agora_str, "detalhe": "Roteiro de exemplo pronto para você aprovar na Vila"},
        },
    }
    (videos_dir / f"{k0}.json").write_text(json.dumps(est0, ensure_ascii=False, indent=1), encoding="utf-8")
    (videos_dir / f"{k0}.log").write_text(
        f"[{agora_str}] registrado {k0} (exemplo)\n"
        f"[{agora_str}] fiscal_roteiro ok (8,8)\n"
        f"[{agora_str}] aguardando aprovacao_roteiro\n",
        encoding="utf-8",
    )
    criados.append(k0)

    # 2) Vídeo em montagem com 3 miniaturas e ficha de publicação
    d1 = cv.CANAIS_DIRS[c1["id"]]
    pasta1 = "01-juros-compostos"
    ed1 = d1 / "04-edicao" / pasta1
    br1 = d1 / "02-gravacoes-brutas" / pasta1
    th1 = d1 / "05-thumbnails" / pasta1
    ed1.mkdir(parents=True, exist_ok=True)
    br1.mkdir(parents=True, exist_ok=True)
    th1.mkdir(parents=True, exist_ok=True)
    ficha1 = ed1 / "ficha-de-publicacao.md"
    ficha1.write_text(
        "# Ficha de publicação (Exemplo)\n\n"
        "## Títulos\n"
        "1. O erro silencioso nos juros compostos que custa anos\n"
        "2. Quanto rende R$ 300 por mês em 10 anos na prática\n"
        "3. Juros compostos sem enrolação: a conta real\n\n"
        "## Descrição\n"
        "Simulação didática de exemplo para demonstrar a aba Ficha & Fiscal dentro da Vila dos Canais.\n\n"
        "## Tags\n"
        "juros compostos, educacao financeira, investimentos\n",
        encoding="utf-8",
    )
    t_arqs = []
    for nome_t, c_top, c_bot in (
        ("thumbA.png", (30, 64, 175), (15, 23, 42)),
        ("thumbB.png", (22, 163, 74), (6, 78, 59)),
        ("thumbC.png", (217, 119, 6), (120, 53, 15)),
    ):
        tp = th1 / nome_t
        _gerar_png_gradiente(tp, c_top, c_bot)
        t_arqs.append(str(tp))

    k1 = f"{c1['id']}-2026-01-juros-compostos"
    est1 = {
        "key": k1,
        "canal": c1["id"],
        "formato": "longo",
        "roteiro": "",
        "pasta_bruta": str(br1),
        "pasta_edicao": str(ed1),
        "composicao": "Video02",
        "criado_em": agora_str,
        "atualizado_em": agora_str,
        "etapa_atual": "montagem",
        "portoes": True,
        "exemplo": True,
        "arquivos_exemplo": [str(ficha1), str(ed1), str(br1), str(th1), *t_arqs],
        "etapas": {
            "pauta": {"status": "ok", "quando": agora_str, "detalhe": "Pauta aprovada"},
            "roteiro": {"status": "ok", "quando": agora_str, "detalhe": "Roteiro salvo"},
            "fiscal_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "Média 8,6"},
            "aprovacao_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "Aprovado"},
            "ficha": {"status": "ok", "quando": agora_str, "detalhe": "3 títulos e tags"},
            "thumb": {"status": "ok", "quando": agora_str, "detalhe": "3 miniaturas geradas"},
            "voz": {"status": "ok", "quando": agora_str, "detalhe": "-16.0 LUFS"},
            "aprovacao_voz": {"status": "ok", "quando": agora_str, "detalhe": "Aprovado"},
            "clipes": {"status": "ok", "quando": agora_str, "detalhe": "6 cenas separadas"},
            "fiscal_clipes": {"status": "ok", "quando": agora_str, "detalhe": "Aprovado"},
            "montagem": {"status": "rodando", "quando": agora_str, "detalhe": "Montando cenas no Remotion (exemplo)"},
        },
    }
    (videos_dir / f"{k1}.json").write_text(json.dumps(est1, ensure_ascii=False, indent=1), encoding="utf-8")
    criados.append(k1)

    # 3) Vídeo na revisão final do Fiscal
    d2 = cv.CANAIS_DIRS[c2["id"]]
    pasta2 = "01-oceano-profundo"
    ed2 = d2 / "04-edicao" / pasta2
    br2 = d2 / "02-gravacoes-brutas" / pasta2
    ed2.mkdir(parents=True, exist_ok=True)
    br2.mkdir(parents=True, exist_ok=True)
    k2 = f"{c2['id']}-2026-01-oceano-profundo"
    est2 = {
        "key": k2,
        "canal": c2["id"],
        "formato": "longo",
        "roteiro": "",
        "pasta_bruta": str(br2),
        "pasta_edicao": str(ed2),
        "composicao": "Video03",
        "criado_em": agora_str,
        "atualizado_em": agora_str,
        "etapa_atual": "fiscal_final",
        "portoes": True,
        "exemplo": True,
        "arquivos_exemplo": [str(ed2), str(br2)],
        "etapas": {
            "pauta": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "roteiro": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "fiscal_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "8,5"},
            "aprovacao_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "ficha": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "thumb": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "voz": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "aprovacao_voz": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "clipes": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "fiscal_clipes": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "montagem": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "render": {"status": "ok", "quando": agora_str, "detalhe": "-13.5 LUFS"},
            "fiscal_final": {"status": "rodando", "quando": agora_str, "detalhe": "Conferindo folha de quadros e potencial (exemplo)"},
        },
    }
    (videos_dir / f"{k2}.json").write_text(json.dumps(est2, ensure_ascii=False, indent=1), encoding="utf-8")
    criados.append(k2)

    # 4) Vídeo na criação de thumbs
    d3 = cv.CANAIS_DIRS[c3["id"]]
    pasta3 = "01-modelos-recorrencia"
    ed3 = d3 / "04-edicao" / pasta3
    br3 = d3 / "02-gravacoes-brutas" / pasta3
    ed3.mkdir(parents=True, exist_ok=True)
    br3.mkdir(parents=True, exist_ok=True)
    k3 = f"{c3['id']}-2026-01-modelos-recorrencia"
    est3 = {
        "key": k3,
        "canal": c3["id"],
        "formato": "longo",
        "roteiro": "",
        "pasta_bruta": str(br3),
        "pasta_edicao": str(ed3),
        "composicao": "Video04",
        "criado_em": agora_str,
        "atualizado_em": agora_str,
        "etapa_atual": "thumb",
        "portoes": True,
        "exemplo": True,
        "arquivos_exemplo": [str(ed3), str(br3)],
        "etapas": {
            "pauta": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "roteiro": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "fiscal_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "8,4"},
            "aprovacao_roteiro": {"status": "ok", "quando": agora_str, "detalhe": "OK"},
            "thumb": {"status": "rodando", "quando": agora_str, "detalhe": "Gerando 3 opções de miniatura (exemplo)"},
        },
    }
    (videos_dir / f"{k3}.json").write_text(json.dumps(est3, ensure_ascii=False, indent=1), encoding="utf-8")
    criados.append(k3)

    # Fila e notas de exemplo (preserva quaisquer itens reais já existentes)
    fila_real = []
    if cv.FILA_ARQ.exists():
        try:
            atual = json.loads(cv.FILA_ARQ.read_text(encoding="utf-8"))
            if isinstance(atual, list):
                fila_real = [r for r in atual if isinstance(r, dict) and not r.get("exemplo")]
        except Exception:
            pass
    fila_ex = [
        {"video_key": f"{c0['id']}-2026-02-agentes-paralelos", "canal": c0["nome"], "tema": "Como rodar dois vídeos ao mesmo tempo com trava de GPU", "status": "na_fila", "depois_de": None, "prioridade": 2, "criado_em": agora_str, "exemplo": True},
        {"video_key": f"{c1['id']}-2026-02-reserva-emergencia", "canal": c1["nome"], "tema": "Reserva de emergência passo a passo", "status": "na_fila", "depois_de": None, "prioridade": 3, "criado_em": agora_str, "exemplo": True},
        {"video_key": f"{c0['id']}-2026-01-automacao-ia-short", "canal": c0["nome"], "tema": "Short derivado do longo automacao-ia", "status": "na_fila", "depois_de": k0, "prioridade": 0, "criado_em": agora_str, "exemplo": True},
    ]
    cv.FILA_ARQ.write_text(json.dumps(fila_real + fila_ex, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    notas_real = []
    if cv.NOTAS_ARQ.exists():
        try:
            atual_n = json.loads(cv.NOTAS_ARQ.read_text(encoding="utf-8"))
            if isinstance(atual_n, list):
                notas_real = [r for r in atual_n if isinstance(r, dict) and not r.get("exemplo")]
        except Exception:
            pass
    notas_ex = [
        {"canal": c0["nome"], "semana": "exemplo", "nota": "A", "views_7d": 12400, "ctr_medio": 7.8, "retencao_media": 54.0, "observacao": "Exemplo: bom gancho", "criado_em": agora_str, "exemplo": True},
        {"canal": c1["nome"], "semana": "exemplo", "nota": "B", "views_7d": 6800, "ctr_medio": 6.1, "retencao_media": 49.0, "observacao": "Exemplo: estável", "criado_em": agora_str, "exemplo": True},
        {"canal": c2["nome"], "semana": "exemplo", "nota": "A", "views_7d": 15200, "ctr_medio": 8.4, "retencao_media": 58.0, "observacao": "Exemplo: ótima retenção", "criado_em": agora_str, "exemplo": True},
        {"canal": c3["nome"], "semana": "exemplo", "nota": "B", "views_7d": 4900, "ctr_medio": 5.9, "retencao_media": 47.0, "observacao": "Exemplo: testar títulos", "criado_em": agora_str, "exemplo": True},
    ]
    cv.NOTAS_ARQ.write_text(json.dumps(notas_real + notas_ex, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return criados


_SUBPASTAS_CANAL = (
    "01-roteiros", "02-gravacoes-brutas", "03-referencias",
    "04-edicao", "05-thumbnails", "06-publicados", "07-correio",
)


def limpar_exemplos(root: Path) -> list:
    cv = _ler_cfg_e_canais(root)
    bases_seguras = [
        (cdir / sub).resolve()
        for cdir in cv.CANAIS_DIRS.values()
        for sub in _SUBPASTAS_CANAL
    ]
    removidos = []
    chaves_rem = set()
    if cv.VIDEOS_DIR.exists():
        videos_root = cv.VIDEOS_DIR.resolve()
        for p in sorted(cv.VIDEOS_DIR.glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if d.get("exemplo") is not True:
                continue
            raw_key = str(d.get("key") or p.stem)
            try:
                key = cv.validar_identificador(raw_key, max_len=120)
            except ValueError:
                continue
            chaves_rem.add(key)
            for item in reversed(d.get("arquivos_exemplo") or []):
                try:
                    ip = Path(str(item))
                    if ip.is_symlink():
                        continue
                    ip_res = ip.resolve()
                except (OSError, ValueError):
                    continue
                if not cv.esta_dentro(ip_res, bases_seguras, estrito=True):
                    continue
                if ip_res.is_file():
                    ip_res.unlink(missing_ok=True)
                elif ip_res.is_dir():
                    shutil.rmtree(ip_res, ignore_errors=True)
            for ext in (".json", ".log", ".render.txt", ".lock", ".tmp"):
                alvo = (cv.VIDEOS_DIR / f"{key}{ext}").resolve()
                if alvo.is_relative_to(videos_root):
                    alvo.unlink(missing_ok=True)
            removidos.append(key)

    if cv.FILA_ARQ.exists():
        try:
            fila = json.loads(cv.FILA_ARQ.read_text(encoding="utf-8"))
            if isinstance(fila, list):
                fila_rest = [
                    r for r in fila
                    if isinstance(r, dict)
                    and not r.get("exemplo")
                    and r.get("video_key") not in chaves_rem
                    and r.get("depois_de") not in chaves_rem
                ]
                cv.FILA_ARQ.write_text(json.dumps(fila_rest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except Exception:
            pass

    if cv.NOTAS_ARQ.exists():
        try:
            notas = json.loads(cv.NOTAS_ARQ.read_text(encoding="utf-8"))
            if isinstance(notas, list):
                notas_rest = [
                    r for r in notas
                    if isinstance(r, dict)
                    and not r.get("exemplo")
                    and r.get("semana") != "exemplo"
                ]
                cv.NOTAS_ARQ.write_text(json.dumps(notas_rest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except Exception:
            pass

    if cv.ORDENS_ARQ.exists():
        rest_ordens = []
        for ln in cv.ORDENS_ARQ.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if o.get("exemplo") or o.get("key") in chaves_rem:
                continue
            rest_ordens.append(json.dumps(o, ensure_ascii=False, separators=(",", ":")))
        if rest_ordens:
            cv.ORDENS_ARQ.write_text("\n".join(rest_ordens) + "\n", encoding="utf-8")
        else:
            cv.ORDENS_ARQ.unlink(missing_ok=True)

    return removidos
