# Modelo de dados — 001-clipador-mvp

Banco: SQLite (WAL). Horários em **milissegundos UTC** (`INTEGER`). IDs são ULID (`TEXT`, ordenáveis por tempo).

```mermaid
erDiagram
    CHANNEL ||--o{ STREAM : "transmite"
    STREAM ||--o{ CANDIDATE : "gera"
    CANDIDATE ||--o| CLIP : "renderiza"
    CLIP ||--o{ REVIEW_ACTION : "recebe"
    CLIP ||--o{ PUBLICATION : "publicado em"
    STREAM ||--o{ SIGNAL_SAMPLE : "amostras (opcional)"
    CANDIDATE }o--o| COLLECTIVE_EVENT : "agrupado em"
```

## CHANNEL

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | TEXT PK | `twitch:<user_id>` ou `youtube:<channel_id>` |
| `platform` | TEXT | `twitch` \| `youtube` |
| `login` | TEXT | nome de usuário / handle |
| `display_name` | TEXT | usado no crédito |
| `status` | TEXT | `allowed` \| `suggested` \| `denied` |
| `priority` | INTEGER | 0–100, maior primeiro (padrão 50) |
| `language` | TEXT | `pt`, `en`, … (escolhe léxico e Whisper) |
| `layout` | TEXT | `center` \| `stack` |
| `facecam_box` | TEXT JSON | `{x,y,w,h}` relativos (0–1), só para `stack` |
| `chat_offset_ms` | INTEGER | padrão 0 |
| `music_risk` | INTEGER bool | padrão 0 |
| `permission_note` | TEXT | como a autorização foi obtida (link, print, política pública) |
| `created_at`, `updated_at` | INTEGER | |

**Transições de `status`:** `suggested → allowed` (operador), `* → denied` (operador ou pedido de remoção). `denied` é terminal salvo ação explícita.

## STREAM

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | TEXT PK | ULID |
| `channel_id` | TEXT FK | |
| `platform_stream_id` | TEXT | id da live/vídeo na plataforma |
| `title` | TEXT | |
| `url` | TEXT | link público da live |
| `started_at` | INTEGER | início segundo a plataforma |
| `monitor_started_at` | INTEGER | início da gravação local |
| `ended_at` | INTEGER NULL | |
| `state` | TEXT | ver máquina abaixo |
| `ingest_quality` | TEXT | ex.: `720p30` |
| `ingest_latency_ms` | INTEGER | medido |
| `reconnects` | INTEGER | contador |

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> recording: ingestor ok
    recording --> reconnecting: falha
    reconnecting --> recording: ok
    reconnecting --> failed: 10 tentativas
    recording --> paused: governor
    paused --> recording: recursos ok
    recording --> ended: StreamEnded
    paused --> ended
    failed --> [*]
    ended --> [*]
