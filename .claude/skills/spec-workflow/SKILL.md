---
name: spec-workflow
description: Use ao criar ou alterar specs, planos ou tarefas do GTA6 Clipper, ou antes de implementar uma tarefa T###, para seguir o fluxo SDD e a constituição do repositório.
---

# Fluxo SDD do GTA6 Clipper

Antes de qualquer coisa, leia `.specify/memory/constitution.md`.

## Nova feature
1. Crie `specs/NNN-nome/` (próximo número livre) e a branch `NNN-nome`.
2. Escreva `spec.md` copiando a estrutura de `specs/001-clipador-mvp/spec.md`: contexto, personas, histórias com Dado/Quando/Então e prioridade, FR/NFR numerados, casos de borda, critérios de sucesso mensuráveis, fora de escopo, `[PRECISA ESCLARECER]`.
3. A spec não cita bibliotecas, linguagens nem arquivos. Se citar, mova para o plano.
4. Pare e peça ao usuário para resolver os `[PRECISA ESCLARECER]`.

## Plano
1. `research.md`: cada decisão com Decisão · Motivo · Alternativas · Riscos.
2. `plan.md`: contexto técnico, **Verificação constitucional** (tabela com todos os artigos), componentes, diagramas mermaid, testes, Complexity Tracking para exceções.
3. `data-model.md`, `contracts/`, `quickstart.md`.
4. Decisão técnica nova e relevante → ADR em `docs/adr/` a partir de `0000-template.md`.

## Tarefas
1. `tasks.md` com IDs `T###`, `[P]` para paralelizáveis, `[USn]`, arquivos e estimativa.
2. Fase de testes de contrato antes da implementação.
3. Grafo de dependências em mermaid e plano de corte.

## Análise de consistência (rode antes de implementar)
- Todo FR/NFR tem pelo menos uma tarefa?
- Toda tarefa aponta para uma US ou requisito?
- Todo contrato tem teste de contrato?
- Algum caminho de código pode exportar/publicar sem aprovação? (Art. II — bloqueante)
- O render garante crédito? (Art. III — bloqueante)
Relate lacunas em tabela: item · problema · sugestão.

## Implementar uma tarefa
1. Leia a linha da tarefa, a US e o contrato relacionados.
2. Escreva/rode o teste e confirme que falha.
3. Implemente o mínimo para passar.
4. Commit `T###: ...`; PR com o template.
