# Manual: Correio e publicação (Carregador)

**TRAVA OBRIGATÓRIA:** esta etapa só pode publicar ou agendar no YouTube Studio depois de receber um `"pode publicar"` explícito do criador.

**Entrada:** pasta do Correio `<canal>\07-correio\<pasta>\` contendo vídeo final, prévia, thumbs e `publicacao.md`.

## Checklist antes de publicar
1. Conferir se está no canal certo do YouTube Studio.
2. Copiar exatamente o título escolhido, a descrição e as tags de `publicacao.md`.
3. Subir a miniatura aprovada (`thumbA`, `thumbB` ou `thumbC`).
4. Marcar público ("Não é conteúdo para crianças"), idioma e declaração de uso de mídia sintética conforme política do canal.
5. Configurar tela final e card (em Shorts derivados de longo, vincular o vídeo longo como vídeo relacionado e fixar comentário com o link).
6. Aguardar verificação de direitos autorais concluir sem bloqueios.
7. Se não houver sessão aberta no Studio, pedir intervenção do criador com `request_takeover` — nunca digitar senhas.

## Pronto quando (medido)
- Link do vídeo publicado/agendado conferido e registrado com `esteira.py marcar <key> publicar ok "<url>"`.
