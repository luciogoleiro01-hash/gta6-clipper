# Runbook — lançamento de GTA VI (19–20/11/2026)

Horários em BRT (UTC−3). Ajuste conforme o horário de liberação do jogo que a Rockstar anunciar para cada região.

## ATENÇÃO: início antecipado em 18/11 às 08:00 BRT

Vários streamers brasileiros (Alanzoka, Davy Jones, SanInPlay, Cross) anunciaram que vão começar às **08:00 de 18/11** usando o horário da Nova Zelândia (o jogo libera à meia-noite local lá). Deixar `ranking-ao-vivo.bat` rodando a partir das 07:30 de 18/11; a VIGIA mostra lives agendadas e apita quando cada um entra em GTA VI.

Alanzoka declara no canal do YouTube que **não autoriza** o uso das lives em outros canais. Decisão do operador (17/11): clipar mesmo assim. Se chegar pedido de remoção, atender na hora (`clipper denylist add`) para evitar aviso de direitos autorais no canal.

## Ensaio (17/11, noite)

1. `git pull && uv sync && uv run clipper doctor`
2. `uv lock --upgrade-package streamlink --upgrade-package yt-dlp && uv sync` (as duas mudam com frequência; testar depois de atualizar)
3. Config de ensaio: `twitch_game_name` = um jogo com muitas lives agora; allowlist com 3–5 canais desse jogo.
4. `uv run clipper run` por 2 h. Anotar:
   - candidatos/hora por live: ______
   - taxa de aprovação: ______
   - p95 pico → fila: ______
   - uso de disco/CPU/GPU no pico: ______
5. Ajustar `detector.threshold` e pesos. Meta: 3–8 candidatos/hora por live.
6. Voltar `twitch_game_name: "Grand Theft Auto VI"`, carregar allowlist real, `clipper allowlist ls`.

## T−2 h

- [ ] `clipper doctor` ok
- [ ] Disco livre ≥ 200 GB
- [ ] `GET /helix/games?name=Grand Theft Auto VI` retorna a categoria (rodar `clipper doctor --twitch-game`). Se não existir, buscar com `search/categories` e fixar `twitch_game_id`.
- [ ] Revisores com acesso à UI (se remoto: túnel SSH `ssh -L 8787:127.0.0.1:8787 maquina`, nunca expor a porta)
- [ ] Planilha de turnos de revisão (picos esperados: primeiras 3 h após a liberação e o horário nobre 19:00–01:00)

## T0 — liberação do jogo

- Subir: `uv run clipper run`
- Abrir `/status`: lives entrando em `recording`.
- Primeiros 30 min: muitas lives na mesma cena de abertura → eventos coletivos. Escolher o melhor de cada grupo e descartar o resto rápido.

## Operação contínua

| Sintoma | Diagnóstico | Ação |
|---|---|---|
| Fila de render crescendo | `/status` → backlog | Governor sobe limiar sozinho; se não bastar, `clipper threshold set 0.65` ou reduzir `max_concurrent_streams` |
| Muitos falsos positivos de uma live | painel de sinais mostra só `chat_velocity` | Live com chat de sorteio/bot; adicionar bot em `bot_accounts` ou baixar prioridade |
| Live em `reconnecting` em loop | log do ingestor | Atualizar streamlink; testar `streamlink <url> best` à mão |
| YouTube sem candidatos | cota esgotada (`quotaExceeded` no log) | Esperar reset diário (meia-noite no horário do Pacífico) ou usar gatilho manual |
| Disco ≥ 85 % | `/status` | Reduzir `buffer_minutes` para 6; limpar `data/clips` de rejeitados (`clipper gc`) |
| Legenda dessincronizada | clipe com atraso | Ajustar `chat_offset_ms` do canal |
| Streamer pede remoção | — | `clipper denylist add <id> --reason "pedido"`; remover publicados listados; responder com educação |

## Pós (21/11)

- Exportar métricas SC-001…SC-006
- Retrospectiva → T102
