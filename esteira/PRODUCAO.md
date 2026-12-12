# Produção de um vídeo (esteira v4)

**Um condutor por vídeo**: uma tarefa do Diretor (`openbot.start_task`) que leva o vídeo do tema até a aprovação final. O condutor **não passa o vídeo adiante**: ele pede só as peças criativas de IA aos especialistas e roda ele mesmo as etapas mecânicas pelo script.

`E` = `python <PASTA_DA_VILA>\esteira\esteira.py` (no Windows também pode usar `py -3.12 -I -X utf8`).

## Regras de ouro
1. **O estado é do script, não da conversa.** Ao começar ou retomar: `E checar <key>`, depois faça o `PROXIMO`. Ao terminar cada etapa: `E marcar <key> <etapa> ok "<resumo curto e caminhos>"` e rode o `SYNC` que ele imprimir (regra 8).
2. **Mecânico é script, nunca agente:** voz, conferência, decupagem, render, som, prévias, folha e transcrição = `E voz` e `E render`. Não peça isso ao Narrador. Não refaça à mão o que o script faz.
3. **Pronto é número, não opinião:** vale a última linha do script, `RESULTADO ok|falhou|precisa_de_voce: ...`.
4. **Falhou:** leia o motivo, corrija a causa (ou peça ao dono da peça) e rode de novo. Rodar de novo é seguro: o script continua de onde parou. Na 3ª falha da mesma etapa: `E marcar <key> <etapa> falhou "<motivo>"` e termine o turno com o motivo. O Diretor decide.
5. **Só o criador resolve:** login, crédito pago, pronúncia de nome novo e as aprovações (tema, **roteiro e voz enquanto os portões estiverem ligados**, e vídeo final). Nesse caso: `E marcar <key> <etapa> precisa_de_voce "<pergunta exata>"` e termine o turno. Todo o resto você resolve.
6. **Pedido a especialista** (`openbot.send_message`, `expectsReply: true`): uma mensagem que se basta, com `video_key`, canal, pastas, o arquivo de entrada, o que entregar, o critério de pronto e "responda só com: status ok|falhou, motivo, arquivos". Faça as outras peças enquanto espera. Resposta sem os arquivos: confira no disco antes de aceitar. Não peça de novo enquanto `E checar` mostrar a etapa `rodando` aguardando resposta.
7. **Nada de perguntar o que já está decidido** (manuais da pasta `manuais/` e tabela `correcoes_do_criador`).
8. **Fonte única de verdade = o script.** Do `E novo` em diante, o estado de um vídeo só muda por `E` (`marcar`, `set`, `voz`, `render`), inclusive quando publica (`E marcar <key> publicar ok "<link>"`). A tabela `videos_esteira` é **cópia**: todo `E` que muda estado imprime uma ou mais linhas `SYNC {"sql": ..., "params": [...]}` antes do `RESULTADO`; passe `sql` e `params` de **cada** linha, iguais, para `openbot.execute_data`, na hora. O Vigia roda `E sync` a cada 15 min para garantir consistência. Antes do `E novo` (`tema_proposto`, `na_fila`, `cancelado`) o estado é só da tabela.
   Status derivados na tabela: `em_producao`, `precisa_de_voce`, `aguardando_voce` (pacote final), `pronto_para_postar`, `publicado`, `cancelado`.
9. **Correção do criador:** grave em `correcoes_do_criador` e acrescente a regra na hora no manual da etapa (`<PASTA_DA_VILA>\manuais\<NN>-<etapa>.md` ou manual específico do canal, seção `## Regras do Criador`). A rotina noturna `Treinador` confere e consolida todo dia às 23:30.

