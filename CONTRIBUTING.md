# Contribuindo com a Vila dos Canais

Feedbacks, opiniões e contribuições da comunidade são bem-vindos!

## Como participar
- **Sugestões, ideias e dúvidas:** abra uma **Issue** no repositório descrevendo a melhoria desejada (novo agente, ajuste de fluxo, melhoria na interface ou dúvida de instalação).
- **Relato de bugs:** abra uma **Issue** informando sistema operacional, versão do Python, passos para reproduzir e a mensagem de erro sem incluir dados pessoais ou tokens.
- **Pull Requests (PRs):** envie melhorias de código, prompts, manuais ou documentação diretamente via Pull Request explicando o motivo da mudança e como você testou.

## Checklist antes de abrir um Pull Request
- Não inclua caminhos pessoais, tokens, chaves de API, logs reais ou arquivos `config.json`.
- Mantenha todas as travas de segurança existentes (validação de `Host`/`Origin`/`X-Vila-Token`, allowlist de caminhos com `is_relative_to`, escape na UI sem `onclick` inline e trava manual antes de publicar).
- Se alterar scripts Python, valide a sintaxe e rode testes locais em pasta isolada sem gravar dados reais no repositório.
- Caso adicione ou altere imagens em `pixel/`, use arte original própria ou atualize [`pixel/gerar_assets_originais.py`](pixel/gerar_assets_originais.py).

## Relato privado de segurança
**Não abra Issue pública para vulnerabilidades de segurança.** Veja [`SECURITY.md`](SECURITY.md) para enviar o relato em privado.
