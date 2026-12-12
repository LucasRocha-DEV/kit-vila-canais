# Manual: Voz e decupagem

**Execução padrão:** feita automaticamente pelo script `esteira.py voz <video_key>`.
O script gera os trechos com OmniVoice (VoiceStudio), confere palavra por palavra com Whisper `large-v3`, regenera automaticamente qualquer trecho abaixo de `85%` de similaridade (até 3 voltas), apara silêncios, normaliza em `-16 LUFS` e grava `narracao-completa.wav` + `cues.json`.

## Regras para ajustes pontuais (Narrador)
- Se algum termo ou sigla sair com pronúncia errada, adicione o ajuste fonético em `esteira/ferramentas/narrar_omnivoice.py`, apague apenas o arquivo `0NN.wav` daquele trecho e rode `esteira.py voz <key>` novamente.
- Nunca acelere áudio pronto para corrigir ritmo.
- Respeite sempre a trava de GPU (`trava-placa-de-video/ocupada.json`).

## Pronto quando (medido)
- `esteira.py voz <key>` termina com `RESULTADO ok`, `narracao-completa.wav` em `-16 ± 1 LUFS` e `cues.json` cobrindo 100% dos blocos.
