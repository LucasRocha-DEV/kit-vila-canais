"""Gerador 100% procedural (Python padrão) dos sprites e ícones originais em pixel art.

Não utiliza dependências externas nem ferramentas de IA. Gera exclusivamente
chunks PNG padrão (IHDR, IDAT, IEND) sem metadados embutidos.
"""
import struct
import zlib
from pathlib import Path

BASE = Path(__file__).resolve().parent
SPRITES_DIR = BASE / "sprites"
ICONS_DIR = BASE / "icons"


def _hex(c: str, a: int = 255) -> tuple[int, int, int, int]:
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def _escala_cor(rgba: tuple[int, int, int, int], fator: float) -> tuple[int, int, int, int]:
    r, g, b, a = rgba
    return (
        max(0, min(255, int(r * fator))),
        max(0, min(255, int(g * fator))),
        max(0, min(255, int(b * fator))),
        a,
    )


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)


def _codificar_png(grade: list[list[tuple[int, int, int, int]]], opaco_rgb: bool = False) -> bytes:
    altura = len(grade)
    largura = len(grade[0]) if altura else 0
    linhas = []
    for row in grade:
        if opaco_rgb:
            buf = bytearray([0])
            for r, g, b, _a in row:
                buf.extend((r, g, b))
        else:
            buf = bytearray([0])
            for r, g, b, a in row:
                buf.extend((r, g, b, a))
        linhas.append(bytes(buf))
    raw = b"".join(linhas)
    color_type = 2 if opaco_rgb else 6
    ihdr = struct.pack("!IIBBBBB", largura, altura, 8, color_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw, level=9))
        + _png_chunk(b"IEND", b"")
    )


