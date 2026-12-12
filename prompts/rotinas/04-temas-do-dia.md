# Rotina 04 · Temas do dia (abastece a fila)

- **Agente dono da rotina:** `Diretor`
- **Frequência:** Diária às `09:00` (opcional — ative quando quiser geração automática de ideias)

Substitua `<PASTA_DA_VILA>` e `<ID_DO_PAUTEIRO>` antes de salvar.

## Texto da rotina

```text
Rotina diária que mantém os canais ativos abastecidos com ideias recentes de alto potencial.

1) Com openbot.query_data, conte em videos_esteira, por canal, quantas linhas existem com status IN ('na_fila', 'tema_proposto'). Se um canal já tiver 3 ou mais itens na fila/propostos, pule esse canal.
2) Para cada canal que precisa de temas, peça ao Pauteiro (<ID_DO_PAUTEIRO>) via openbot.send_message (expectsReply: true):
   'Proponha 5 temas novos para vídeo longo no canal <canal>. Base obrigatória: vídeos recentes do nicho com desempenho muito acima da média de inscritos. Leia <PASTA_DA_VILA>\manuais\01-pauta.md e consulte os últimos 3 vídeos do canal para não repetir assunto. Devolva para cada tema: título provisório, tese em 1 linha, gancho, link da referência e nota de potencial (0 a 10).'
3) Ao receber a resposta, salve os 5 temas em videos_esteira com status='tema_proposto', prioridade=(10 - nota_potencial), e envie ao criador com opções claras para aprovar.
```
