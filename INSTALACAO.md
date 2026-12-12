# Guia de Instalação Passo a Passo · Vila dos Canais

Siga estes passos em ordem para montar a sua Vila de Canais no OpenBot e abrir a Vila ao Vivo no computador e no celular.

---

## Pré-requisitos

### Obrigatórios para começar (esteira + Vila ao Vivo)
- **OpenBot** instalado no computador.
- **Python 3.10 ou superior** (no Windows, `python` ou `py -3.12` no terminal).

### Opcionais (necessários apenas quando ativar voz local, render em vídeo e acesso remoto)
- **FFmpeg + FFprobe** no PATH (para decupagem, normalização LUFS e prévias leves).
- **Node.js + projeto Remotion** (para montar cenas programadas em React/TypeScript e rodar `esteira.py render`).
- **VoiceStudio (OmniVoice)** + **GPU NVIDIA** (para geração de voz clonada local e aceleração).
- **Tailscale** (para abrir a Vila como aplicativo privado no celular sem abrir portas no roteador).

---

## Passo 1 · Instalar o OpenBot e baixar ou extrair o kit

1. Baixe e instale o **OpenBot** e entre na sua conta ou provedor de modelos preferido.
2. Clone este repositório (ou extraia o pacote baixado) em uma pasta simples, por exemplo `%USERPROFILE%\VilaCanais`:

```powershell
mkdir "$env:USERPROFILE\VilaCanais" -Force
cd "$env:USERPROFILE\VilaCanais"
git clone <URL_DO_REPOSITORIO> vila-canais
cd vila-canais
```

*(No macOS/Linux, use `mkdir -p ~/VilaCanais && cd ~/VilaCanais && git clone <URL_DO_REPOSITORIO> vila-canais && cd vila-canais`.)*

---

## Passo 2 · Rodar o instalador automático

Execute o instalador na raiz do kit:

```powershell
python instalar.py
```

O que esse comando faz automaticamente:
1. Confere sua versão do Python e mostra quais ferramentas opcionais (`ffmpeg`, `node`, `yt-dlp`, `nvidia-smi`, `tailscale`, `VoiceStudio`) já estão instaladas.
2. Cria o arquivo `config.json` a partir de `config.exemplo.json`.
3. Cria as pastas dos 4 canais de exemplo com todas as subpastas (`01-roteiros` até `07-correio`).
4. Cria 4 vídeos fictícios de demonstração para você testar todas as telas da Vila imediatamente.

---

## Passo 3 · Abrir a Vila ao Vivo no navegador

Suba o servidor local da Vila:

```powershell
python esteira\vila_servidor.py
```

Você verá a mensagem:
```text
Vila ao vivo: http://127.0.0.1:8766
```

Abra **`http://127.0.0.1:8766`** no navegador.
- Para ver todas as 4 casas animadas com atividade simultânea logo no primeiro teste, abra **`http://127.0.0.1:8766/?demo=1`** (ou rode `python esteira\vila_servidor.py --demo`).
- Na aba **Pendências / Aprovar**, clique no vídeo de exemplo para testar a leitura de roteiro, o boletim do Fiscal, as miniaturas e os botões de aprovação e controle de portões.

---

## Passo 4 · Criar a equipe de 13 agentes no OpenBot

Com o site funcionando, configure a equipe seguindo o guia [`prompts/00-COMO-CRIAR-A-EQUIPE.md`](prompts/00-COMO-CRIAR-A-EQUIPE.md):

1. No OpenBot, crie uma seção na barra lateral chamada **`Vila dos Canais`**.
2. Crie cada um dos **13 agentes** usando os arquivos `prompts/01-diretor.md` até `prompts/13-construtor.md` (cole Nome, Título, Descrição e Instruções substituindo `<PASTA_DA_VILA>` pelo caminho real da sua pasta, ex.: `%USERPROFILE%\VilaCanais\vila-canais`).
3. Nas configurações de pastas de cada agente, adicione acesso à pasta `<PASTA_DA_VILA>`.
4. **Crie as tabelas no banco compartilhado:** abra o chat do **Diretor** e peça:
   > Leia `<PASTA_DA_VILA>\banco\schema.sql` e execute todas as instruções com `openbot.execute_data`.
