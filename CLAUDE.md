# Instruções para o Claude Code

- Este projeto segue Spec-Driven Development. Leia `.specify/memory/constitution.md` antes de propor mudanças.
- Feature ativa: `specs/002-qualidade-opus/` (sobre o MVP em `specs/001-clipador-mvp/`). Tarefas em `tasks.md`; implemente uma tarefa `T###` por vez, teste primeiro.
- Use a skill `spec-workflow` para spec/plano/tarefas, `clip-review` para calibrar o detector, `launch-day-ops` na operação ao vivo.
- Nunca crie caminho de código que exporte ou publique clipe sem aprovação humana (Art. II), nem render sem crédito ao streamer (Art. III).
- Comandos: `uv sync --group dev`, `uv run ruff check src tests`, `uv run pytest`, `uv run clipper doctor`.
- Código em inglês; docs, UI e mensagens ao operador em pt-BR. Tempo interno sempre em ms UTC.
