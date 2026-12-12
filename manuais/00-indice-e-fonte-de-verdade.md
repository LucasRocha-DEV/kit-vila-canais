# Índice e fonte de verdade dos manuais

**Regra nº 1 (vale para todas as etapas e agentes):** se um canal tiver manual próprio em `manuais\canal-<id>\` ou arquivo de identidade dentro de `canais\<pasta-do-canal>\`, a regra específica do canal vence a regra geral abaixo. Os manuais numerados (`01` a `10`) definem o fluxo padrão (entrada, saída, trava e critério objetivo de "pronto quando").

## Mapa de leitura por etapa
| Etapa | Manual principal | Onde grava o resultado |
| --- | --- | --- |
| Pauta e referências | `01-pauta.md` | `<canal>\03-referencias\<pasta>\` |
| Roteiro | `02-roteiro.md` | `<canal>\01-roteiros\<pasta>.md` |
| Fiscal (portões 1, 2 e 3) | `03-fiscal.md` | `<canal>\04-edicao\<pasta>\boletim-fiscal-*.md` |
| Títulos, descrição e ficha | `04-titulos-descricao-ficha.md` | `<canal>\04-edicao\<pasta>\ficha-de-publicacao.md` |
| Thumbnails (3 opções) | `05-thumb.md` | `<canal>\05-thumbnails\<pasta>\` |
| Voz local + decupagem | `06-voz.md` + `esteira.py voz` | `<canal>\02-gravacoes-brutas\<pasta>\` |
| Clipes e mídias | `07-clipes.md` | `<canal>\02-gravacoes-brutas\<pasta>\midias\` |
| Montagem (Remotion) | `08-montagem.md` | `<projeto-remotion>\src\<composicao>\` |
| Render, master e prévias | `09-render.md` + `esteira.py render` | `<canal>\04-edicao\<pasta>\` |
| Correio e publicação | `10-publicar.md` | `<canal>\07-correio\<pasta>\` e `06-publicados\` |

Para criar a ficha de identidade de um novo canal, copie `manuais/canal-modelo/00-leia-primeiro.md` e preencha os dados do nicho e público.
