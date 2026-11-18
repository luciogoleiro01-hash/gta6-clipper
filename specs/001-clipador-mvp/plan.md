# Plano de implementação — 001-clipador-mvp

| Campo | Valor |
|---|---|
| **Spec** | [spec.md](spec.md) |
| **Pesquisa** | [research.md](research.md) |
| **Data** | 2026-11-17 |
| **Prazo duro** | P1 rodando em produção até **19/11/2026 07:00 BRT** |

---

## 1. Resumo

Um único processo Python assíncrono que, para cada live autorizada de GTA VI, grava um buffer em anel de segmentos de 2 s, lê o chat, calcula uma pontuação por segundo e, ao detectar um pico, corta o trecho, transcreve, renderiza a versão vertical com crédito e coloca o resultado numa fila de revisão web local. Clipes aprovados são exportados para uma pasta com metadados e, em P2, enviados ao YouTube Shorts.

## 2. Contexto técnico

| Item | Escolha |
|---|---|
| Linguagem | Python 3.12 |
| Gerenciador | `uv` |
| Concorrência | `asyncio` + `ProcessPoolExecutor` para render/transcrição |
| Ingestão | `streamlink` ≥ 7, `yt-dlp` (versão mais recente no dia), `ffmpeg` ≥ 6 |
| HTTP | `httpx` (async) |
| Chat | WebSocket (`websockets`) para Twitch IRC; `httpx` para YouTube liveChat |
| Transcrição | `faster-whisper` |
| Web | `FastAPI`, `Jinja2`, HTMX, SSE (`sse-starlette`) |
| Banco | SQLite (WAL) via `sqlite3` |
| Config | YAML + `pydantic-settings` (validação) |
| CLI | `typer` |
| Logs | `structlog` (JSON) |
| Testes | `pytest`, `pytest-asyncio`, fixtures de mídia em `tests/fixtures/` |
| Lint/format | `ruff`, `mypy --strict` nos pacotes `signals` e `storage` |
| Alvo | Linux x86_64 com GPU NVIDIA (preferido); macOS/Windows sem GPU suportados com desempenho menor |

## 3. Verificação constitucional

| Artigo | Status | Nota |
|---|---|---|
| I — Spec antes do código | ✅ | Spec aprovada antes de T010 |
| II — Humano no circuito | ✅ | `ReviewService` é o único caminho para `approved`; publicação lê só `approved` |
| III — Crédito | ✅ | Render falha (exceção) se `credit_text` vazio; teste de contrato T021 |
| IV — Termos das plataformas | ⚠️ | Adaptador `chat-downloader` do YouTube é exceção, ver §9 |
| V — Simplicidade | ✅ | 1 processo, SQLite, 3 binários externos (ffmpeg, streamlink, yt-dlp) |
| VI — Testes primeiro | ✅ | Fase 2 de tasks.md é só testes de contrato |
| VII — Observabilidade | ✅ | `structlog` + `/metrics` + decomposição do score no candidato |
| VIII — Recursos finitos | ✅ | `BufferPruner`, `ResourceGovernor` |

## 4. Arquitetura

```mermaid
flowchart TB
    subgraph proc[Processo clipper]
        direction TB
        SUP[Supervisor] --> DISC[DiscoveryService]
        DISC -->|StreamStarted / StreamEnded| SUP
        SUP --> ST1[StreamTask · canal A]
        SUP --> ST2[StreamTask · canal B]
        subgraph ST1
            ING[Ingestor<br/>streamlink→ffmpeg] --> BUF[(buffer/*.ts)]
            CHAT[ChatSource] --> SIG[SignalAggregator]
            BUF --> AUD[AudioProbe] --> SIG
            SIG --> SC[Scorer] --> CD[CandidateDetector]
        end
        CD -->|CandidateCreated| RQ[RenderQueue]
        RQ --> POOL[[ProcessPool<br/>cut · transcribe · render]]
        POOL -->|ClipRendered| REV[ReviewService]
        REV -->|ClipApproved| EXP[Exporter]
        EXP --> PUB[Publisher · P2]
        GOV[ResourceGovernor] -.-> SUP
        PR[BufferPruner] -.-> BUF
    end
    DB[(SQLite)] --- DISC & CD & REV & EXP
    WEB[FastAPI :8787] --- REV
```

### 4.1 Componentes

