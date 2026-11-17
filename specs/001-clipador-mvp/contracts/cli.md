# Contrato: CLI `clipper`

Toda saída de máquina usa `--json`. Códigos de saída: `0` ok · `1` erro de uso · `2` config inválida · `3` credencial ausente/inválida · `4` dependência externa ausente (ffmpeg/streamlink/yt-dlp) · `10` erro interno.

| Comando | Descrição | Saída `--json` |
|---|---|---|
| `clipper doctor` | Verifica binários, versões, GPU, credenciais, cota, disco | `{"checks":[{"name":"ffmpeg","ok":true,"detail":"6.1"}...]}` |
| `clipper top [-n 20] [-p twitch -p youtube -p kick] [-l pt] [--min-viewers N] [--brasil N] [--vigia config/vigia.yaml] [--vigia-youtube-every 300] [--mistas] [--watch S] [--youtube-every 900] [--history PATH] [--json]` | Ranking das lives de GTA VI por espectadores nas 3 plataformas (US1b). Plataforma com erro vira aviso; sai `3` só se **todas** estiverem sem credencial | `{"at_ms":…, "streams":[{platform, login, display_name, title, viewers, url, language, started_at_ms…}], "errors":{"youtube":"…"}, "brasil":[…], "vigia":[{nome, permissao_clipar, canais:[{platform, channel, state, is_gta6, viewers, url, scheduled_ms…}]}], "alertas":["…"]}` |
| `clipper run [--config PATH] [--no-web]` | Sobe o pipeline completo (e a UI, salvo `--no-web`) | logs JSON em stdout |
| `clipper review [--host 127.0.0.1] [--port 8787]` | Sobe só a UI de revisão (contra o mesmo banco) | — |
| `clipper status` | Resumo do estado | `{"streams":[...],"queue":{"pending":n},"disk":{...}}` |
| `clipper allowlist add <plataforma> <login> [--priority N] [--layout center\|stack] [--note TEXTO]` | Autoriza canal | `{"channel_id":"twitch:123"}` |
| `clipper allowlist rm <channel_id>` | Remove da allowlist (vira `suggested`) | |
| `clipper allowlist ls` | Lista | `[{...}]` |
| `clipper denylist add <channel_id> [--reason TEXTO]` | Bloqueia, para gravação, purga não publicados | `{"purged_clips":n,"published_to_remove":[url...]}` |
| `clipper suggest ls` | Lives sugeridas pelo modo discover | |
| `clipper clip <channel_id>` | Gatilho manual ("clipar agora") | `{"candidate_id":"..."}` |
| `clipper threshold set <valor>` | Ajusta limiar ao vivo (0–1) | |
| `clipper eval <dir>` | Roda avaliação do detector | `{"precision":0.61,"recall":0.74,"f1":0.67}` |
| `clipper export <clip_id>` | Reexporta um clipe aprovado | |
| `clipper db migrate` | Aplica migrações | |

**Invariantes testadas**
- `clipper export` em clipe não aprovado sai com código `1` e não cria arquivos.
- `clipper run` sem `TWITCH_CLIENT_ID` sai com código `3` se houver canal Twitch na allowlist.
- `clipper doctor` sai `4` se faltar ffmpeg.