5. **Crie as 4 rotinas agendadas** usando os textos prontos de `prompts/rotinas/`:
   - No **Vigia**: `01-vigia-15min.md` (intervalo de 15 minutos, usando modelo barato/rápido).
   - No **Diretor**: `02-abrir-videos-fila.md` (pausada, acionada pelo Vigia ou pelo fim de cada vídeo), `03-treinador-noturno.md` (diária 23:30) e `04-temas-do-dia.md` (diária 09:00, opcional).

---

## Passo 5 · Configurar seus canais reais e limpar os exemplos

1. Quando quiser limpar os 4 vídeos fictícios de demonstração (sem apagar nenhum trabalho real, fila real ou ordens reais):

```powershell
python instalar.py --limpar-exemplos
```

2. Abra o arquivo `config.json` e personalize a lista `canais` com os seus canais (id, nome, nome da casa, cor em hex, nome da pasta e se o canal gera Short automático para cada longo publicado).
3. Rode `python instalar.py --sem-exemplos` novamente para criar as pastas dos seus novos canais.
4. Para registrar um vídeo manualmente pela linha de comando (ou deixe o Diretor fazer isso via rotina):

```powershell
python esteira\esteira.py novo canal_tech-2026-01-meu-video --canal canal_tech --pasta NN-meu-video
python esteira\esteira.py checar canal_tech-2026-01-meu-video
python esteira\esteira.py painel
```

---

## Passo 6 · (Opcional) Ativar voz local, Whisper e Remotion

1. Para rodar `esteira.py voz <key>` localmente:
   - Instale o **VoiceStudio** com o motor **OmniVoice** e o **FFmpeg** no PATH.
   - Crie um ambiente virtual Python (`venv`) e instale as bibliotecas de áudio/transcrição:
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     python -m pip install -r requirements-midia.txt
     ```
   - Descubra o ID da sua voz clonada no VoiceStudio (`voicestudio.exe voices`) e preencha `"voice_id"` dentro de `"voz"` no arquivo `config.json`.
2. Para rodar `esteira.py render <key>`:
   - Crie ou aponte um projeto **Remotion** em `"pasta_remotion"` no `config.json` (por padrão `./remotion`), contendo `package.json`, `tsconfig.json` e `src/Root.tsx`.
   - Atenção às condições de licenciamento do Remotion para equipes ou empresas (veja seção de terceiros abaixo).

---

## Passo 7 · (Opcional) Abrir a Vila como app privado no celular com Tailscale

1. Instale e faça login no **Tailscale** no computador e no celular com a mesma conta.
2. Recomendado: defina um token fixo em `VILA_API_TOKEN` ou em `"token_acesso"` no `config.json` para exigir login ao abrir pelo celular.
3. No computador, com `vila_servidor.py` rodando na porta `8766`, publique um endereço HTTPS privado apenas para os seus dispositivos:

```powershell
tailscale serve --bg 8766
```

> **AVISO CRÍTICO:** **NUNCA** use `tailscale funnel` para a Vila dos Canais. O comando `funnel` expõe o painel na internet pública; use somente `tailscale serve`, que restringe o acesso aos aparelhos autenticados na sua rede privada (tailnet).

4. O Tailscale vai exibir uma URL privada do tipo `https://seu-pc.tailXXXX.ts.net/`.
5. No Safari do iPhone, abra essa URL, toque no botão **Compartilhar** e escolha **Adicionar à Tela de Início** — a Vila já vem com ícone em pixel art e modo tela cheia (`manifest.webmanifest`).

---

## Segurança, privacidade e configurações opcionais

