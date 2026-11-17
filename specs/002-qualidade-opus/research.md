# Pesquisa — 002-qualidade-opus

## R20 — Detector de rosto
- **Decisão:** YuNet (OpenCV `FaceDetectorYN`, modelo de 230 KB, MIT) versionado em `models/`; Haar como reserva.
- **Motivo:** muito mais robusto que Haar em perfil, óculos e luz de RGB; roda a ~100 fps em CPU com 640 px. É o que a
  skill de referência usa.
- **Alternativas:** MediaPipe (pacote pesado, API mudando), DNN res10 (pior em rosto pequeno).
- **Riscos:** facecam muito pequena (rosto < 20 px) → fica no enquadramento fixo.

## R21 — Movimento do recorte
- **Decisão:** amostrar 5 quadros/s, suavizar com mediana + média móvel exponencial e zona morta, e mandar a posição
  ao ffmpeg a cada 0,1 s por `sendcmd` no filtro `crop`.
- **Motivo:** expressão de tempo no `crop` com centenas de pontos fica gigante; `sendcmd` aceita arquivo.
- **Riscos:** `sendcmd` muda a posição em degraus de 0,1 s; com suavização o salto é ≤ 2 px por passo.

## R22 — Legenda karaokê
- **Decisão:** um evento ASS por palavra falada, com o bloco inteiro desenhado e a palavra ativa em outra cor com
  `\t(\fscx\fscy)` (pulo de 112%). Palavras-chave vêm de uma lista (léxico de reação + vocabulário do GTA + números).
- **Motivo:** libass faz tudo na mesma passada do ffmpeg; nada de render extra.

## R23 — Emojis
- **Decisão:** PNG do Twemoji (CC-BY 4.0, crédito no README) sobreposto com `overlay` + `enable=between(t,a,b)`.
- **Motivo:** o libass não desenha emoji colorido.
- **Riscos:** emoji fora de contexto → mapeamento conservador e no máximo 1 a cada 4 s; o operador desliga no editor.

## R24 — Nota de viralidade
- **Decisão:** nota local = sinais da live (força do pico) + densidade de fala + palavras de reação − enrolação na
  abertura − pouca fala. IA opcional (Claude via `ANTHROPIC_API_KEY`, ou Ollama local) recebe a fala com tempos e
  devolve JSON {nota, titulo, inicio, fim, porque}; em erro, fica a nota local.
- **Motivo:** NFR-006 (nada pago obrigatório). O critério de nota e o formato seguem a skill de referência
  (gancho em maiúsculas ≤ 45 letras, descartar o que precisa de contexto ou começa com enrolação).

## R25 — Início/fim inteligente
- **Decisão:** com os tempos por palavra, o início vai para o começo da frase mais próxima antes do pico (pausa
  ≥ 0,35 s ou pontuação), pulando palavras de enrolação; o fim vai para o fim da frase depois do pico + 0,4 s.
  Aplicado no render (o `.mp4` gravado não muda), então o editor pode desfazer.

## R26 — Tirar pausas
- **Decisão:** trechos sem palavra por > 1,2 s viram cortes secos (`select`/`aselect` + `setpts`); legenda e emojis são
  remapeados. Áudio: `afftdn` leve antes do `loudnorm`.

## R27 — Identidade visual
- **Decisão:** `config/marca.yaml` (pt-BR), validado; ausente = padrões atuais. `.env` continua valendo para
  `MARCA_DAGUA`.
