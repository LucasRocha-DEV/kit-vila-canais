"""Carrega o melhor Whisper large-v3 possível nesta máquina.
Uso: from whisper_melhor import carregar; modelo, info = carregar()
- large-v3 na GPU (int8_float16, ~2,5 GB VRAM) quando houver memória de vídeo e bibliotecas CUDA;
- senão large-v3 na CPU (int8), igualmente preciso.
"""
import glob
import os
import subprocess
import time
from pathlib import Path

PRECISA_MB = 2600
TENTATIVAS_CPU = 6
ESPERA_S = 120


def _caminhos_dlls_cuda():
    cands = []
    if os.name == "nt":
        cands.extend(glob.glob(os.path.expandvars(r"%APPDATA%\VoiceStudio\runtime\project\.venv\Lib\site-packages\torch\lib")))
    try:
        import importlib.util
        spec = importlib.util.find_spec("torch")
        if spec and spec.origin:
            tlib = Path(spec.origin).parent / "lib"
            if tlib.is_dir():
                cands.append(str(tlib))
    except Exception:
        pass
    return list(dict.fromkeys(cands))


def _vram_livre_mb():
    try:
        o = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4
        ).stdout.strip().split(",")
        return int(o[0]) - int(o[1])
    except Exception:
        return 0


def carregar(modelo="large-v3", forcar=None):
    from faster_whisper import WhisperModel
    for d in _caminhos_dlls_cuda():
        if os.path.isdir(d):
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(d)
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")

    livre = _vram_livre_mb()
    if forcar != "cpu" and (livre >= PRECISA_MB or forcar == "gpu"):
        try:
            return WhisperModel(modelo, device="cuda", compute_type="int8_float16"), f"{modelo} GPU int8_float16 (livre {livre} MB)"
        except Exception as e:
            erro = str(e)[:120]
    else:
        erro = f"VRAM livre {livre} MB < {PRECISA_MB}"

    for tentativa in range(1, TENTATIVAS_CPU + 1):
        try:
            return WhisperModel(modelo, device="cpu", compute_type="int8"), f"{modelo} CPU int8 ({erro})"
        except (RuntimeError, MemoryError) as e:
            falta = isinstance(e, MemoryError) or "alloc" in str(e).lower() or "memory" in str(e).lower()
            if not falta or tentativa == TENTATIVAS_CPU:
                raise
            print(f"Whisper sem memória (tentativa {tentativa}/{TENTATIVAS_CPU}); aguardando {ESPERA_S}s", flush=True)
            time.sleep(ESPERA_S)


def audio_array(caminho):
    import numpy as np
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(caminho), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)
