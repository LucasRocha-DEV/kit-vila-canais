# Política de Segurança

## Modelo de uso esperado
A **Vila dos Canais** foi projetada para rodar **localmente** (`127.0.0.1`) ou em rede privada autenticada (LAN com token obrigatório via `--rede` + `VILA_API_TOKEN`, ou acesso privado entre seus próprios dispositivos via `tailscale serve`).

**Nunca** exponha o servidor diretamente na internet pública (por exemplo, via redirecionamento de portas no roteador ou `tailscale funnel`).

## Como reportar uma vulnerabilidade
Se você encontrar uma falha de segurança neste kit:
1. **Não publique detalhes em Issues públicas, comentários ou fóruns.**
2. Use o recurso nativo de **relato privado de vulnerabilidades do repositório no GitHub** (*Security → Advisories → Report a vulnerability*, quando habilitado pelo mantenedor).
3. Descreva o arquivo ou rota afetada, o impacto esperado e os passos mínimos para validação defensiva.
