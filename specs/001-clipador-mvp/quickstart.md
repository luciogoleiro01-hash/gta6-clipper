# Quickstart / roteiro de validação — 001-clipador-mvp

Este roteiro prova que o MVP atende à spec. Rode do início ao fim antes de marcar a feature como pronta.

## 1. Instalação

```bash
uv sync
cp .env.example .env && $EDITOR .env
cp config/clipper.example.yaml config/clipper.yaml
uv run clipper db migrate
uv run clipper doctor          # tudo deve sair "ok"
```

## 2. Testes automatizados

```bash
uv run pytest tests/contract    # contratos (T020–T025)
uv run pytest tests/unit
uv run pytest tests/integration # pipeline com fixtures
uv run clipper eval tests/eval  # precisão ≥ 0.5, recall ≥ 0.7 (SC-004)
```

## 3. Validação manual por história

| # | Passo | Resultado esperado | Requisito |
|---|---|---|---|
| 1 | `clipper allowlist add twitch <canal_ao_vivo>` com um canal ao vivo em qualquer jogo e `twitch_game_name` temporariamente igual ao jogo dele | Em ≤ 60 s aparece `IngestStateChanged state=recording` e arquivos em `data/buffer/<id>/` | US1.1, FR-001, FR-003 |
| 2 | Esperar 15 min | `data/buffer/<id>/` nunca passa de ~10 min de segmentos | FR-003, NFR-003 |
| 3 | Derrubar a rede por 30 s | Log mostra `reconnecting` e depois `recording` | FR-004 |
| 4 | `clipper clip <channel_id>` | Em ≤ 90 s (GPU) aparece um clipe na fila em `http://127.0.0.1:8787` | US2.5, US3.1, NFR-002 |
| 5 | Abrir o clipe | Vertical 1080×1920, legenda queimada, crédito `@canal · Twitch` visível do início ao fim | US3.2, FR-011 |
| 6 | Abrir o mesmo clipe em outra aba | Segunda aba recebe "em revisão por outro" | US4.4 |
| 7 | `→` duas vezes | Clipe re-renderiza com início 10 s depois | US4.2 |
| 8 | `A` | Pasta em `data/exports/<data>/...` com 4 arquivos + `meta.json` válido | US5.1, FR-014 |
| 9 | Tentar `clipper export <id_de_clipe_rejeitado>` | Código de saída 1, nenhum arquivo criado | FR-013, SC-005 |
| 10 | `kill -9` no processo, subir de novo | Fila igual à de antes; gravação retoma em ≤ 2 min | NFR-005, FR-016 |
| 11 | Deixar 1 h rodando com 5 lives | Candidatos automáticos aparecem; anotar taxa de aprovação | US2, SC-002 |

## 4. Critério de pronto

- [ ] Todos os testes passam
- [ ] Os 11 passos acima ok
- [ ] `docs/runbooks/launch-day.md` revisado com os números reais do ensaio
