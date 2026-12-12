# Rotina 03 · Treinador noturno (correções viram regra)

- **Agente dono da rotina:** `Diretor`
- **Frequência:** Diária às `23:30`

Substitua `<PASTA_DA_VILA>` antes de salvar.

## Texto da rotina

```text
Treinador da fazenda de canais (diário às 23:30). Objetivo: transformar cada correção do criador e cada falha repetida em regra escrita nos manuais e no checklist do Fiscal.

1) Com openbot.query_data, leia em correcoes_do_criador as linhas ativas das últimas 26 horas. Leia em vigia_estado a chave 'treinador:ultimo' para ignorar o que já foi processado.
2) Para cada correção nova: abra o manual da etapa em <PASTA_DA_VILA>\manuais\<NN>-<etapa>.md (ou o manual específico do canal, e 00-licoes-compartilhadas.md se canal='todos'). Se a regra já existe, não duplique. Caso contrário, adicione na seção '## Regras do Criador': '- <regra> (<data>, <video_origem>): <porquê>'. Se contrariar regra antiga, substitua a antiga e registre no relatório.
2b) Se a correção for de roteiro ou voz (inclusive nos portões aprovacao_roteiro e aprovacao_voz), adicione também uma pergunta objetiva de sim/não no manual do Fiscal (<PASTA_DA_VILA>\manuais\03-fiscal.md, seção '## Itens do Criador (reprova se...)').
3) Leia os logs recentes em <PASTA_DA_VILA>\esteira\videos\*.log (últimas 26 h). Erro que se repetiu 2+ vezes com solução conhecida vira regra no manual da etapa.
4) Atualize em vigia_estado: INSERT OR REPLACE INTO vigia_estado (chave, valor, atualizado_em) VALUES ('treinador:ultimo', datetime('now'), datetime('now')).
5) Se mudou algum manual, envie resumo em até 3 linhas curtas; senão, chame openbot.routine_no_update.
```