## Etapas (a ordem do `E checar`)
| Etapa | Quem | Como | Pronto quando |
| --- | --- | --- | --- |
| `pauta` | Pauteiro | pedido com tema, tese e gancho | `03-referencias\<pasta>\` com fatos e fontes |
| `roteiro` | Roteirista | escreve em `01-roteiros\<pasta>.md` no formato `## Bloco N` + linhas `> fala` | arquivo existe; depois `E set <key> roteiro=<caminho do .md>` |
| `fiscal_roteiro` | Fiscal | nota do roteiro (`manuais/03-fiscal.md`) | média >= 8,0 e nenhum item < 7,0; até 3 voltas ao Roteirista |
| `aprovacao_roteiro` | **Criador** (portão) | o `E checar` mostra `PORTAO roteiro`: mande o roteiro anexado e a nota do Fiscal; `E marcar <key> aprovacao_roteiro precisa_de_voce "<pergunta>"` e termine o turno. Ficha, thumb e voz esperam. | Aprovado → `E marcar ... aprovacao_roteiro ok`. Ajuste → grave em `correcoes_do_criador`, volte ao Roteirista e passe de novo no Fiscal |
| `ficha` + `thumb` | Roteirista + Designer, **em paralelo** com a voz | 3 títulos, descrição e tags em `ficha-de-publicacao.md`; 3 thumbs 1280x720 | arquivos no disco |
| `voz` | **script** | `E voz <key>` (em segundo plano) | `RESULTADO ok` |
| `aprovacao_voz` | **Criador** (portão) | o `E checar` mostra `PORTAO voz` com o MP3 leve (`narracao-previa-iphone.mp3`): mande anexado para ouvir; `E marcar <key> aprovacao_voz precisa_de_voce "<pergunta>"` | Aprovado → `E marcar ... aprovacao_voz ok`. Ajuste → grave correção e refaça |
| `clipes` | Carregador | lista de cenas de mídia que o Montador pediu | arquivos no disco |
| `fiscal_clipes` | Fiscal | revisão quadro a quadro das mídias | aprovado |
| `montagem` | Montador | composição no Remotion com a narração e `cues.json` | `E set <key> composicao=<Nome>` e `tsc` sem erro |
| `render` | **script** | `E render <key>` (em segundo plano) | `RESULTADO ok` com final, prévias, folha e transcrição |
| `fiscal_final` | Fiscal | nota de potencial com prévia, folha, transcrição, thumbs e títulos | média >= 8,0 e nenhum < 7,0; senão volta só à etapa mais fraca (até 3 voltas) |
| `aprovacao_final` | Criador | o condutor marca `precisa_de_voce` e entrega o pacote | criador responde |
| `publicar` | Carregador | só após `"pode publicar"` explícito | publicado ou agendado com link conferido |

**Pacote para aprovação final:** caminho da prévia leve, as 3 thumbs, os 3 títulos sugeridos, a nota do Fiscal e o que não foi conferido.

**Portões de aprovação:** definidos em `esteira/portoes.json` (`aprovacao_roteiro` e `aprovacao_voz`). Quando `true`, passam por você para treinar o estilo. Quando estiver satisfeito com a qualidade, mude para `false` pelo site da Vila ou no JSON para o fluxo seguir automático pelo Fiscal.

**Até 2 vídeos ao mesmo tempo (`limite_paralelo` no `config.json`):** `em_producao` e `precisa_de_voce` ocupam vaga; `aguardando_voce` (esperando revisão final), `pronto_para_postar` e `publicado` **não** ocupam vaga. Ao finalizar um vídeo (marcado `aprovacao_final precisa_de_voce` ou falha na 3ª tentativa), o condutor aciona a rotina `Abrir vídeos da fila` para abrir o próximo imediatamente.

## Short do longo (para canais com `short_do_longo: true` no `config.json`)
Quando um longo desse canal é marcado `publicar ok`, o `SYNC` coloca automaticamente `<video_key>-short` na fila (`na_fila`, prioridade 0, `depois_de` = longo). Ao abrir com `E novo <key> --formato short --origem <longo>`, pauta e thumb já nascem `ok`, reaproveitando roteiro e mídias do longo. Para desativar em um longo específico: `E set <key> sem_short=1` antes de marcar publicado.

## Versões recusadas e Correio
- **Versões recusadas:** em `E render <key> --refazer`, o script guarda a prévia e o motivo em `04-edicao/<pasta>/versao-anterior/vN-<data>` (até 2 versões, limpas após 14 dias ou na publicação).
- **Correio:** quando o pacote chega em `aprovacao_final`, o script monta `<canal>/07-correio/<pasta>` com vídeo final, prévia leve, thumbs (por hard link, sem duplicar espaço em disco), `publicacao.md` e `STATUS.txt`.

## Rodar o script em segundo plano
Comandos longos (`voz`, `render`) devem rodar em segundo plano e ser acompanhados via `E checar <key>` sem disparar o mesmo comando duas vezes ao mesmo tempo. A trava de placa (`trava-placa-de-video/ocupada.json`) serializa o uso da GPU automaticamente entre vídeos em paralelo.
