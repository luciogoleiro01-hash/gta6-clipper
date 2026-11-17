# Fluxo de Spec-Driven Development (SDD)

Este repositório segue SDD no estilo do [GitHub Spec Kit](https://github.com/github/spec-kit): a especificação é a fonte da verdade e o código é derivado dela.

## Fases

| Fase | Artefato | Quem aprova | Comando Spec Kit equivalente |
|---|---|---|---|
| 0. Princípios | `.specify/memory/constitution.md` | dono do projeto | `/speckit.constitution` |
| 1. Especificar | `specs/NNN-nome/spec.md` | dono do produto | `/speckit.specify` |
| 2. Esclarecer | resolve `[PRECISA ESCLARECER]` na spec | dono do produto | `/speckit.clarify` |
| 3. Planejar | `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md` | dev líder | `/speckit.plan` |
| 4. Tarefas | `tasks.md` | dev líder | `/speckit.tasks` |
| 5. Analisar | consistência spec ↔ plano ↔ tarefas | revisor | `/speckit.analyze` |
| 6. Implementar | código + testes, uma tarefa por PR | revisor de código | `/speckit.implement` |
| 7. Validar | roteiro do `quickstart.md` | dono do produto | — |

## Regras práticas

1. **Nova feature** = nova pasta `specs/NNN-nome/` e nova branch `NNN-nome`.
2. **Mudança de comportamento** em feature existente = PR que altera primeiro a `spec.md` (e o que mais ela afetar), depois o código.
3. **Bug** = se a spec estava certa, só código + teste de regressão; se a spec estava errada ou omissa, corrigir a spec no mesmo PR.
4. **Decisão técnica relevante** (nova dependência, troca de biblioteca, mudança de arquitetura) = ADR em `docs/adr/`.
5. Cada tarefa `T###` vira uma issue (template "Tarefa"); o PR fecha a issue (`Closes #N`) e cita o `T###` no título.

## Usando com o Claude Code

O repositório traz skills em `.claude/skills/`:

| Skill | Para quê |
|---|---|
| `spec-workflow` | Guiar a criação/alteração de spec, plano e tarefas seguindo a constituição |
| `clip-review` | Ajudar a calibrar o detector a partir de clipes aprovados/rejeitados |
| `launch-day-ops` | Checklist e diagnóstico durante a operação ao vivo |

Para usar o Spec Kit oficial junto:

```bash
uvx --from git+https://github.com/github/spec-kit.git specify init --here --ai claude
```

O `specify init` cria os comandos `/speckit.*`; a constituição e as specs já existentes neste repositório continuam valendo.

## Rastreabilidade

```
US (spec) → FR/NFR (spec) → componente (plan) → contrato (contracts/) → teste (tests/contract) → T### (tasks) → PR
```

Toda linha da tabela de requisitos deve ser alcançável por esse caminho. O `/speckit.analyze` (ou a skill `spec-workflow`) aponta requisitos sem tarefa e tarefas sem requisito.
