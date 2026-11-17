# Pesquisa técnica — 001-clipador-mvp

Cada item segue o formato **Decisão · Motivo · Alternativas consideradas · Riscos**. Números de cota e limites de API mudam; os valores abaixo foram levantados em 17/11/2026 e devem ser conferidos na documentação oficial antes do lançamento (tarefa T003).

---

## R1 — Descoberta de lives na Twitch

**Decisão:** polling a cada 20 s de `GET /helix/streams?game_id=<GTA VI>&user_login=...` (até 100 logins por chamada) com **App Access Token** (client credentials). EventSub `stream.online`/`stream.offline` via WebSocket entra como otimização em P2.

**Motivo:** Polling é simples, não precisa de endpoint público e cabe com folga no limite padrão da Helix (≈ 800 pontos/minuto por token). Com 100 canais, são 1 chamada a cada 20 s = 3 pontos/minuto. EventSub por webhook exigiria URL pública com HTTPS; por WebSocket exige user token.

**Alternativas:** EventSub webhook (latência menor, mas infraestrutura pública); scraping do site (viola Art. IV).

**Riscos:** o `game_id` de GTA VI precisa ser resolvido por nome (`GET /helix/games?name=Grand Theft Auto VI`) no dia; se a Twitch criar a categoria com outro nome, cair para busca por `GET /helix/search/categories`.

## R2 — Leitura de chat da Twitch

**Decisão:** conexão IRC sobre WebSocket (`wss://irc-ws.chat.twitch.tv`) em modo somente leitura (login anônimo `justinfanNNNN`), uma conexão compartilhada para até ~50 canais.

**Motivo:** leitura anônima não consome cota da Helix nem exige token de usuário, e a Twitch continua suportando IRC para leitura de chat. A alternativa EventSub `channel.chat.message` exige token de usuário com `user:read:chat` e tem limite de custo por assinatura.

**Alternativas:** EventSub chat (mais "oficial", mas limitado em quantidade de canais por usuário); bibliotecas como `twitchio` (ok, mas adiciona dependência para algo que são ~80 linhas).

**Riscos:** a Twitch pode descontinuar o IRC no futuro. A interface `ChatSource` isola isso.

## R3 — Descoberta de lives e chat no YouTube

**Decisão:**
- **Descoberta:** para cada canal da allowlist, verificar `https://www.youtube.com/channel/<id>/live` via `yt-dlp --dump-json --no-download` a cada 60 s; confirmar com `videos.list?part=liveStreamingDetails` (custo baixo, 1 unidade).
- **Chat:** `liveChatMessages.list` da YouTube Data API v3, respeitando o `pollingIntervalMillis` devolvido pela API.

**Motivo:** `search.list` com `eventType=live` custa 100 unidades por chamada e esgota a cota padrão (10.000 unidades/dia) em ~100 consultas. A verificação via página `/live` não consome cota.

**Cota estimada para chat:** `liveChatMessages.list` custa poucas unidades por chamada (conferir valor atual). Com 10 lives do YouTube em polling a cada ~5 s, o consumo diário estoura a cota padrão em poucas horas.

**Plano:**
1. Pedir **aumento de cota** no Google Cloud hoje (T004) — demora dias, então pode não chegar a tempo.
2. Enquanto isso, limitar o YouTube a `youtube_max_streams` (padrão 3) e usar intervalo de polling mínimo de 10 s.
3. **Exceção registrada** (ver plan.md → Complexity Tracking): permitir o adaptador opcional `chat-downloader` (biblioteca que lê o chat pela interface web, sem cota) **desligado por padrão**, ativável pelo operador ciente do risco de violar os termos do YouTube.

**Riscos:** este é o maior risco técnico do MVP. Se a cota não for aumentada e o operador não ativar o adaptador alternativo, o YouTube funciona só com sinal de áudio + gatilho manual.

## R3b — Kick e ranking unificado

**Decisão:** Kick Public API oficial (`api.kick.com/public/v1`) com App Access Token (client credentials em `id.kick.com/oauth/token`): `GET /categories?q=` resolve a categoria e `GET /livestreams?category_id=&sort=viewer_count&limit=100` lista as lives. Twitch: `GET /helix/streams?game_id=` (já vem ordenado por espectadores, paginado). YouTube: `search.list` (`eventType=live`, `q=GTA 6`, `order=viewCount`) + `videos.list?part=liveStreamingDetails` para o número de espectadores simultâneos.

