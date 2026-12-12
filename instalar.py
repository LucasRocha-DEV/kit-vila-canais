"""Instalador local da Vila dos Canais.

Uso:
  python instalar.py                   Prepara config.json, pastas dos canais e exemplos visuais
  python instalar.py --sem-exemplos    Prepara tudo sem criar vídeos de demonstração
  python instalar.py --limpar-exemplos Remove apenas os vídeos de exemplo (mantém seus vídeos reais)
  python instalar.py --so-checar       Apenas verifica Python e ferramentas disponíveis no PATH
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT / "esteira") not in sys.path:
    sys.path.insert(0, str(ROOT / "esteira"))
if str(ROOT / "exemplos") not in sys.path:
    sys.path.insert(0, str(ROOT / "exemplos"))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def checar_ambiente():
    print("\n=== Verificação de ambiente ===")
    py_ok = sys.version_info >= (3, 10)
    print(f"[{'OK' if py_ok else 'FALHOU'}] Python {sys.version.split()[0]} (mínimo 3.10)")

    ferramentas = [
        ("ffmpeg", "Obrigatório para áudio, corte de silêncio e prévias"),
        ("ffprobe", "Vem junto com o FFmpeg"),
        ("node", "Obrigatório apenas se usar render Remotion"),
        ("npx", "Vem junto com o Node.js"),
        ("yt-dlp", "Opcional para baixar referências do YouTube"),
        ("nvidia-smi", "Opcional (GPU NVIDIA acelera voz e render)"),
        ("tailscale", "Opcional para acessar a Vila com HTTPS privado no celular"),
    ]
    for cmd, desc in ferramentas:
        achou = shutil.which(cmd)
        tag = "OK" if achou else "OPCIONAL"
        print(f"[{tag:8}] {cmd:12} -> {achou or desc}")

    vs_cands = [
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\VoiceStudio\resources\cli\voicestudio.exe")),
        Path(os.path.expandvars(r"%ProgramFiles%\VoiceStudio\resources\cli\voicestudio.exe")),
    ]
    vs = next((p for p in vs_cands if p.exists()), None)
    print(f"[{'OK' if vs else 'OPCIONAL':8}] {'VoiceStudio':12} -> {vs or 'Opcional para clonagem de voz local (OmniVoice)'}")
    return py_ok


def main():
    ap = argparse.ArgumentParser(description="Instalador da Vila dos Canais")
    ap.add_argument("--sem-exemplos", action="store_true", help="Não criar vídeos fictícios de exemplo")
    ap.add_argument("--limpar-exemplos", action="store_true", help="Remover apenas os dados de exemplo")
    ap.add_argument("--so-checar", action="store_true", help="Apenas verificar dependências no sistema")
    a = ap.parse_args()

    py_ok = checar_ambiente()
    if a.so_checar:
        sys.exit(0 if py_ok else 1)

    if not py_ok:
        sys.exit("ERRO: Python 3.10 ou superior é obrigatório.")

    import dados_exemplo as de

    if a.limpar_exemplos:
        rem = de.limpar_exemplos(ROOT)
        print(f"\nExemplos removidos ({len(rem)}): {', '.join(rem) if rem else 'nenhum encontrado'}")
        return

    cfg_arq = ROOT / "config.json"
    ex_arq = ROOT / "config.exemplo.json"
    if not cfg_arq.exists() and ex_arq.exists():
        shutil.copy2(ex_arq, cfg_arq)
        print(f"\n[OK] Criado {cfg_arq} a partir de config.exemplo.json")
    else:
        print(f"\n[OK] Mantido {cfg_arq} existente")

    import importlib
    import config_vila as cv
    importlib.reload(cv)

    cv.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    cv.VEZ_DIR.mkdir(parents=True, exist_ok=True)
    cv.TRAVA_DIR.mkdir(parents=True, exist_ok=True)

    subpastas = (
        "01-roteiros", "02-gravacoes-brutas", "03-referencias",
        "04-edicao", "05-thumbnails", "06-publicados", "07-correio",
    )
    for c in cv.CANAIS_LISTA:
        cdir = cv.CANAIS_DIRS[c["id"]]
        for sub in subpastas:
            (cdir / sub).mkdir(parents=True, exist_ok=True)
        print(f"[OK] Pasta do canal '{c['nome']}': {cdir}")

    if not a.sem_exemplos:
        criados = de.criar_exemplos(ROOT)
        print(f"[OK] {len(criados)} vídeos de exemplo prontos para testar na Vila")

    print("\n=== Próximos passos ===")
    print("1) Subir a Vila ao Vivo:")
    print(f"   python \"{ROOT / 'esteira' / 'vila_servidor.py'}\"")
    print(f"2) Abrir no navegador: http://127.0.0.1:{cv.PORTA_PADRAO}")
    print(f"   Modo demo animado:  http://127.0.0.1:{cv.PORTA_PADRAO}/?demo=1")
    print("3) Criar a equipe no OpenBot seguindo: prompts/00-COMO-CRIAR-A-EQUIPE.md")
    print("4) Quando quiser limpar os exemplos: python instalar.py --limpar-exemplos")


if __name__ == "__main__":
    main()
