# Tarefas — 001-clipador-mvp

**Formato:** `T### [P] [USn] descrição — arquivo(s)`
- `[P]` = pode rodar em paralelo com outras `[P]` da mesma fase (arquivos diferentes, sem dependência).
- `[USn]` = história de usuário atendida.
- Toda tarefa vira uma issue no GitHub com o mesmo ID; todo PR cita o ID no título.
- **Regra TDD (Art. VI):** tarefas da Fase 2 devem estar feitas, e falhando, antes da Fase 3 começar.

Estimativas em horas de uma pessoa. Total P1 ≈ 30 h → precisa de 2 pessoas ou de corte de escopo para caber até 19/11 07:00.

---

## Fase 0 — Preparação (17/11, hoje)

- [ ] **T001** Criar app na Twitch Developer Console e guardar `TWITCH_CLIENT_ID`/`TWITCH_CLIENT_SECRET` — `.env` · 0,25 h
- [ ] **T002** Criar projeto no Google Cloud, habilitar YouTube Data API v3, gerar API key e cliente OAuth (para P2) — `.env` · 0,5 h
- [ ] **T003** Conferir na documentação oficial: limites da Helix, custo atual em unidades de `liveChatMessages.list`, `videos.list` e `videos.insert`; atualizar `research.md` R1/R3/R12 · 0,5 h
- [ ] **T004** Pedir aumento de cota da YouTube Data API (formulário de auditoria) · 0,5 h
- [ ] **T005** Montar allowlist inicial (canais + como cada autorização foi obtida) — `config/channels.yaml` · 2 h
- [ ] **T006** Resolver `[PRECISA ESCLARECER]` da spec §10 e aprovar spec · 0,5 h
- [ ] **T007** Provisionar máquina (GPU, disco ≥ 200 GB livres, rede ≥ 100 Mbps); instalar ffmpeg, streamlink, yt-dlp, drivers NVIDIA · 1 h

## Fase 1 — Fundação

- [ ] **T010** `pyproject.toml`, `uv.lock`, ruff, mypy, pytest, pre-commit — raiz · 0,5 h
- [ ] **T011 [P]** Modelos de config com pydantic, carga de YAML + env, validação contra `config.schema.json` — `src/clipper/config.py` · 1 h
- [ ] **T012 [P]** Banco: `migrations/001_init.sql` conforme `data-model.md`, `Database` (WAL, migrações), repositórios — `src/clipper/storage/` · 2 h
- [ ] **T013 [P]** Eventos (`events.py`) e barramento (`asyncio.Queue` + gravação em `event_log`) — `src/clipper/events.py` · 0,5 h
- [ ] **T014 [P]** Logging estruturado + contadores `/metrics` — `src/clipper/obs.py` · 0,5 h
- [ ] **T015** Esqueleto da CLI com todos os comandos de `contracts/cli.md` retornando "não implementado" (código 10) + `doctor` funcional — `src/clipper/cli.py` · 1 h
- [ ] **T016 [P]** Fixtures: gravar 3 min de uma live real (.ts em 2 s) + log de chat correspondente; anonimizar usuários — `tests/fixtures/` · 1 h

## Fase 2 — Testes de contrato (devem falhar)

- [ ] **T020 [P]** Config: exemplos válidos/inválidos contra o esquema — `tests/contract/test_config.py`
- [ ] **T021 [P]** Render: `vertical.mp4` é 1080×1920, ≤ 60 s, tem áudio, e o crédito está presente (OCR de um quadro com `tesseract` ou checagem do filtro `drawtext` no comando gerado) — `tests/contract/test_render.py`
- [ ] **T022 [P]** `meta.json` exportado valida contra `clip-meta.schema.json` — `tests/contract/test_meta.py`
- [ ] **T023 [P]** API de revisão: rotas, códigos 409 de trava, approve só a partir de `in_review` — `tests/contract/test_review_api.py`
- [ ] **T024 [P]** Invariante Art. II: `Exporter` recusa clipe não aprovado; não existe caminho de código que emita `ClipApproved` fora de `ReviewService` (teste com `grep` no AST) — `tests/contract/test_human_in_loop.py`
- [ ] **T025 [P]** CLI: códigos de saída de `contracts/cli.md` — `tests/contract/test_cli.py`

## Fase 3 — Histórias P1 (até 18/11 noite)

### US1 — Monitorar lives

