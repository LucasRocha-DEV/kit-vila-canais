"""Vila ao vivo em texto para o cartão do Painel (Dashboard) do OpenBot.
Não usa modelo de IA (zero cota). Lê vila_estado (esteira + logs + GPU + fila + ordens).
Uso: python vila_ao_vivo.py
"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import vila_estado as ve

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ICONE = {
    "pauta": "🔎", "roteiro": "📝", "fiscal_roteiro": "✔️", "ficha": "🏷️", "thumb": "🎨", "voz": "🎙️",
    "clipes": "🎞️", "fiscal_clipes": "✔️", "montagem": "✂️", "render": "🖥️", "fiscal_final": "🔍",
    "aprovacao_final": "👀", "publicar": "🚀", "aprovacao_roteiro": "👀📝", "aprovacao_voz": "👀🎙️",
}
STATUS = {"rodando": "trabalhando", "precisa_de_voce": "PRECISA DE VOCÊ", "falhou": "FALHOU", "pendente": "na espera"}
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def tempo(min_):
    if min_ is None:
        return ""
    if min_ < 1:
        return "agora"
    return f"há {min_} min" if min_ < 60 else f"há {min_ // 60} h"


def main():
    d = ve.coletar(incluir_sistema_sync=True)
    agora = datetime.now()
    gpu = d.get("gpu")
    gpu_txt = f" · GPU {gpu['uso']}% ({gpu['vram_usada']/1024:.1f}/{gpu['vram_total']/1024:.0f}GB)" if gpu else ""
    placa_txt = d["placa"] if d["placa"] else "livre"

    out = [
        f"🏘️ Vila ao vivo · {agora:%H:%M:%S}",
        f"🎛️ Placa: {placa_txt}{gpu_txt}",
    ]

    ativos = [a for a in d["agentes"].values() if a["estado"] == "trabalhando"]
    recentes = [a for a in d["agentes"].values() if a["estado"] == "recente"]
    if ativos:
        out.append("🟢 Ao vivo: " + ", ".join(f"{a['exibicao']} ({a['acao'][:28]})" for a in ativos[:4]))
    if recentes:
        out.append("🔵 Recentes: " + ", ".join(f"{a['exibicao']} ({tempo(a['ha_min'])})" for a in recentes[:4]))

    for c, nome, _ in ve.CANAIS:
        vs = [v for v in d["videos"] if v["canal"] == c]
        extras = [x for x in d.get("fora_esteira", []) if x["canal"] == c]
        out.append("")
        status_casa = f"{len(vs)} na esteira" if vs else (f"⚡ {len(extras)} ao vivo" if extras else "🌙 equipe dormindo")
        out.append(f"🏠 {nome.replace('Casa ', '')} · {status_casa}")
        for v in vs:
            out.append(f"🎬 {v['nome_curto']}  ({v['feitas']}/{v['total']})")
            st = "esperando a placa" if v.get("espera") else STATUS.get(v["status"], v["status"])
            out.append(f"   {ICONE.get(v['etapa'], '•')} {v['quem_exibicao']}: {v['etapa_nome']} · {st}")
        for x in extras[:3]:
            out.append(f"   ⚡ {x['exibicao']}: {x['acao']} ({x['assunto']}) · {tempo(x.get('ha_min'))}")

    cor = d.get("correio") or []
    out.append("")
    out.append(f"📬 Correio: {len(cor)}" + ("" if not cor else " · " + ", ".join(
        f"{c['nome_curto']} ({'falta pode publicar' if c['aprovado'] else 'esperando você'})" for c in cor)))
    fl = d.get("fila")
    ord_pend = sum(1 for o in (d.get("ordens") or []) if o.get("status") == "pendente")
    out.append(f"🏥 Fila: {'?' if fl is None else len(fl)} · 📨 Ordens da Vila: {ord_pend}")

    ents = d.get("entregas_recentes") or []
    if ents:
        out.append("")
        for e in ents[:3]:
            out.append(f"📦 {e['hora']} {e['de_exibicao']} → {e['para_exibicao']}: {e['arquivos'][0]['nome']}")
    print("\n".join(out))


if __name__ == "__main__":
    try:
        kw = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
        subprocess.run(
            [sys.executable, "-I", "-X", "utf8", str(AQUI / "vila_servidor.py"), "--garantir"],
            timeout=10, env=os.environ.copy(), **kw
        )
    except Exception:
        pass
    main()
