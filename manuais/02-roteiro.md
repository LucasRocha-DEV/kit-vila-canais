# Manual: Roteiro (Roteirista)

> **Fonte de verdade:** leia primeiro `00-indice-e-fonte-de-verdade.md` e o manual do canal.

**Entrada:** pauta em `03-referencias\<pasta>\`, melhores roteiros em `roteiros_aprovados`, regras em `correcoes_do_criador`.
**Saída:** `<canal>\01-roteiros\<pasta>.md`.

## Formato compatível com o script de voz
Use blocos numerados `## Bloco N` e falas iniciadas por `> `:
```markdown
# Título provisório

## Bloco 1 — Gancho
> Primeira frase curta que entrega tensão ou promessa concreta.
> Segunda frase direta sem enrolação.
```
- Não use negrito (`**`), links ou marcadores dentro das linhas `> `.
- Use `[PAUSA]` apenas onde desejar pausa dramática de 1 segundo na decupagem.

## Regras
- Gancho forte nos primeiros 15 segundos (primeiras ~40 palavras).
- Ritmo alvo padrão: ~180 palavras/min (±10% da duração-alvo do canal).
- Frases curtas e faláveis; evitar tom de tradução literal ou texto enciclopédico.
- Não repetir o mesmo gancho ou estrutura dos últimos 3 vídeos do canal.
- Toda afirmação factual ou numérica precisa existir na pauta com fonte.

## Pronto quando (medido)
- Formato `## Bloco N` + `> fala` válido para `esteira.py voz`.
- Contagem de palavras dentro de ±10% da meta.
- Gancho concreto presente nos primeiros 15 s.

## Regras do Criador
- (A rotina Treinador adiciona novas correções aqui automaticamente.)