| Pacote | Componente | Responsabilidade | Entradas → Saídas |
|---|---|---|---|
| `discovery` | `TwitchDiscovery`, `YouTubeDiscovery`, `DiscoveryService` | Encontrar lives elegíveis e emitir eventos de início/fim | allowlist, APIs → `StreamStarted`, `StreamEnded`, `StreamSuggested` |
| `ingest` | `Ingestor`, `BufferPruner` | Subprocessos de captura, reconexão, poda | URL da live → `buffer/<stream_id>/seg_<ms>.ts` |
| `signals` | `TwitchIrcChat`, `YouTubeLiveChat`, `AudioProbe`, `ViewerTracker`, `SignalAggregator` | Produzir séries temporais de 1 s por sinal | chat, segmentos → `SignalFrame` |
| `signals` | `Scorer`, `CandidateDetector` | z-score, combinação ponderada, histerese, fusão | `SignalFrame` → `CandidateCreated` |
| `clipping` | `Cutter` | Concatenar segmentos da janela, ajustar bordas | candidato → `original.mp4` |
| `postprocess` | `Transcriber`, `VerticalRenderer`, `TitleSuggester` | Legenda, 9:16, crédito, títulos | `original.mp4` → `vertical.mp4`, `subs.srt`, `thumb.jpg` |
| `review` | `ReviewService`, `web/` | Fila, travas, decisões, UI | clipes renderizados → `ClipApproved`/`ClipRejected` |
| `publish` | `Exporter`, `YouTubePublisher` (P2), `Notifier` (P2) | Pasta de exportação, envio, avisos | clipe aprovado → `exports/...`, URL publicada |
| `storage` | `Database`, repositórios | Esquema, migrações, consultas | — |
| raiz | `Supervisor`, `ResourceGovernor`, `config`, `cli`, `events` | Ciclo de vida, limites, configuração | — |

### 4.2 Barramento de eventos interno

Fila `asyncio.Queue` por tipo, com contrato em [`contracts/events.md`](contracts/events.md). Todo evento é também gravado na tabela `event_log` (auditoria, Art. VII).

### 4.3 Linha do tempo de um clipe

```mermaid
sequenceDiagram
    participant Chat
    participant Scorer
    participant Det as CandidateDetector
    participant RQ as RenderQueue
    participant W as Worker
    participant Rev as ReviewService
    participant Op as Revisor
    Chat->>Scorer: SignalFrame (1/s)
    Scorer->>Det: score=0.71
    Note over Det: abre janela (≥0.40; era 0.55 até 18/11 — calibrado com Alanzoka e Davy Jones ao vivo)
    Scorer->>Det: score=0.33
    Note over Det: fecha janela (<0.35), pico = máx
    Det->>RQ: CandidateCreated(peak_ts)
    Note over RQ: espera post_roll + 4s<br/>(segmentos precisam existir)
    RQ->>W: cut + transcribe + render
    W->>Rev: ClipRendered
    Rev-->>Op: aparece na fila (SSE)
    Op->>Rev: aprovar (A)
    Rev->>Rev: ClipApproved → Exporter
```

### 4.4 Alinhamento de tempo

Toda série temporal usa **wall clock UTC em milissegundos**. O segmento `seg_<ms>.ts` é nomeado com o horário de recebimento do primeiro pacote; o chat usa o `tmi-sent-ts` (Twitch) ou `publishedAt` (YouTube). A latência da live (HLS) faz o vídeo do buffer chegar atrasado em relação ao chat ao vivo; compensamos com `ingest_latency_ms` medido no início (diferença entre o PDT do HLS e o relógio local, quando disponível) somado ao `chat_offset_seconds` do canal.

## 5. Estrutura de diretórios

```
src/clipper/
  __init__.py
  cli.py                 # typer: run, review, status, allowlist, denylist, eval
  config.py              # pydantic models (contracts/config.schema.json)
  events.py              # dataclasses dos eventos
  supervisor.py
  governor.py
  discovery/{twitch.py, youtube.py, service.py}
  ingest/{ingestor.py, pruner.py}
  signals/{chat_twitch.py, chat_youtube.py, audio.py, viewers.py, aggregator.py, scorer.py, detector.py, lexicon.py}
  clipping/cutter.py
  postprocess/{transcriber.py, vertical.py, titles.py, ass_style.py}
  review/{service.py, web/app.py, web/templates/*.html, web/static/review.js}
  publish/{exporter.py, youtube.py, notifier.py}
  storage/{db.py, migrations/001_init.sql, repos.py}
data/                    # (gitignored) buffer/, clips/, exports/, clipper.db
config/
  clipper.example.yaml
  lexicon/pt.yaml, en.yaml
tests/
  contract/  integration/  unit/  eval/  fixtures/
```

## 6. Configuração

Esquema completo em [`contracts/config.schema.json`](contracts/config.schema.json); exemplo comentado em [`config/clipper.example.yaml`](../../config/clipper.example.yaml). Segredos só por variável de ambiente (`.env.example`).

## 7. Desempenho e capacidade

