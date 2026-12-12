"""Narra o roteiro localmente usando OmniVoice (VoiceStudio), um trecho por linha "> " do roteiro.
Uso: python narrar_omnivoice.py <roteiro.md> <pasta_trechos> [voice_id] [--so-json]
Pula trechos que já existem e gera trechos.json para a decupagem no esteira.py.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ESTEIRA = AQUI.parent
if str(ESTEIRA) not in sys.path:
    sys.path.insert(0, str(ESTEIRA))

import config_vila as cv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Dicionário de pronúncia falada para siglas e termos comuns em português
ANOS = {
    "2023": "dois mil e vinte e três",
    "2024": "dois mil e vinte e quatro",
    "2025": "dois mil e vinte e cinco",
    "2026": "dois mil e vinte e seis",
    "2027": "dois mil e vinte e sete",
    "2028": "dois mil e vinte e oito",
}
SIGLAS = {
    "CLT": "C L T", "FGTS": "F G T S", "INSS": "I N S S", "IBGE": "I B G É",
    "CDB": "C D B", "CDI": "C D I", "IPVA": "I P V A", "IOF": "I O F",
    "VPS": "V P S", "MCP": "M C P", "LLM": "L L M", "API": "A P I",
    "HTML": "H T M L", "CSS": "C S S", "JSON": "Jeison", "GPU": "G P U",
    "CPU": "C P U", "RAM": "Rãm", "URL": "U R L", "SSE": "S S E",
    "PWA": "P W A", "PC": "P C", "QR": "Q R", "MEI": "M E I", "CNPJ": "C N P J",
}
TERMOS = {
    "NVIDIA": "Envídia",
    "GitHub": "Guitráb",
    "OpenBot": "Ópen Bót",
    "Remotion": "Rimôuxan",
    "OmniVoice": "Ômni Vóice",
    "Tailscale": "Têio Scêio",
    "VoiceStudio": "Vóice Estúdio",
    "YouTube": "Iutúbi",
    "iPhone": "Aifone",
    "Apple": "Épou",
    "Hugging Face": "Rãguim Fêice",
    "n8n": "n oito n",
    "3D": "três dê",
    "cache": "cachê",
}
PALAVRAS_EN = {"Pro": "Prô", "Plus": "Plúss", "high": "rai", "low": "lôu"}


def validar_voice_id(voz: str) -> str:
    txt = str(voz or "").strip()
    if not txt or txt == "SEU_ID_DE_VOZ_NO_VOICESTUDIO":
        raise ValueError(
            "Configure 'voz.voice_id' no config.json antes de gerar voz. "
            "No Windows, rode: voicestudio.exe voices para ver o ID da sua voz clonada."
        )
    if txt.startswith("-") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:@ / -]{0,119}", txt):
        raise ValueError("voice_id inválido")
    if any(ord(c) < 32 for c in txt):
        raise ValueError("voice_id contém caractere de controle")
    return txt


def validar_idioma(idioma: str) -> str:
    txt = str(idioma or "").strip() or "pt"
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Za-z]{2,4})?", txt):
        raise ValueError(f"idioma inválido: {idioma!r}")
    return txt


def para_fala(t: str) -> str:
    t = t.replace("**", "")
    t = re.sub(r"\s*//\s*", " ", t)
    t = re.sub(r"\s*/\s*", " ", t)
    t = t.replace("↗", "").replace("↘", "")
    for a, e in ANOS.items():
        t = t.replace(a, e)
    for a, e in TERMOS.items():
        t = t.replace(a, e)
    for s, e in SIGLAS.items():
        t = re.sub(rf"\b{s}\b", e, t)
    for s, e in PALAVRAS_EN.items():
        t = re.sub(rf"\b{s}\b", e, t)
    t = t.replace('"', "")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^-+\s*", "", t).strip()
    return t


def _localizar_cli() -> str:
    for cand in (
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\VoiceStudio\resources\cli\voicestudio.exe"),
        os.path.expandvars(r"%ProgramFiles%\VoiceStudio\resources\cli\voicestudio.exe"),
    ):
        if os.path.exists(cand):
            return cand
    return ""


def main():
    ap = argparse.ArgumentParser(description="Gera trechos de voz OmniVoice a partir de roteiro Markdown")
    ap.add_argument("roteiro")
    ap.add_argument("pasta")
    ap.add_argument("voice_id", nargs="?")
    ap.add_argument("--so-json", action="store_true")
    a = ap.parse_args()

    try:
        voz = validar_voice_id(a.voice_id if a.voice_id is not None else str(cv.VOZ_CONF.get("voice_id") or ""))
        idioma = validar_idioma(str(cv.VOZ_CONF.get("idioma") or "pt"))
    except ValueError as ex:
        sys.exit(str(ex))

    roteiro_p = Path(a.roteiro)
    if not roteiro_p.is_file():
        sys.exit(f"Roteiro não encontrado: {a.roteiro}")
    if not a.pasta or "\x00" in a.pasta:
        sys.exit("Pasta de trechos inválida")

    os.makedirs(a.pasta, exist_ok=True)

    trechos, bloco = [], 0
    with roteiro_p.open(encoding="utf-8") as fp:
        for linha in fp:
            m = re.match(r"^## (?:Bloco\s+)?(\d+)[.\s—:-]", linha)
            if m:
                bloco = int(m.group(1))
                continue
            if linha.startswith("> ") and bloco:
                bruto = linha[2:].strip()
                pausa = "[PAUSA]" in bruto
                bruto = bruto.replace("[PAUSA]", "")
                if len(para_fala(bruto).split()) > 45:
                    pedacos, atual = [], ""
                    for p in re.split(r"\s*/\s*", bruto):
                        if atual and len(para_fala(atual + " / " + p).split()) > 40:
                            pedacos.append(atual)
                            atual = p
                        else:
                            atual = (atual + " / " + p) if atual else p
                    pedacos.append(atual)
                else:
                    pedacos = [bruto]
                for p in pedacos:
                    fala = para_fala(p)
                    if fala:
                        trechos.append({"bloco": bloco, "pausa": pausa, "texto": fala})

    max_palavras = 45
    juntos = []
    for tr in trechos:
        ult = juntos[-1] if juntos else None
        if ult and ult["bloco"] == tr["bloco"] and not ult["pausa"] and not tr["pausa"] and len((ult["texto"] + " " + tr["texto"]).split()) <= max_palavras:
            ult["texto"] += " " + tr["texto"]
        else:
            juntos.append(dict(tr))

    trechos = juntos
    with open(os.path.join(a.pasta, "trechos.json"), "w", encoding="utf-8") as fp:
        json.dump(trechos, fp, ensure_ascii=False, indent=1)
    print("trechos:", len(trechos), flush=True)
    if a.so_json:
        sys.exit(0)

    cli = _localizar_cli()
    if not cli:
        sys.exit("VoiceStudio CLI não encontrado neste computador")

    status = subprocess.run([cli, "status"], capture_output=True, text=True)
    if "is running" not in (status.stdout or ""):
        sys.exit("VoiceStudio fechado: abra o aplicativo e rode novamente")

    for i, tr in enumerate(trechos):
        out = os.path.join(a.pasta, f"{i:03d}.wav")
        if os.path.exists(out):
            continue
        texto_fala = re.sub(r"^-+\s*", "", str(tr["texto"])).strip()
        if not texto_fala:
            continue
        t = time.time()
        r = subprocess.run(
            [cli, "speak", "--voice", voz, "--engine", "omnivoice", "--language", idioma, "-o", out, "--overwrite", texto_fala],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if r.returncode != 0 or not os.path.exists(out):
            print(f"[{i + 1}/{len(trechos)}] ERRO: {(r.stderr or '').strip()[:200]}", flush=True)
            continue
        dur = float(
            subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                capture_output=True, text=True
            ).stdout or 0
        )
        n = len(texto_fala.split())
        print(f"[{i + 1}/{len(trechos)}] bloco {tr['bloco']} {dur:5.1f}s de áudio em {time.time() - t:4.0f}s ({n / max(dur, 0.1) * 60:.0f} pal/min)", flush=True)
    print("fim", flush=True)


if __name__ == "__main__":
    main()
