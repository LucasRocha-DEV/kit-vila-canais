# Rotina 02 · Abrir vídeos da fila (sob demanda / reserva)

- **Agente dono da rotina:** `Diretor`
- **Modo:** Pausada de propósito (chamada via `openbot.test_routine` pelo Vigia ou quando um vídeo termina; economiza cota).

Substitua `<PASTA_DA_VILA>` e `<ID_DESTA_ROTINA>` antes de salvar.

## Texto da rotina

```text
Rotina da fila da Vila (esteira v4). Regra: até 2 vídeos em produção ao mesmo tempo (a trava de placa serializa voz e render sozinha); quando um termina, o próximo começa na hora.
Leia antes <PASTA_DA_VILA>\esteira\PRODUCAO.md.
E = python -X utf8 "<PASTA_DA_VILA>\esteira\esteira.py"

1) Rode 'E sync' e execute cada linha SYNC em openbot.execute_data. Depois conte em videos_esteira as linhas com status IN ('em_producao','precisa_de_voce'). Vagas = 2 menos essa contagem. Se vagas <= 0, chame openbot.routine_no_update e pare. ('aguardando_voce', 'pronto_para_postar' e 'publicado' não ocupam vaga.)
2) Pegue até <vagas> linhas 'na_fila' ordenadas por prioridade (menor primeiro) e criado_em, pulando as que têm 'depois_de' apontando para vídeo ainda não finalizado. Se não houver linha elegível, chame openbot.routine_no_update e pare.
3) Para cada vídeo escolhido, nesta ordem:
   (a) Shell: E novo <video_key> --canal <canal_id> --pasta NN-<tema-curto> [--formato short --origem <depois_de>]. Rode cada linha SYNC impressa via openbot.execute_data.
   (b) openbot.start_task com título 'Vídeo <video_key>' e brief completo: video_key, canal, formato, tema, tese/gancho, pasta criada em (a), e instrução: 'Você é o condutor deste vídeo: siga <PASTA_DA_VILA>\esteira\PRODUCAO.md. Comece sempre com E checar <video_key>. Execute toda linha SYNC com openbot.execute_data. Quando o vídeo chegar ao pacote final (aprovacao_final precisa_de_voce) ou falhar na 3ª tentativa, chame openbot.test_routine com routineId <ID_DESTA_ROTINA> para abrir o próximo da fila.'
   (c) Shell: E set <video_key> tarefa=<taskId devolvido pelo start_task>. Rode cada SYNC impresso.
4) Responda uma linha por vídeo aberto ('Começou: <tema> (<canal>)'). Nunca publique nada nesta rotina.
```