Por padrão, o kit sobe com o menor privilégio possível:
- **Loopback e proteção contra CSRF / DNS rebinding:** o servidor escuta apenas em `127.0.0.1`, valida cabeçalhos `Host`, `Origin`/`Sec-Fetch-Site`, `Content-Type: application/json` e exige token `X-Vila-Token` em toda escrita (`POST`).
- **Acesso na rede local (`--rede` ou `"acesso_rede_local": true`):** quando o servidor escuta em `0.0.0.0`, a autenticação é **obrigatória** (`POST /api/auth` com cookie `HttpOnly; SameSite=Strict`). Use um token próprio via variável `VILA_API_TOKEN` ou `"token_acesso"` no `config.json` (se deixar vazio em modo `--rede`, o servidor gera um token aleatório por sessão e imprime apenas no terminal local).
- **`hosts_permitidos`:** lista opcional no `config.json` caso acesse por outro nome DNS/host local além de `127.0.0.1`, `localhost`, `[::1]`, IPs privados da LAN ou `*.ts.net`.
- **Telemetria externa opt-in (`telemetria_externa` no `config.json`):** por padrão, **todas** as leituras fora da pasta do kit vêm **desligadas (`false`)**:
  - `descobrir_agentes_openbot` (`false`): leitura de `AGENTS.md`/`CLAUDE.md` em `~/OpenBot/Agents`.
  - `ler_logs_provedores_locais` (`false`): leitura de históricos em `~/.gemini/antigravity-acp`, `~/.codex/sessions` e `~/.claude/projects`.
  - `ler_transfers_openbot` (`false`): leitura de `~/OpenBot/Shared/Transfers`.
  - `ler_screenshots_navegador` (`false`): leitura de `Agents/*/browser-screenshots`.
  - `inspecionar_processos_windows` (`false`): consulta PowerShell a `Win32_Process`.
  - `consultar_gpu_nvidia` (`true`): consulta local ao `nvidia-smi`.
  - Também é possível bloquear toda varredura externa via variável de ambiente `VILA_SEM_SCAN_HOME=1`.
- **Preferência de GPU no Registro do Windows (`"ajustar_preferencia_gpu_windows": false`):** desativada por padrão; só grava `GpuPreference=2;` em `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` se você habilitar explicitamente no `config.json`.
- **Licenças de terceiros e script `puxar_referencia.py`:**
  - **Remotion** possui licença comercial própria para empresas/times acima de 3 pessoas — confira os termos oficiais antes de usar comercialmente.
  - **`esteira/ferramentas/puxar_referencia.py`** (que chama `yt-dlp`) é opcional: use somente para estudo pessoal de referências públicas autorizadas, respeitando direitos autorais e os Termos de Serviço da plataforma de origem.

---

## Se alguma etapa travar (Diagnóstico rápido)

| Sintoma | Onde olhar e como resolver |
| --- | --- |
| **`python` não é reconhecido no terminal** | No Windows, tente `py -3.12 instalar.py` ou reinstale o Python marcando *"Add Python to PATH"*. |
| **Porta `8766` já está em uso** | Rode em outra porta (`python esteira\vila_servidor.py --porta 8770`) ou mude `"porta_servidor"` no `config.json`. |
| **Site abre vazio ou com agentes sempre "Livre"** | Preencha os IDs reais em `agentes_ids` no `config.json` (ou habilite `"descobrir_agentes_openbot": true` em `telemetria_externa`). Rode `python esteira\vila_estado.py` para ver o diagnóstico. |
| **Tela pede token ao abrir no celular ou LAN** | Informe o token configurado em `VILA_API_TOKEN` / `"token_acesso"` (ou o token temporário impresso no terminal quando iniciou com `--rede`). |
| **`esteira.py voz` diz que falta `VoiceStudio` ou `voice_id`** | Confira se o VoiceStudio está instalado e aberto, e troque `"SEU_ID_DE_VOZ_NO_VOICESTUDIO"` em `config.json` pelo ID retornado por `voicestudio.exe voices`. |
| **`esteira.py render` falha por falta de Remotion ou `npx`** | Instale Node.js e configure `"pasta_remotion"` no `config.json` apontando para uma pasta com projeto Remotion válido (`npx remotion render`). |
| **Render lento na CPU / placa Intel em notebook com 2 GPUs** | Habilite `"ajustar_preferencia_gpu_windows": true` no `config.json` (para gravar `GpuPreference=2` no Registro do Windows para o `chrome-headless-shell.exe`) e reinicie renders em aberto. |
| **Vídeo preso em alguma etapa na esteira** | Rode `python esteira\esteira.py painel` para ver a coluna `ACAO` e `python esteira\esteira.py checar <video_key>` para ver o `PROXIMO` passo exato. |
| **iPhone não abre a URL do Tailscale** | Confirme que `vila_servidor.py` está rodando no computador, que o Tailscale está ligado nos dois aparelhos e rode `tailscale serve status`. |