```

## CANDIDATE

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | TEXT PK | ULID |
| `stream_id` | TEXT FK | |
| `peak_ts` | INTEGER | instante de score máximo |
| `window_start_ts`, `window_end_ts` | INTEGER | janela acima do limiar |
| `score` | REAL | 0–1 |
| `signals` | TEXT JSON | `{"chat_velocity": {"z": 3.1, "w": 0.35, "contrib": 0.217}, ...}` |
| `trigger` | TEXT | `auto` \| `manual` |
| `threshold_at_creation` | REAL | limiar vigente (governor pode ter alterado) |
| `collective_event_id` | TEXT NULL | |
| `state` | TEXT | `queued` → `rendering` → `rendered` \| `render_failed` |
| `created_at` | INTEGER | |

**Regra de fusão:** se existir candidato da mesma stream com `|peak_ts − novo.peak_ts| < min_gap_ms`, atualizar o existente (mantém maior score, estende janela) em vez de criar outro — somente se ainda estiver em `queued`.

## CLIP

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | TEXT PK | ULID |
| `candidate_id` | TEXT FK UNIQUE | |
| `start_ts`, `end_ts` | INTEGER | bordas finais (após ajuste) |
| `duration_ms` | INTEGER | ≤ 60 000 |
| `paths` | TEXT JSON | `{"original": "...", "vertical": "...", "srt": "...", "thumb": "..."}` |
| `transcript` | TEXT | |
| `language` | TEXT | detectado |
| `title_suggestions` | TEXT JSON | lista de 3 |
| `title` | TEXT NULL | escolhido pelo revisor |
| `hashtags` | TEXT JSON | |
| `credit_text` | TEXT NOT NULL | ex.: `@gaules · Twitch` — **não pode ser vazio** |
| `layout` | TEXT | |
| `flags` | TEXT JSON | `["spoiler", "music_risk"]` |
| `review_state` | TEXT | ver abaixo |
| `locked_by`, `lock_expires_at` | TEXT, INTEGER | trava de revisão |
| `review_started_at`, `decided_at` | INTEGER NULL | para SC-003 |
| `decided_by` | TEXT NULL | |
| `render_ms`, `transcribe_ms` | INTEGER | métricas |
| `created_at` | INTEGER | |

```mermaid
stateDiagram-v2
    [*] --> pending_review
    pending_review --> in_review: revisor abre (trava)
    in_review --> pending_review: trava expira
    in_review --> rerendering: ajustar bordas/layout
    rerendering --> in_review
    in_review --> approved
    in_review --> rejected
    pending_review --> expired: review_ttl
    approved --> exported
    exported --> published: P2
    approved --> purged: denylist
    pending_review --> purged: denylist
```

Invariante (Art. II): `exported` e `published` só são alcançáveis a partir de `approved`. Verificado por `CHECK` no repositório e por teste.

## REVIEW_ACTION

| Coluna | Tipo |
|---|---|
| `id` | INTEGER PK |
| `clip_id` | TEXT FK |
| `action` | TEXT (`open`, `approve`, `reject`, `trim`, `layout`, `title`, `flag`) |
| `payload` | TEXT JSON |
| `actor` | TEXT |
| `at` | INTEGER |

Usada para auditoria e, em P3, para treinar o detector (US9).

## PUBLICATION

| Coluna | Tipo |
|---|---|
| `id` | INTEGER PK |
| `clip_id` | TEXT FK |
| `target` | TEXT (`export_folder`, `youtube_shorts`, `twitch_clip`) |
| `state` | TEXT (`pending`, `done`, `failed`) |
| `external_url` | TEXT NULL |
| `error` | TEXT NULL |
| `attempts` | INTEGER |
| `at` | INTEGER |

## COLLECTIVE_EVENT

| Coluna | Tipo |
|---|---|
| `id` | TEXT PK |
| `minute_bucket` | INTEGER (ms truncado ao minuto) |
| `candidate_count` | INTEGER |

Criado quando ≥ 3 streams diferentes geram candidatos no mesmo minuto.

## SIGNAL_SAMPLE (opcional, `debug.persist_signals: true`)

| Coluna | Tipo |
|---|---|
| `stream_id` | TEXT |
| `ts` | INTEGER (1 por segundo) |
| `values` | TEXT JSON |
| `score` | REAL |

Útil para montar o conjunto de avaliação depois. Desligado por padrão (volume).

## EVENT_LOG

| Coluna | Tipo |
|---|---|
| `id` | INTEGER PK |
| `type` | TEXT |
| `payload` | TEXT JSON |
| `at` | INTEGER |

## Arquivos no disco

```
data/
  clipper.db
  buffer/<stream_id>/seg_<unix_ms>.ts      # podado continuamente
  clips/<clip_id>/original.mp4 vertical.mp4 subs.srt subs.ass thumb.jpg
  exports/<AAAA-MM-DD>/<login>_<HHMM>_<clip_id>/  (cópias + meta.json)
```
