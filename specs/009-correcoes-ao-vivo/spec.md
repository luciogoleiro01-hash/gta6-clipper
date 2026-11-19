# 009 — Correções do ensaio com o IShowSpeed, Postar e chat da Kick (18–19/11/2026, noite)

Relato do operador: cortes do IShowSpeed com "O vídeo falhou"; legenda em inglês, sem tradução (era o principal);
legenda por cima do título; erro 500 ao abrir Postar; caixa de links só aceitava um; "IShowSpeed" não reconhecido;
Kick sempre "sem chat".

## Causas e correções
- **Vertical falhava com título fixo:** o ffmpeg roda dentro da pasta do dia e recebia o PNG do título com caminho
  relativo (`data/clipes/<dia>/...`), que lá dentro não existe. Todas as entradas do ffmpeg agora vão com caminho
  absoluto (título, aviso de spoiler, emojis, vídeo).
- **Ensaio por link ignorava o idioma (spec 008):** link avulso entrava sempre como `pt`. Agora quem está na lista de
  vigia (casado pelo canal ou pelo nome) leva o `idioma` de lá; `clipper vertical --idioma` refaz cortes gravados.
- **Falha no vertical perdia a fala:** "Refazer vídeo" saía sem legenda. O meta guarda `palavras` e `plano` mesmo
  quando o vertical falha.
- **Tradução desistia à toa:** a checagem do Ollama esperava 1 s (PC ocupado com o Whisper não responde a tempo) e a
  tradução não tentava de novo. Agora 3 s + 8 s, até 3 tentativas, 1ª chamada com até 240 s e o modelo fica
  carregado 30 min (`keep_alive`).
- **Legenda sobre o título (layout câmera em cima):** com título fixo na divisa, a legenda desce para logo abaixo
  dele (emojis abaixo da legenda).
- **Erro 500 em Postar:** `capas` guarda também `tempo_s` (número); a página tentava tratar como arquivo. Só as capas
  das redes entram.
- **Caixa de links:** o que é digitado não some mais quando o painel se atualiza; aceita vários (um por linha) e o
  nome de quem está em Streamers (o 1º canal cadastrado, para não gravar a mesma live duas vezes).
- **Chat da Kick:** em out/2026 a Kick trocou a chave do Pusher (a antiga dá erro 4001). A chave atual vem de
  `POST web.kick.com/api/v1/realtime/connection` (só `pusher`), com reserva `34bf7a0f…`/us2; erro do Pusher força
  reconexão. Se a consulta da sala for bloqueada (Cloudflare), usa o caminho do plugin Kick do Streamlink.

## Fora do escopo (avaliado)
- **Separar a voz do streamer do áudio do jogo:** testado com WeSpeaker (ONNX) em 3 cortes reais; sem perfil
  confiável da voz o filtro apagaria falas do streamer (a Lucia fala mais que ele em alguns cortes). Fica a remoção
  manual no Editor.