def _escalar_grade(grade: list[list[tuple[int, int, int, int]]], larg_alvo: int, alt_alvo: int):
    alt_orig = len(grade)
    larg_orig = len(grade[0])
    out = []
    for y in range(alt_alvo):
        sy = min(alt_orig - 1, (y * alt_orig) // alt_alvo)
        linha_src = grade[sy]
        out.append([linha_src[min(larg_orig - 1, (x * larg_orig) // larg_alvo)] for x in range(larg_alvo)])
    return out


def _gravar_ico(destino: Path, tamanhos: list[tuple[int, bytes]]):
    # Header ICONDIR: reserved=0, type=1 (ICO), count=len
    cabecalho = struct.pack("<HHH", 0, 1, len(tamanhos))
    offset = 6 + 16 * len(tamanhos)
    entradas = []
    blobs = []
    for tam, png_bytes in tamanhos:
        dim = 0 if tam >= 256 else tam
        entradas.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png_bytes), offset))
        blobs.append(png_bytes)
        offset += len(png_bytes)
    destino.write_bytes(cabecalho + b"".join(entradas) + b"".join(blobs))


def _nova_tela(w: int, h: int, fundo=(0, 0, 0, 0)):
    return [[fundo for _ in range(w)] for _ in range(h)]


def _rect(g, x: int, y: int, w: int, h: int, cor):
    gh = len(g)
    gw = len(g[0]) if gh else 0
    for py in range(max(0, y), min(gh, y + h)):
        row = g[py]
        for px in range(max(0, x), min(gw, x + w)):
            row[px] = cor


def _px(g, x: int, y: int, cor):
    if 0 <= y < len(g) and 0 <= x < len(g[0]):
        g[y][x] = cor


def _contornar_sprite(g, contorno=(18, 16, 28, 255)):
    h = len(g)
    w = len(g[0])
    out = [row[:] for row in g]
    for y in range(h):
        for x in range(w):
            if g[y][x][3] != 0:
                continue
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and g[ny][nx][3] > 0:
                    out[y][x] = contorno
                    break
    return out


_PERSONAGENS = {
    "Analista": {"cor": "#18a5c9", "cabelo": "#3b2314", "pele": "#e5b48b", "chapeu": "nenhum", "item": "tablet"},
    "Carregador": {"cor": "#6b3b1f", "cabelo": "#1e1a24", "pele": "#c98b5b", "chapeu": "bone_marrom", "item": "caixa"},
    "Carteiro": {"cor": "#eab308", "cabelo": "#3b2314", "pele": "#e5b48b", "chapeu": "bone_amarelo", "item": "carta"},
    "Construtor": {"cor": "#4b5563", "cabelo": "#2c1c12", "pele": "#d99e73", "chapeu": "capacete", "item": "chave"},
    "Designer": {"cor": "#7b3fe4", "cabelo": "#4a1d59", "pele": "#f0c29c", "chapeu": "boina", "item": "pincel"},
    "Diretor": {"cor": "#1d2b6b", "cabelo": "#241d26", "pele": "#e5b48b", "chapeu": "nenhum", "item": "gravata"},
    "Estrategista": {"cor": "#3b2f9e", "cabelo": "#cbd5e1", "pele": "#e5b48b", "chapeu": "oculos", "item": "estrela"},
    "Fiscal": {"cor": "#7a1630", "cabelo": "#1f2937", "pele": "#d99e73", "chapeu": "nenhum", "item": "prancheta"},
    "Montadora": {"cor": "#e9605a", "cabelo": "#2d1b2e", "pele": "#f0c29c", "chapeu": "fone_rosa", "item": "claquete"},
    "Narrador": {"cor": "#0f8a8f", "cabelo": "#2a1b12", "pele": "#d99e73", "chapeu": "fone_ciano", "item": "mic"},
    "Pauteiro": {"cor": "#2f6b3a", "cabelo": "#4a2c18", "pele": "#e5b48b", "chapeu": "chapeu_verde", "item": "lupa"},
    "Roteirista": {"cor": "#d99a1e", "cabelo": "#2f1e14", "pele": "#f0c29c", "chapeu": "nenhum", "item": "papel"},
    "Shorteiro": {"cor": "#e0661b", "cabelo": "#1f1824", "pele": "#d99e73", "chapeu": "bone_laranja", "item": "celular"},
}


def _desenhar_sprite(cfg: dict) -> list[list[tuple[int, int, int, int]]]:
    g = _nova_tela(16, 20)
    roupa = _hex(cfg["cor"])
    roupa_escura = _escala_cor(roupa, 0.72)
    cabelo = _hex(cfg["cabelo"])
    pele = _hex(cfg["pele"])
    pele_sombra = _escala_cor(pele, 0.85)
    olho = _hex("#161420")
    calca = _hex("#27233a")
    sapato = _hex("#14111d")
    ouro = _hex("#ffd76a")
    branco = _hex("#f8fafc")
    prata = _hex("#cbd5e1")

    # Cabeça + cabelo base (grade 16x20)
    _rect(g, 5, 2, 6, 2, cabelo)
    _px(g, 4, 3, cabelo)
    _px(g, 11, 3, cabelo)
    _rect(g, 5, 4, 6, 4, pele)
    _rect(g, 5, 7, 6, 1, pele_sombra)
    _px(g, 6, 5, olho)
    _px(g, 9, 5, olho)

    # Chapéus / acessórios na cabeça
    chap = cfg["chapeu"]
    if chap == "capacete":
        _rect(g, 4, 1, 8, 2, ouro)
        _rect(g, 3, 3, 10, 1, _hex("#d97706"))
    elif chap == "boina":
        _rect(g, 4, 1, 7, 2, _hex("#a855f7"))
        _px(g, 11, 2, _hex("#7e22ce"))
    elif chap in ("bone_amarelo", "bone_marrom", "bone_laranja"):
        cor_b = ouro if chap == "bone_amarelo" else (_hex("#854d0e") if chap == "bone_marrom" else _hex("#fb923c"))
        _rect(g, 4, 1, 7, 2, cor_b)
        _rect(g, 4, 3, 9, 1, _escala_cor(cor_b, 0.8))
    elif chap == "chapeu_verde":
        _rect(g, 5, 1, 6, 2, _hex("#166534"))
        _rect(g, 3, 3, 10, 1, _hex("#14532d"))
    elif chap in ("fone_rosa", "fone_ciano"):
        cf = _hex("#f472b6") if chap == "fone_rosa" else _hex("#22d3ee")
        _rect(g, 5, 1, 6, 1, cf)
        _rect(g, 4, 3, 1, 3, cf)
        _rect(g, 11, 3, 1, 3, cf)
    elif chap == "oculos":
        _rect(g, 5, 5, 2, 1, _hex("#38bdf8"))
        _rect(g, 9, 5, 2, 1, _hex("#38bdf8"))
        _px(g, 7, 5, prata)
        _px(g, 8, 5, prata)

    # Tronco e braços
    _rect(g, 4, 8, 8, 5, roupa)
    _rect(g, 4, 12, 8, 1, roupa_escura)
    _rect(g, 3, 9, 1, 4, roupa_escura)
    _rect(g, 12, 9, 1, 4, roupa_escura)
    _px(g, 3, 13, pele)
    _px(g, 12, 13, pele)

    # Pernas e sapatos
    _rect(g, 5, 13, 2, 4, calca)
    _rect(g, 9, 13, 2, 4, calca)
    _rect(g, 5, 17, 2, 1, sapato)
    _rect(g, 9, 17, 2, 1, sapato)

    # Item característico
    item = cfg["item"]
    if item == "gravata":
        _px(g, 7, 8, branco)
        _px(g, 8, 8, branco)
        _rect(g, 7, 9, 2, 3, ouro)
    elif item == "prancheta":
        _rect(g, 11, 9, 3, 4, _hex("#92400e"))
        _rect(g, 12, 10, 2, 2, branco)
        _px(g, 12, 11, _hex("#22c55e"))
    elif item == "tablet":
        _rect(g, 11, 9, 3, 4, _hex("#0f172a"))
        _px(g, 12, 11, _hex("#22c55e"))
        _px(g, 13, 10, _hex("#38bdf8"))
    elif item == "caixa":
        _rect(g, 10, 9, 4, 4, _hex("#d97706"))
        _rect(g, 10, 10, 4, 1, _hex("#b45309"))
    elif item == "carta":
        _rect(g, 11, 10, 4, 3, branco)
        _px(g, 12, 11, _hex("#ef4444"))
        _px(g, 13, 11, _hex("#ef4444"))
    elif item == "chave":
        _rect(g, 12, 7, 1, 6, prata)
        _rect(g, 11, 6, 3, 2, prata)
    elif item == "pincel":
        _rect(g, 12, 8, 1, 5, _hex("#a16207"))
        _px(g, 12, 7, _hex("#ec4899"))
        _px(g, 13, 7, ouro)
    elif item == "estrela":
        _px(g, 12, 10, _hex("#c084fc"))
        _rect(g, 11, 11, 3, 2, _hex("#a855f7"))
        _px(g, 12, 9, ouro)
    elif item == "claquete":
        _rect(g, 11, 9, 4, 4, _hex("#111827"))
        _px(g, 11, 9, branco)
        _px(g, 13, 9, branco)
    elif item == "mic":
        _rect(g, 12, 8, 2, 2, prata)
        _rect(g, 12, 10, 1, 3, _hex("#334155"))
    elif item == "lupa":
        _rect(g, 11, 8, 3, 3, _hex("#7dd3fc"))
        _px(g, 12, 9, branco)
        _px(g, 11, 11, _hex("#475569"))
    elif item == "papel":
        _rect(g, 11, 9, 3, 4, branco)
        _px(g, 12, 10, _hex("#64748b"))
        _px(g, 12, 12, _hex("#64748b"))
    elif item == "celular":
        _rect(g, 12, 9, 3, 4, _hex("#0f172a"))
        _rect(g, 12, 10, 2, 2, _hex("#f97316"))
        _px(g, 13, 10, branco)

    com_borda = _contornar_sprite(g)
    return _escalar_grade(com_borda, 32, 40)


def _desenhar_icone_32():
    g = _nova_tela(32, 32, _hex("#0d0b14"))
    # Moldura sutil e gramado na base
    _rect(g, 0, 24, 32, 8, _hex("#254b30"))
    _rect(g, 0, 23, 32, 1, _hex("#366b45"))
    # Estrelas
    for sx, sy, c in ((4, 4, "#9e95b8"), (26, 5, "#ffd76a"), (9, 8, "#cbd5e1"), (23, 9, "#9e95b8")):
        _px(g, sx, sy, _hex(c))

    # 3 casinhas em pixel art
    casas = [
        (2, "#2563eb", "#1d4ed8"),
        (12, "#16a34a", "#15803d"),
        (22, "#9333ea", "#7e22ce"),
    ]
    for cx, telhado, telhado_esc in casas:
        _rect(g, cx + 1, 16, 6, 8, _hex("#eadcc5"))
        _rect(g, cx + 1, 16, 6, 1, _hex("#cbb89b"))
        _rect(g, cx, 14, 8, 2, telhado_esc if isinstance(telhado_esc, tuple) else _hex(telhado_esc))
        _rect(g, cx + 1, 12, 6, 2, _hex(telhado))
        _rect(g, cx + 2, 11, 4, 1, _hex(telhado))
        # Janelas e porta
        _rect(g, cx + 2, 18, 2, 2, _hex("#ffd76a"))
        _rect(g, cx + 5, 18, 1, 2, _hex("#93c5fd"))
        _rect(g, cx + 3, 21, 2, 3, _hex("#5a3420"))

    # Emblema Play dourado no topo central (triângulo limpo)
    _rect(g, 11, 2, 10, 7, _hex("#191428"))
    _rect(g, 12, 3, 8, 5, _hex("#1e1830"))
    _rect(g, 14, 3, 1, 5, _hex("#ffd76a"))
    _rect(g, 15, 4, 1, 3, _hex("#ffd76a"))
    _px(g, 16, 5, _hex("#ffd76a"))
    return g


def _desenhar_icone_16():
    g = _nova_tela(16, 16, _hex("#0d0b14"))
    _rect(g, 0, 12, 16, 4, _hex("#254b30"))
    for cx, cor in ((1, "#2563eb"), (6, "#16a34a"), (11, "#9333ea")):
        _rect(g, cx, 7, 4, 1, _hex(cor))
        _rect(g, cx + 1, 6, 2, 1, _hex(cor))
        _rect(g, cx, 8, 4, 4, _hex("#eadcc5"))
        _px(g, cx + 1, 9, _hex("#ffd76a"))
        _px(g, cx + 2, 10, _hex("#5a3420"))
    _rect(g, 6, 1, 4, 4, _hex("#1e1830"))
    _rect(g, 7, 2, 1, 2, _hex("#ffd76a"))
    _px(g, 8, 2, _hex("#ffd76a"))
    return g


def gerar_tudo():
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)

    for nome, cfg in _PERSONAGENS.items():
        grade = _desenhar_sprite(cfg)
        (SPRITES_DIR / f"{nome}.png").write_bytes(_codificar_png(grade, opaco_rgb=False))

    base32 = _desenhar_icone_32()
    base16 = _desenhar_icone_16()

    png32 = _codificar_png(base32, opaco_rgb=False)
    png48 = _codificar_png(_escalar_grade(base32, 48, 48), opaco_rgb=False)
    png16 = _codificar_png(base16, opaco_rgb=False)

    (ICONS_DIR / "icon-32.png").write_bytes(png32)
    (ICONS_DIR / "icon-192.png").write_bytes(_codificar_png(_escalar_grade(base32, 192, 192), opaco_rgb=False))
    (ICONS_DIR / "icon-512.png").write_bytes(_codificar_png(_escalar_grade(base32, 512, 512), opaco_rgb=False))
    # apple-touch-icon exige PNG RGB opaco (sem canal alfa)
    (ICONS_DIR / "apple-touch-icon.png").write_bytes(_codificar_png(_escalar_grade(base32, 180, 180), opaco_rgb=True))
    _gravar_ico(ICONS_DIR / "favicon.ico", [(16, png16), (32, png32), (48, png48)])


if __name__ == "__main__":
    gerar_tudo()
    print("Assets originais gerados em:", SPRITES_DIR, "e", ICONS_DIR)
