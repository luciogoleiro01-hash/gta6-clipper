# ADR 0001 — Processo único com SQLite no MVP

- **Status:** aceito
- **Data:** 2026-11-17
- **Contexto da spec:** `specs/001-clipador-mvp/`

## Contexto
O MVP precisa estar em produção em menos de 48 h e rodar 48 h seguidas sem intervenção. A carga esperada (≤ 20 lives, algumas centenas de candidatos por dia) cabe em uma máquina.

## Decisão
Um processo Python `asyncio`, com render/transcrição num `ProcessPoolExecutor`, e estado em SQLite (WAL).

## Alternativas consideradas
| Opção | Prós | Contras |
|---|---|---|
| Microsserviços + Redis + Postgres | Escala horizontal | Dias de setup, mais pontos de falha, operação mais difícil no dia |
| Celery + Redis | Fila madura | Dependência extra sem necessidade medida |
| Processo único + SQLite | Setup em minutos, um log, um deploy | Limite de ~25 lives por máquina |

## Consequências
Simples de operar e depurar. Para escalar, o caminho está descrito em `docs/architecture.md` e exigirá novo ADR.
