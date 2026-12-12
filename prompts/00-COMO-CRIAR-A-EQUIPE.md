# Como criar a equipe de 13 agentes no OpenBot

No OpenBot, você cria uma **seção dedicada** na barra lateral (por exemplo, `Vila dos Canais`) com os 13 agentes especializados abaixo. Depois de criar a equipe, você conversa apenas com o **Diretor** — ele coordena todos os outros.

## 1. Mapa da equipe e modelos recomendados

| Ordem | Arquivo do prompt | Nome | Título sugerido | Função | Modelo recomendado |
| --- | --- | --- | --- | --- | --- |
| 1 | `01-diretor.md` | Diretor | Gerente da Vila | Único ponto de contato; abre 1 tarefa condutora por vídeo | Forte (ex.: Sonnet / Neon / Pro) |
| 2 | `02-vigia.md` | Vigia | Vigia automático da esteira | Roda a cada 15 min: `sync`, fila, retomadas e ordens da Vila | Barato / rápido (ex.: Haiku / Flash) |
| 3 | `03-pauteiro.md` | Pauteiro | Pautas e referências | Pesquisa concorrentes, fatos e fontes verificáveis | Médio / bom em busca |
| 4 | `04-roteirista.md` | Roteirista | Roteiro, título e ficha | Escreve o roteiro em blocos, 3 títulos, descrição e tags | Forte em escrita |
| 5 | `05-fiscal.md` | Fiscal | Fiscal de qualidade | Avalia roteiro, mídias e entrega final (média >= 8,0) | Forte (modelo diferente do Roteirista) |
| 6 | `06-designer.md` | Designer | Identidade visual e thumbs | Cria 3 opções de thumbnail 1280x720 e identidade visual | Com ferramenta de imagem |
| 7 | `07-montador.md` | Montador | Editor | Monta cenas e motion graphics em código (Remotion) | Forte em código |
| 8 | `08-carregador.md` | Carregador | Navegador e carteiro | Separa mídias/clipes e envia ao YouTube Studio (só publica com ok) | Rápido / navegador |
| 9 | `09-narrador.md` | Narrador | Voz, decupagem e render | Dono da placa de vídeo (apoio quando algo foge do script) | Rápido / barato |
| 10 | `10-shorteiro.md` | Shorteiro | Shorts em série | Transforma longos ou referências em Shorts na fila | Médio |
| 11 | `11-analista.md` | Analista | Nota semanal e anti-flop | Lê YouTube Studio (somente leitura) e gera notas A–F | Rápido / leitura |
| 12 | `12-estrategista.md` | Estrategista | Estratégia e nichos | Caçador de nichos e análise de oportunidades | Forte |
| 13 | `13-construtor.md` | Construtor | Construtor da esteira | Mantém scripts, manuais e automação (não produz vídeos) | Forte em código |

## 2. Passo a passo no OpenBot

1. **Crie a seção na barra lateral:** abra o OpenBot e crie uma seção chamada `Vila dos Canais`.
2. **Crie os 13 agentes dentro dessa seção:** para cada arquivo `prompts/01-...` até `13-...`, copie:
   - **Nome**
   - **Título**
   - **Descrição**
   - **Instruções (`AGENTS.md`)** — cole na caixa de instruções do agente, trocando `<PASTA_DA_VILA>` pelo caminho real onde você extraiu o kit (por exemplo, `%USERPROFILE%\VilaCanais`).
3. **Permissão de pastas:** nas configurações de cada agente, adicione acesso à `<PASTA_DA_VILA>` (onde ficam `config.json`, `esteira/`, `manuais/` e `canais/`).
4. **Crie as tabelas no banco compartilhado do OpenBot:** abra o chat do **Diretor** e envie:
   > Leia `<PASTA_DA_VILA>\banco\schema.sql` e execute todas as instruções `CREATE TABLE IF NOT EXISTS` usando `openbot.execute_data`.
5. **Preencha os IDs dos agentes no `config.json`:** peça ao Diretor para rodar `openbot.list_agents` e preencha `agentes_ids` no `config.json`. Por privacidade, a detecção automática pela pasta `OpenBot\Agents` vem desligada por padrão (só ocorre se você ativar `"telemetria_externa": {"descobrir_agentes_openbot": true}`).
6. **Crie as rotinas agendadas:** siga os 4 arquivos em `prompts/rotinas/` (colocando as rotinas 02, 03 e 04 no **Diretor** e a rotina 01 no **Vigia**).
7. **Cartão no Dashboard (opcional):** crie um cartão no Dashboard do OpenBot que execute `python "<PASTA_DA_VILA>\esteira\vila_ao_vivo.py"` a cada 30 s — isso também mantém o servidor web da Vila sempre no ar.