**Custo de cota do YouTube:** cada rodada custa ~101 unidades (search 100 + videos 1). Com a cota padrão de 10.000/dia, o intervalo mínimo seguro do modo contínuo para o YouTube é **15 min**; Twitch e Kick podem rodar a cada 60 s.

**Com o top Brasil (`--brasil`)** são duas buscas por rodada (~202 unidades). Para caber nas 10.000/dia mesmo rodando 24 h, o intervalo automático do YouTube sobe para **30 min** (48 rodadas × 202 ≈ 9.700). Twitch e Kick passam a buscar 100 lives por rodada (1 chamada cada), para que as lives brasileiras menores apareçam.

**Alternativas:** APIs de terceiros que raspam a Kick (violam Art. IV.1); scraping de páginas de diretório.

## R3c — Lista de vigia (US1c)

**Decisão:**
- **Twitch:** `GET /helix/users?login=…` (existe?) + `GET /helix/streams?user_login=…` (ao vivo, jogo, espectadores). 2 chamadas por lote de 100.
- **Kick:** `GET /public/v1/channels?slug=…` (lote de até 50): `stream.is_live`, `stream.viewer_count`, `category.name`.
- **YouTube:** para cada canal, `playlistItems.list` da playlist de uploads (`UU` + ID sem o `UC`), 1 unidade; depois `videos.list` em lote (1 unidade por 50 vídeos) para ler `liveBroadcastContent` (`live`/`upcoming`) e `liveStreamingDetails`. Lives em andamento e agendadas aparecem nessa playlist.

**Por que não `search.list?channelId=…&eventType=live`:** custaria 100 unidades por canal por verificação (10 canais a cada 5 min ≈ 288.000/dia).

**Orçamento de cota (padrão):** vigia com 10 canais a cada 5 min ≈ 11 × 288 ≈ 3.200 unidades/dia. A busca geral (mundo + Brasil, 202 unidades) tem o intervalo calculado para caber no restante com 5% de folga (≈ 46 min). Twitch e Kick continuam a cada 60 s.

**Risco:** agendamentos antigos esquecidos ("live eterna") são ignorados se a data marcada passou há mais de 6 h.

## R4 — Ingestão de vídeo e buffer em anel

**Decisão:** `streamlink` (Twitch) / `yt-dlp` (YouTube) entregando o stream em `stdout` → `ffmpeg -c copy -f segment -segment_time 2 -segment_format mpegts` gravando segmentos de 2 s numerados em `buffer/<stream_id>/`. Um podador remove segmentos mais antigos que `buffer_minutes`.

**Motivo:** `-c copy` não gasta CPU (só remuxa). Segmentos `.ts` de 2 s permitem cortar com precisão de ±2 s concatenando via `concat:` demuxer sem recodificar. O tamanho do buffer é previsível: 720p30 a ~3 Mbps ≈ 22 MB/min → 10 min ≈ 225 MB por live (cabe em NFR-003).

**Detalhes:**
- Qualidade de ingestão: `720p` (ou `720p60`), com fallback para `best` se não existir.
- `streamlink --twitch-disable-ads --hls-live-edge 2 --stream-segment-threads 2`.
- Cada segmento recebe timestamp de parede (wall clock) no nome: `seg_<unix_ms>.ts`, para alinhar com o chat.

**Alternativas:** gravar a live inteira e cortar depois (disco explode: 20 lives × 8 h × 1,3 GB/h ≈ 200 GB/dia); Twitch Create Clip (ver R5).

## R5 — Twitch Create Clip como caminho complementar

**Decisão:** em P2, para lives da Twitch, além do corte local, chamar `POST /helix/clips` (escopo `clips:edit`) quando o candidato for aprovado, guardando o link do clipe oficial no `meta.json`.

**Motivo:** o clipe oficial fica atribuído ao canal, conta como visualização para o streamer e é a forma mais alinhada aos termos da Twitch. Ele não substitui o corte local porque é limitado a até 60 s, só pode ser criado ao vivo (ou do VOD, se disponível) e o endpoint tem limite de taxa próprio, mais restrito.

## R6 — Sinais do detector

