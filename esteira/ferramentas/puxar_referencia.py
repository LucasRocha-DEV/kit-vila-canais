"""Puxa uma referência do YouTube: legenda limpa (txt com tempo), vídeo 720p e quadros.

Uso: python puxar_referencia.py <url> <pasta_saida> [--lang pt|en] [--quadros-cada 10] [--sem-video]
Precisa de yt-dlp, node e ffmpeg no PATH. Tenta novamente se o YouTube responder 429.

AVISO DE DIREITOS AUTORAIS E TERMOS DE USO:
Este script auxiliar é opcional. Use apenas em URLs públicas autorizadas para
estudo pessoal e análise de referência, respeitando direitos autorais e os
Termos de Serviço do YouTube e demais plataformas de vídeo.
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import time
import urllib.parse


def validar_url(url: str) -> str:
    txt = str(url or "").strip()
    if not txt or txt.startswith("-") or any(c in txt for c in ("\r", "\n", "\x00")):
        raise ValueError("URL inválida")
    u = urllib.parse.urlparse(txt)
    if u.scheme not in ("http", "https") or not u.netloc:
        raise ValueError("URL deve começar com http:// ou https://")
    return txt


def validar_lang(lang: str) -> str:
    txt = str(lang or "").strip()
    if not re.fullmatch(r"[a-z]{2}(?:-[A-Za-z]{2,4})?", txt):
        raise ValueError(f"idioma inválido: {lang!r}")
    return txt


def run(cmd, tries=4):
    r = None
    for i in range(tries):
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0 or "429" not in ((r.stdout or "") + (r.stderr or "")):
            return r
        time.sleep(45 * (i + 1))
    return r


def limpar(vtt, saida):
    out, last, ts = [], "", "00:00:00"
    with open(vtt, encoding="utf-8") as fp:
        linhas = fp.read().split("\n")
    for l in linhas:
        if "-->" in l:
            ts = l.split(" --> ")[0][:8]
            continue
        if l.startswith(("WEBVTT", "Kind", "Language")) or not l.strip():
            continue
        c = re.sub(r"<[^>]+>", "", l).replace("&gt;&gt;", ">>").strip()
        if c and c != last:
            out.append(f"[{ts}] {c}")
            last = c
    with open(saida, "w", encoding="utf-8") as fp:
        fp.write("\n".join(out))
    return len(out)


def main():
    ap = argparse.ArgumentParser(description="Baixa legenda e referência para estudo local")
    ap.add_argument("url")
    ap.add_argument("pasta")
    ap.add_argument("--lang", default="pt")
    ap.add_argument("--quadros-cada", type=int, default=10)
    ap.add_argument("--sem-video", action="store_true")
    a = ap.parse_args()

    try:
        url = validar_url(a.url)
        lang = validar_lang(a.lang)
    except ValueError as ex:
        sys.exit(f"ERRO: {ex}")

    if not a.pasta or "\x00" in a.pasta:
        sys.exit("ERRO: pasta de saída inválida")
    if a.quadros_cada < 1 or a.quadros_cada > 3600:
        sys.exit("ERRO: --quadros-cada deve ficar entre 1 e 3600")

    os.makedirs(a.pasta, exist_ok=True)
    os.chdir(a.pasta)
    base = ["yt-dlp", "--js-runtimes", "node"]
    run(base + ["--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", lang, "--sleep-subtitles", "5", "--sleep-requests", "2", "-o", "ref.%(ext)s", "--", url])
    vtts = [v for v in glob.glob("ref*.vtt")]
    if vtts:
        print("legenda:", limpar(vtts[0], f"transcricao-{lang}.txt"), "linhas")
    else:
        print("SEM legenda: baixando só o áudio e transcrevendo com Whisper (pode levar uns minutos)")
        run(base + ["-f", "ba/b", "-x", "--audio-format", "wav", "-o", "audio.%(ext)s", "--", url])
        if os.path.exists("audio.wav"):
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from whisper_melhor import carregar, audio_array
            m, info = carregar()
            print("whisper:", info)
            audio = audio_array("audio.wav")
            segs, _ = m.transcribe(audio, language=lang[:2], vad_filter=True, condition_on_previous_text=False)
            fmt = lambda s: "%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)
            linhas = [f"[{fmt(int(s.start))}] {s.text.strip()}" for s in segs]
            with open(f"transcricao-{lang}.txt", "w", encoding="utf-8") as fp:
                fp.write("\n".join(linhas))
            print("whisper:", len(linhas), "linhas")
    if not a.sem_video:
        run(base + ["-f", "bv*[height<=720]+ba/b[height<=720]", "--merge-output-format", "mp4", "-o", "referencia.mp4", "--", url])
        if os.path.exists("referencia.mp4"):
            os.makedirs("quadros", exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "referencia.mp4", "-vf", f"fps=1/{a.quadros_cada},scale=640:-1", "quadros/q%03d.jpg"])
            print("quadros:", len(os.listdir("quadros")))


if __name__ == "__main__":
    main()
