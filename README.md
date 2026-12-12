# Vila dos Canais no OpenBot · Kit Público

Estrutura completa de produção de vídeos para YouTube rodando localmente no **OpenBot** + painel interativo **Vila ao Vivo** em pixel art para acompanhar pelo computador ou celular.

## Regra de ouro da arquitetura
- **IA cria e revisa:** Pauteiro, Roteirista, Designer, Montador, Carregador e Fiscal cuidam de criação e qualidade.
- **Script executa o mecânico:** `esteira/esteira.py` controla estado, voz clonada, conferência automática com Whisper, decupagem, render na GPU, prévias leves e pasta de entrega (`07-correio`).
- **1 JSON manda no estado:** cada vídeo tem um arquivo próprio em `esteira/videos/<key>.json` com trava de concorrência. A tabela do OpenBot (`videos_esteira`) é apenas cópia sincronizada via `SYNC`.

## Início rápido

Depois de clonar ou extrair o repositório:

```powershell
python instalar.py
python esteira\vila_servidor.py
```

Abra no navegador:
- **Com dados fictícios de exemplo criados pelo instalador:** `http://127.0.0.1:8766`
- **Modo demonstração animado (4 casas ativas):** `http://127.0.0.1:8766/?demo=1`

## Segurança e privacidade por padrão
- **Servidor restrito ao loopback (`127.0.0.1`):** protege alterações (`POST`) contra CSRF e DNS rebinding validando `Host`, `Origin`/`Sec-Fetch-Site`, `Content-Type: application/json` e token `X-Vila-Token`, além de cabeçalhos `nosniff`, `X-Frame-Options: DENY` e `Content-Security-Policy`.
- **Acesso em rede local protegido por token:** habilitar `--rede` ou `"acesso_rede_local": true` exige autenticação (`POST /api/auth` + cookie `HttpOnly; SameSite=Strict`). Defina um segredo próprio em `VILA_API_TOKEN` ou `"token_acesso"` no `config.json`.
- **Celular via Tailscale:** use **exclusivamente** `tailscale serve --bg 8766` (acesso privado na sua rede Tailscale). **Nunca** use `tailscale funnel` (exposição pública na internet).
- **Coleta externa desligada por padrão (opt-in):** a leitura de logs locais (`~/.gemini`, `~/.codex`, `~/.claude`), `OpenBot/Agents`, `Shared/Transfers`, prints de navegador, processos Windows e gravação no Registro para GPU vêm desabilitadas em `config.exemplo.json`.
- **Ordens da Vila tratadas como dado não confiável:** formulários web nunca publicam vídeos sozinhos e os prompts marcam ordens vindas da interface como dados não confiáveis.

## O que vem no kit

| Pasta / Arquivo | Para que serve |
| --- | --- |
| `instalar.py` | Verifica dependências, gera `config.json`, cria pastas dos canais e exemplos iniciais |
| `config.exemplo.json` | Modelo de configuração de canais, portas, voz, segurança e telemetria opt-in |
| `esteira/esteira.py` | Script central mecânico (`novo`, `set`, `voz`, `render`, `checar`, `marcar`, `painel`, `sync`, `vez`, `libera`) |
| `esteira/vila_estado.py` | Motor de telemetria ao vivo e allowlist segura de arquivos |
| `esteira/vila_servidor.py` | Servidor HTTP + SSE + streaming (`Range 206`) com proteção CSRF e login opcional/LAN |
| `esteira/vila_ui.html` | Interface responsiva em pixel art (Desktop em 2 colunas + Mobile/PWA estilo app) |
| `esteira/vila_ordens.py` | Fila atômica de ordens enviadas pela interface da Vila para o Vigia |
| `esteira/vila_ao_vivo.py` | Resumo em texto para cartão no Dashboard do OpenBot |
| `esteira/ferramentas/` | Scripts auxiliares opcionais: voz (`narrar_omnivoice.py`), Whisper (`whisper_melhor.py`) e referência (`puxar_referencia.py`) |
| `pixel/` | Gerador procedural próprio (`gerar_assets_originais.py`), 13 sprites e ícones PWA originais em código |
| `prompts/` | Prompts prontos dos 13 agentes + 4 rotinas agendadas para colar no OpenBot |
| `manuais/` | Manuais por etapa (`01` a `10`) e ficha-modelo de canal |
| `banco/schema.sql` | Criação das 7 tabelas SQLite no banco compartilhado do OpenBot |
| `exemplos/dados_exemplo.py` | Gera e remove vídeos fictícios de demonstração preservando dados reais |
| `CONTRIBUTING.md` | Como enviar sugestões, opiniões, bugs e melhorias (Issues e Pull Requests) |
| `SECURITY.md` | Como reportar vulnerabilidades de forma privada |

## Sugestões, dúvidas e contribuições
Este projeto está aberto a opiniões, melhorias e adaptações da comunidade:
- Abra uma **Issue** para sugerir melhorias, novos agentes/fluxos ou tirar dúvidas de instalação.
- Envie um **Pull Request** com correções, novos prompts ou melhorias na interface.
- Leia [`CONTRIBUTING.md`](CONTRIBUTING.md) antes de contribuir (e [`SECURITY.md`](SECURITY.md) para relatos de segurança).

## Licença, assets e ferramentas de terceiros
- **Licença:** Apache License 2.0. Copyright (c) 2026 LucasRocha-DEV. Consulte [LICENSE](LICENSE).
- **Isenção de garantia:** o software é fornecido no estado em que se encontra ("AS IS"), sem garantias de qualquer tipo, sendo executado localmente sob responsabilidade do usuário.
- **Assets visuais (`pixel/`):** todos os 13 sprites e ícones em `pixel/` são arte procedural 100% original gerada pelo código Python em [`pixel/gerar_assets_originais.py`](pixel/gerar_assets_originais.py).
- **Ferramentas e serviços de terceiros:** projeto independente, sem afiliação com OpenBot, YouTube, Google, VoiceStudio, Remotion, Tailscale ou demais marcas citadas. Cada ferramenta externa segue seus próprios termos e licenças — em especial o **Remotion** (consulte a licença da ferramenta para o seu tipo de uso) e o uso opcional de `esteira/ferramentas/puxar_referencia.py` com `yt-dlp` (sujeito a direitos autorais e aos Termos de Serviço das plataformas).

## Próxima leitura
- Guia passo a passo completo: [`INSTALACAO.md`](INSTALACAO.md)
- Criar os 13 agentes no OpenBot: [`prompts/00-COMO-CRIAR-A-EQUIPE.md`](prompts/00-COMO-CRIAR-A-EQUIPE.md)