- [ ] **T030 [US1]** `TwitchAuth` (client credentials, renovação automática) + `TwitchDiscovery` (resolve `game_id`, `GET /streams` em lotes de 100, detecta troca de categoria) — `discovery/twitch.py` · 2 h
- [ ] **T031 [P] [US1]** `YouTubeDiscovery` (checa `/live` via yt-dlp, confirma com `videos.list`, filtra por palavras-chave no título) — `discovery/youtube.py` · 2 h
- [ ] **T032 [US1]** `DiscoveryService`: junta as duas fontes, aplica allowlist/denylist, prioridade, `max_concurrent_streams`, emite eventos; modo discover — `discovery/service.py` · 1,5 h
- [x] **T036 [US1b]** Ranking unificado: clientes Twitch/YouTube/Kick, `clipper top` (tabela, `--json`, `--watch`, histórico em JSONL), testes com respostas gravadas — `discovery/{models,twitch,youtube,kick,ranking}.py`, `cli.py` · 3 h
- [x] **T037 [US1b]** Top Brasil no ranking (`--brasil N`), idioma estimado pelo título, dedupe entre buscas, atalho do Windows com as duas visões · 1,5 h
- [x] **T038 [US1c]** Lista de vigia: `config/vigia.yaml` (8 streamers BR conferidos), estado por plataforma (ao vivo GTA VI / outro jogo / agendada / offline / não encontrado), alerta com bipe na transição, orçamento de cota do YouTube, atalho do Windows · 3 h
### Replanejamento 17/11 (prazo real: 18/11 06:30, live do Cross)

> IDs T110–T113. Os commits `T040`/`T041` do dia 17/11 correspondem a T110/T111 (colisão de numeração corrigida).

- [x] **T110 [US1]** Fase A — `clipper ao-vivo`: vigia → grava automaticamente quem entrar em GTA VI (streamlink/yt-dlp → ffmpeg segmentos de 2 s com horário real, buffer de 10 min), tecla para clipar os últimos 35 s, `--teste URL` para ensaiar com qualquer live; ffmpeg no instalador do Windows · até 15h
- [x] **T111 [US2]** Fase B — chat da Twitch (IRC anônimo), chat do YouTube (`yt-dlp` live_chat), volume por segmento, scorer (R6) gerando candidatos automáticos · até 18h
- [x] **T112 [US3][US4]** Fase C — vertical 9:16 + crédito + legenda (faster-whisper CPU), página local de aprovação · até 21h
  - [x] T112b legenda mais fiel (whisper `small` no notebook / `medium` no PC de casa, beam 5, vocabulário de GTA/live), correção da legenda na página de aprovação (FR-019) e marca d'água `@grandtheftclipsBR` abaixo do crédito menor (FR-020)
- [ ] **T043** Ensaio 21h–23h com lives reais; roteiro de instalação no PC de produção

- [ ] **T033 [US1]** `Ingestor`: subprocesso streamlink/yt-dlp → ffmpeg segment; nomeia `seg_<ms>.ts`; reconexão com backoff exponencial (1 s → 60 s); emite `SegmentClosed` (watch do diretório com `watchfiles`) — `ingest/ingestor.py` · 3 h
- [ ] **T034 [P] [US1]** `BufferPruner` + alerta de disco — `ingest/pruner.py` · 0,5 h
- [ ] **T035 [US1]** `Supervisor`: cria/destroi `StreamTask` por evento; encerra subprocessos limpo em SIGINT/SIGTERM; retoma lives `recording` do banco ao reiniciar (NFR-005) — `supervisor.py` · 2 h

### US2 — Detectar momentos

- [ ] **T040 [P] [US2]** `TwitchIrcChat`: WS anônimo, `JOIN` em lote, parse de tags (`tmi-sent-ts`, `display-name`, `emotes`), filtro de bots e repetição — `signals/chat_twitch.py` · 1,5 h
- [ ] **T041 [P] [US2]** `YouTubeLiveChat`: `liveChatMessages.list` respeitando `pollingIntervalMillis` e orçamento de cota; adaptador `chat-downloader` atrás da flag experimental — `signals/chat_youtube.py` · 2 h
- [ ] **T042 [P] [US2]** `AudioProbe`: loudness por segmento com `ffmpeg -af ebur128=framelog=quiet` → série de 1 s — `signals/audio.py` · 1 h
- [ ] **T043 [P] [US2]** `Lexicon` (pt/en, regex compiladas, emotes) — `signals/lexicon.py`, `config/lexicon/*.yaml` · 0,5 h
- [ ] **T044 [US2]** `SignalAggregator` (bins de 1 s, alinhamento com offset) + `Scorer` (z-score com média/desvio móveis via Welford em janela, warmup) — `signals/aggregator.py`, `signals/scorer.py` · 2 h
- [ ] **T045 [US2]** `CandidateDetector` (histerese, pico, fusão por `min_gap`, eventos coletivos) + gatilho manual — `signals/detector.py` · 1,5 h
- [ ] **T046 [US2]** Testes de unidade do scorer/detector com séries sintéticas — `tests/unit/test_detector.py` · 1 h
- [ ] **T047 [US2]** `clipper eval` + rotular à mão 30–50 momentos nas fixtures — `tests/eval/` · 2 h

### US3 — Gerar o clipe

