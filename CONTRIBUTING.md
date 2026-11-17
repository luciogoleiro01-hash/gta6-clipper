# Contribuindo

1. Leia a [constituição](.specify/memory/constitution.md) e o [fluxo SDD](docs/sdd-workflow.md).
2. Pegue uma issue de tarefa (`T###`). Se não existir, a mudança provavelmente precisa começar pela spec.
3. Branch: `t030-twitch-discovery`.
4. Escreva o teste primeiro; confirme que falha.
5. Implemente; `uv run ruff check && uv run pytest`.
6. PR com título `T030 — Descoberta de lives na Twitch` e o checklist do template.

## Convenções

- Código e identificadores em inglês; docs, logs para o operador e UI em pt-BR.
- Commits: `T030: resolve game_id por nome` (cite a tarefa).
- Horários sempre em ms UTC internamente.
- Nada de segredo em arquivo versionado.