| Sinal | Cálculo | Peso padrão | Observação |
|---|---|---|---|
| `chat_velocity` | mensagens/s em janela de 5 s, z-score contra média móvel de 5 min da própria live | 0,35 | normaliza por tamanho do chat |
| `chat_reaction` | fração das mensagens da janela que casam com o léxico de reação (`KKKK+`, `LUL`, `OMEGALUL`, `PogChamp`, `CLIP`, `NOOO`, `MDS`, `kkk`, emotes configurados) | 0,35 | léxico por idioma em `config/lexicon/*.yaml` |
| `audio_peak` | loudness (LUFS momentâneo) do segmento, z-score contra 5 min | 0,20 | via `ffmpeg -af ebur128` no segmento fechado |
| `viewer_delta` | variação percentual de espectadores em 2 min | 0,10 | só Twitch, atualizado no polling |

**Pontuação:** `score = Σ peso_i × clamp(z_i, 0, 5) / 5` ∈ [0, 1]. Limiar padrão `0,55`. Histerese: o candidato só fecha quando o score cai abaixo de `0,35`; o pico é o instante de score máximo nesse intervalo.

**Motivo:** z-score por live evita que lives grandes dominem e lives pequenas nunca disparem. A combinação linear é explicável (Art. VII.3) e fácil de calibrar com o conjunto de avaliação.

**Alternativas:** modelo de ML treinado (sem dados rotulados a tempo); detecção visual (custo alto de GPU; P3).

## R7 — Transcrição e legendas

**Decisão:** `faster-whisper` com modelo `large-v3-turbo` em GPU (float16) ou `small` em CPU (int8), com timestamps por palavra. Legenda gerada em blocos de até 2 linhas / 32 caracteres, estilo "karaokê" opcional.

**Motivo:** roda local, sem custo de API, e um trecho de 35 s transcreve em poucos segundos em GPU.

**Alternativas:** APIs de transcrição pagas (custo e latência de upload); `whisper.cpp` (bom em CPU, mas integração Python menos direta).

## R8 — Render vertical

**Decisão:** ffmpeg com `filter_complex` e dois layouts predefinidos:

- `center`: recorte central 9:16 do gameplay escalado para 1080×1920.
- `stack`: facecam (retângulo configurado por canal em coordenadas relativas) escalada para 1080×608 no topo + gameplay recortado para 1080×1312 embaixo.

Legenda queimada com `subtitles=` (ASS gerado a partir do SRT com estilo do projeto) e crédito com `drawtext`. Encoder `h264_nvenc` se disponível, senão `libx264 -preset veryfast -crf 21`.

**Alternativas:** MoviePy (mais lento, mais memória); detecção automática de facecam com MediaPipe (P2).

## R9 — Títulos e hashtags

**Decisão:** gerador por template no MVP (`"{canal} {reação} no GTA 6 😱"` + hashtags fixas `#GTA6 #GTAVI #shorts`), com provedor LLM opcional (Claude API) usando a transcrição como entrada, desligado por padrão.

## R10 — Interface de revisão

**Decisão:** FastAPI + templates Jinja + HTMX, servindo em `127.0.0.1:8787`. Vídeos servidos como arquivos estáticos. Atualização da fila por Server-Sent Events.

**Motivo:** um processo, sem build de frontend, atalhos de teclado com ~50 linhas de JS.

## R11 — Persistência

**Decisão:** SQLite em modo WAL, acesso via `sqlite3` padrão com camada fina de repositório. Arquivos de mídia no disco em `data/`.

**Motivo:** Art. V. Um único processo escrevendo, poucos milhares de linhas por dia.

## R12 — Publicação no YouTube Shorts (P2)

**Decisão:** `videos.insert` da YouTube Data API com OAuth do operador, vídeo vertical ≤ 60 s (YouTube classifica como Short automaticamente).

**Risco:** `videos.insert` tem custo alto em unidades (na ordem de 1.600 por envio na cota padrão), o que limita a poucos envios por dia na cota de 10.000. Até o aumento de cota, a publicação automática é limitada a `youtube_daily_uploads` (padrão 5) e o restante fica para envio manual a partir da pasta de exportação.

## R13 — Orquestração e concorrência

**Decisão:** um processo `asyncio`. Cada live tem uma `StreamTask` (subprocessos streamlink/ffmpeg + leitor de chat + scorer). Render e transcrição rodam num `ProcessPoolExecutor` com `render_workers` (padrão 2 com GPU, 1 sem) para não bloquear o loop.

## R14 — Empacotamento

**Decisão:** `uv` para dependências, `Dockerfile` baseado em imagem com CUDA runtime + ffmpeg, `docker-compose.yml` com volume `data/`. Execução sem Docker também suportada.
