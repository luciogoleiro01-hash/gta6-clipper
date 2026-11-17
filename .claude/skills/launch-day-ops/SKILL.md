---
name: launch-day-ops
description: Use durante a operação ao vivo do GTA6 Clipper (ensaio, lançamento de GTA VI) para checklist, diagnóstico de falhas e ações rápidas.
---

# Operação ao vivo

Fonte da verdade: `docs/runbooks/launch-day.md`. Siga a seção correspondente ao momento (Ensaio, T−2 h, T0, Operação contínua).

## Diagnóstico rápido
1. `uv run clipper status --json` e `curl -s 127.0.0.1:8787/metrics`.
2. Procure nos logs JSON por `level=error` agrupando por `event` e `stream_id`:
   `jq -r 'select(.level=="error") | [.event,.stream_id] | @tsv' logs/*.jsonl | sort | uniq -c | sort -rn | head`
3. Cruze o sintoma com a tabela "Operação contínua" do runbook e aplique a ação indicada.

## Regras
- Não exponha a porta 8787 na internet; acesso remoto só por túnel SSH.
- Pedido de remoção de streamer tem prioridade máxima: `clipper denylist add`.
- Antes de reiniciar o processo, confirme que não há render em andamento que valha esperar (fila no `/status`).
