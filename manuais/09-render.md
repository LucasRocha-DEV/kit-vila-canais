# Manual: Render, master e prévias

**Execução padrão:** feita automaticamente pelo script `esteira.py render <video_key>`.
O script valida TypeScript, renderiza o Remotion em `--gl=angle`, aplica masterização automática entre `-14` e `-13 LUFS` (pico < `-1 dBTP`), gera folha de quadros `8x5`, prévia leve iPhone (`<= 9 MB`), prévia celular (`<= 30 MB`) e transcrição final com Whisper. No Windows com 2 GPUs, o ajuste da preferência pela placa NVIDIA no Registro (`GpuPreference=2`) é opcional e só ocorre quando `"ajustar_preferencia_gpu_windows": true` no `config.json`.

## Regras
- Para refazer um vídeo reprovado: use `esteira.py render <key> --refazer` (o script guarda a versão anterior e o motivo por até 14 dias em `versao-anterior/`).
- Nunca rode dois renders no mesmo vídeo ao mesmo tempo; a trava de GPU já coordena vídeos paralelos.

## Pronto quando (medido)
- `esteira.py render <key>` termina com `RESULTADO ok`.
