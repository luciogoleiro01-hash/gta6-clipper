# Contrato: API HTTP da revisão

Base: `http://127.0.0.1:8787`. Se `review.token` estiver configurado, todas as rotas exigem `Authorization: Bearer <token>` ou cookie `clipper_token`. Rotas HTML usam HTMX; rotas `/api/*` retornam JSON.

| Método | Rota | Descrição | Resposta |
|---|---|---|---|
| GET | `/` | Fila (HTML) | 200 |
| GET | `/status` | Painel de saúde (HTML) | 200 |
| GET | `/events` | SSE: `clip_ready`, `clip_locked`, `clip_decided`, `status` | stream |
| GET | `/api/clips?state=pending_review&limit=50` | Lista ordenada por `score × recência` | `[{clip}]` |
| GET | `/api/clips/{id}` | Detalhe com sinais do candidato | `{clip, candidate, stream, channel}` |
| POST | `/api/clips/{id}/lock` | Pega o clipe para revisar (trava 120 s) | 200 `{lock_expires_at}` · 409 se travado por outro |
| POST | `/api/clips/{id}/approve` | `{title, hashtags[], flags[]}` | 200 · 409 se não estiver `in_review` pelo mesmo ator |
| POST | `/api/clips/{id}/reject` | `{reason?}` | 200 |
| POST | `/api/clips/{id}/trim` | `{start_delta_s, end_delta_s}` (−5..+5 cada) | 202 (re-render) |
| POST | `/api/clips/{id}/layout` | `{layout: "center"\|"stack"}` | 202 |
| POST | `/api/streams/{id}/clip-now` | Gatilho manual | 201 `{candidate_id}` |
| POST | `/api/threshold` | `{value}` | 200 |
| GET | `/media/{clip_id}/{file}` | Serve `vertical.mp4`, `original.mp4`, `thumb.jpg` | 200 |
| GET | `/metrics` | Contadores em formato texto Prometheus | 200 |

## Atalhos de teclado (UI)

| Tecla | Ação |
|---|---|
| `J` / `K` | próximo / anterior |
| `Espaço` | play/pause |
| `A` | aprovar com título sugerido nº 1 |
| `1` `2` `3` | escolher título sugerido |
| `D` | descartar |
| `←` / `→` | início −5 s / +5 s |
| `Shift+←` / `Shift+→` | fim −5 s / +5 s |
| `L` | alternar layout |
| `S` | marcar spoiler |
| `O` | alternar original/vertical |
