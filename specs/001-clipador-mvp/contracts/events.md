# Contrato: eventos internos

Todos os eventos são `dataclass(frozen=True)` em `clipper.events`, carregam `at: int` (ms UTC) e são gravados em `event_log`.

| Evento | Produtor | Consumidores | Campos |
|---|---|---|---|
| `StreamSuggested` | DiscoveryService | UI | `platform, login, title, viewers, url` |
| `StreamStarted` | DiscoveryService | Supervisor | `stream_id, channel_id, platform, url, title, started_at` |
| `StreamEnded` | DiscoveryService / Ingestor | Supervisor | `stream_id, reason: "offline"\|"category_changed"\|"denied"\|"failed"` |
| `IngestStateChanged` | Ingestor | Supervisor, /status | `stream_id, state, reconnects, detail` |
| `SegmentClosed` | Ingestor | AudioProbe, Pruner | `stream_id, path, start_ts, duration_ms` |
| `SignalFrame` | SignalAggregator | Scorer | `stream_id, ts, values: dict[str, float]` |
| `ScoreTick` | Scorer | CandidateDetector, /status | `stream_id, ts, score, z: dict[str, float]` |
| `CandidateCreated` | CandidateDetector / CLI manual | RenderQueue | `candidate_id, stream_id, peak_ts, window_start_ts, window_end_ts, score, signals, trigger` |
| `ClipRendered` | Worker | ReviewService | `clip_id, candidate_id, paths, render_ms, transcribe_ms` |
| `RenderFailed` | Worker | /status | `candidate_id, stage: "cut"\|"transcribe"\|"render", error` |
| `ClipApproved` | ReviewService | Exporter | `clip_id, actor, title, hashtags, flags` |
| `ClipRejected` | ReviewService | — | `clip_id, actor, reason?` |
| `ClipExported` | Exporter | Publisher, Notifier | `clip_id, export_dir` |
| `ClipPublished` | Publisher | /status | `clip_id, target, external_url` |
| `ThresholdChanged` | Governor / CLI / UI | Detector | `old, new, source: "governor"\|"operator"` |
| `ChannelDenied` | CLI / UI | Supervisor, ReviewService | `channel_id, reason` |

**Garantias**
- `ClipApproved` só é emitido por `ReviewService.approve()`.
- `Exporter` ignora (e registra erro) qualquer `clip_id` cujo `review_state` no banco não seja `approved`.
- `CandidateCreated` só é processado pela RenderQueue quando `now ≥ window_end_ts + post_roll_ms + 4000` (segmentos existem).
