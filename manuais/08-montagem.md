# Manual: Montagem (Montador)

**Entrada:** `narracao-completa.wav`, `cues.json` e mídias aprovadas pelo Fiscal.
**Saída:** composição registrada no projeto Remotion + `esteira.py set <key> composicao=<Nome>`.

## Regras
- Pegue a trava cooperativa antes de editar arquivos compartilhados (`Root.tsx`):
  `esteira.py vez montador <key>` e ao finalizar `esteira.py libera montador <key>`.
- Duração total da composição sincronizada com `cues.json` (+0,3 s a +3 s após a última fala).
- Variar ritmo visual a cada 3 a 8 segundos; textos com margem segura longe das bordas e permanência mínima de `1,5 s`.
- Conferir quadros logo após cortes importantes (0,5 s depois) para garantir zero tela preta ou camada faltando.
- Validar tipos com `npx tsc --noEmit` antes de entregar.

## Pronto quando (medido)
- `tsc` sem erros na composição e `composicao=<Nome>` salvo no JSON do vídeo.