- [ ] **T050 [US3]** `Cutter`: seleciona segmentos da janela, `concat` demuxer, `-c copy` para `original.mp4`, `-ss` fino na saída — `clipping/cutter.py` · 1,5 h
- [ ] **T051 [P] [US3]** `Transcriber` (faster-whisper, escolha automática GPU/CPU, timestamps por palavra, ajuste de bordas ±2 s) — `postprocess/transcriber.py` · 1,5 h
- [ ] **T052 [US3]** `VerticalRenderer`: layouts `center`/`stack`, ASS com estilo do projeto, `drawtext` do crédito, NVENC/x264, thumb do pico — `postprocess/vertical.py`, `postprocess/ass_style.py` · 3 h
- [ ] **T053 [P] [US3]** `TitleSuggester` (template; provedor Anthropic opcional) — `postprocess/titles.py` · 0,5 h
- [ ] **T054 [US3]** `RenderQueue` + `ProcessPoolExecutor` + estados do candidato + `RenderFailed` — `clipping/queue.py` · 1 h

### US4 — Revisão

- [ ] **T060 [US4]** `ReviewService`: travas, transições de estado, TTL, re-render em trim/layout — `review/service.py` · 1,5 h
- [ ] **T061 [US4]** App FastAPI + rotas de `review-api.md` + SSE — `review/web/app.py` · 1,5 h
- [ ] **T062 [US4]** UI: fila, player vertical/original, painel de sinais, atalhos de teclado — `review/web/templates/`, `review/web/static/review.js` · 2,5 h

### US5 — Exportar

- [ ] **T070 [US5]** `Exporter`: copia arquivos, gera `meta.json` válido, registra `PUBLICATION(export_folder)` — `publish/exporter.py` · 1 h

### Integração P1

- [ ] **T080** Teste de integração ponta a ponta com fixtures (`FakeDiscovery` + `FakeIngestor` que "toca" os `.ts` em tempo real acelerado) — `tests/integration/test_pipeline.py` · 2 h
- [ ] **T081** `Dockerfile` (CUDA runtime + ffmpeg + streamlink + yt-dlp) e `docker-compose.yml` · 1 h
- [ ] **T082** **Ensaio geral:** 2 h contra 3–5 lives reais (qualquer jogo) em 18/11; anotar falsos positivos, ajustar pesos/limiar; seguir `docs/runbooks/launch-day.md` §Ensaio · 2 h

## Fase 4 — P2 (20/11)

- [ ] **T090 [P] [US6]** `YouTubePublisher` (OAuth do operador, `videos.insert`, limite diário, retry) — `publish/youtube.py`
- [ ] **T091 [P] [US6]** Twitch Create Clip ao aprovar (escopo `clips:edit`) → `official_clip_url` — `publish/twitch_clip.py`
- [ ] **T092 [P] [US5]** `Notifier` Discord/Telegram — `publish/notifier.py`
- [ ] **T093 [P] [US7]** `denylist add` completo (para gravação, purga, lista publicados) — `cli.py`, `review/service.py`
- [ ] **T094 [P] [US8]** Página `/status` + `ResourceGovernor` (backlog → limiar, pausa por disco) — `governor.py`, `review/web/`
- [ ] **T095 [P]** EventSub WebSocket para `stream.online/offline` (reduz latência da descoberta) — `discovery/twitch_eventsub.py`

## Fase 5 — Depois do lançamento

- [ ] **T100 [US9]** Exportar `REVIEW_ACTION` + sinais como dataset; experimento de regressão logística para pesos
- [ ] **T101** Detecção automática de facecam (MediaPipe) para layout `stack`
- [ ] **T102** Retrospectiva: métricas SC-001…SC-006 e ADR com lições

---

## Dependências

```mermaid
flowchart LR
    F0[Fase 0] --> T010 --> T011 & T012 & T013 & T014 & T016
    T011 & T012 & T013 --> T015 --> F2[Fase 2: T020–T025]
    F2 --> T030 & T031 & T040 & T041 & T042 & T043 & T051 & T053
    T030 & T031 --> T032 --> T035
    T033 --> T035
    T040 & T041 & T042 & T043 --> T044 --> T045 --> T046 --> T047
    T033 --> T050 --> T052 --> T054
    T051 --> T052
    T054 --> T060 --> T061 --> T062
    T060 --> T070
    T035 & T045 & T054 & T062 & T070 --> T080 --> T082
    T081 --> T082
```

## Divisão sugerida para 2 pessoas

| Pessoa A (captura e detecção) | Pessoa B (mídia e revisão) |
|---|---|
| T011, T013, T030–T035, T040–T047 | T012, T014, T016, T050–T054, T060–T062, T070 |
| ponto de encontro: T080 (integração) | T081 (Docker) |

## Plano de corte se o prazo apertar

Na ordem, cortar: T047 (eval formal → ajuste a olho no ensaio) → T031/T041 (YouTube fica só com gatilho manual) → layout `stack` em T052 → SSE em T061 (UI com refresh a cada 5 s). **Nunca cortar:** T024, T060, T070 (humano no circuito e crédito).