| Recurso | Por live (720p30) | 20 lives |
|---|---|---|
| Rede de entrada | ~3 Mbps | ~60 Mbps |
| CPU ingestão (`-c copy`) | ~2–3 % de 1 núcleo | < 1 núcleo |
| Disco do buffer (10 min) | ~225 MB | ~4,5 GB |
| Render vertical (35 s, NVENC) | ~6–10 s | fila com 2 workers |
| Transcrição (35 s, large-v3-turbo GPU) | ~3–5 s | idem |

O `ResourceGovernor` mede a profundidade da fila de render a cada 10 s; se passar de `render_backlog_max` (padrão 15), eleva o limiar do detector em +0,05 por passo até a fila esvaziar, e registra isso no log e no `/status`.

## 8. Estratégia de testes

| Camada | O que cobre | Ferramenta |
|---|---|---|
| Contrato | CLI (`--help`, códigos de saída), esquema de config, esquema de `meta.json`, eventos, rotas HTTP da revisão, presença do crédito no render | pytest + jsonschema + ffprobe |
| Unidade | z-score, histerese, fusão de candidatos, léxico, alinhamento de tempo, poda | pytest |
| Integração | pipeline de ponta a ponta com um `.ts` de 3 min e um log de chat gravado, usando `FakeDiscovery` | pytest + ffmpeg real |
| Avaliação | precisão/recall do detector em lives rotuladas | `clipper eval tests/eval/` |
| Ensaio | rodar contra 3 lives reais de outros jogos em 18/11 por 2 h | manual (runbook) |

## 9. Complexity Tracking (exceções à constituição)

| Exceção | Artigo | Por que é necessária | Alternativa mais simples rejeitada porque |
|---|---|---|---|
| Chat do YouTube lido pelo `yt-dlp` (legenda `live_chat`), não pela API oficial | IV.1 | A cota padrão da YouTube Data API não sustenta leitura de chat de várias lives; 6 dos 8 streamers da vigia transmitem no YouTube | Sem chat, o detector perde ~70 % do peso no YouTube. **Decisão do operador em 17/11/2026**: ligado por padrão. Risco aceito: a leitura pode parar se o YouTube mudar a página; não afeta o canal do operador. Chat da Kick fica fora do MVP (só volume + manual). |

## 9b. Ambiente de produção (decidido em 17/11/2026)

| Máquina | Hardware | Lives simultâneas | Encoder vertical | Legenda |
|---|---|---|---|---|
| Notebook de teste | i7-7500U (4 threads), 8 GB, sem GPU dedicada | 2 | `libx264 -preset veryfast` | faster-whisper `base` CPU int8 |
| PC de produção | Xeon X99 (20 threads), 16 GB, **AMD RX 7600** | 6 | `h264_amf` (fallback x264) | faster-whisper `small` CPU int8 |

Windows 10/11. Sem CUDA (GPU AMD): a transcrição roda na CPU. O número de lives simultâneas é calculado pelo número de threads da CPU (`clipper ao-vivo --max-lives` sobrescreve). ffmpeg: `winget install Gyan.FFmpeg` no instalador, com fallback para o binário do pacote `imageio-ffmpeg`.

## 10. Riscos e mitigação

| Risco | Prob. | Impacto | Mitigação |
|---|---|---|---|
| Categoria da Twitch com nome diferente | M | A | Resolver por busca; permitir `twitch_game_id` fixo na config |
| Cota do YouTube insuficiente | A | M | R3: limitar lives, pedir aumento hoje, adaptador opcional |
| Twitch muda o player/HLS e o streamlink quebra | B | A | Fixar versão testada; `uv lock --upgrade-package streamlink` no runbook |
| Muitos falsos positivos no dia | M | M | Limiar ajustável ao vivo pela UI; governor eleva limiar com backlog |
| GPU indisponível | M | M | Fallback CPU automático (modelo `small`, `libx264 veryfast`) |
| Disco enche | B | A | Poda contínua + alerta 85 % + pausa de lives de baixa prioridade |
| Pedido de remoção de streamer | M | M | `denylist` (US7), crédito sempre visível |

## 11. Entregas por fase

| Fase | Conteúdo | Até |
|---|---|---|
| 0 | Setup, credenciais, cotas | 17/11 noite |
| 1–2 | Fundação + testes de contrato | 18/11 manhã |
| 3 | US1 + US2 + US3 + US4 + US5 (P1) | 18/11 noite |
| Ensaio | 2 h contra lives reais | 18/11 22:00 |
| Produção | Lançamento | 19/11 |
| 4 | US6, US7, US8 (P2) | 20/11 |
| 5 | Polimento, US9 coleta de dados | depois de 21/11 |
