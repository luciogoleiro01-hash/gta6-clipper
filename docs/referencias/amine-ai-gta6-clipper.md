# Referência: "How To Create GTA 6 Clips With AI (FREE SKILL)" — Amine AI

- **Link:** https://www.youtube.com/watch?v=UDJRfV592P0
- **Publicado:** 15/11/2026 · 9 min 50 s
- **Analisado em:** 17/11/2026 (descrição + transcrição automática)

## O que o clipador do vídeo faz (resumo em nossas palavras)

1. **Entrada:** um link de YouTube, Twitch ou Kick, ou busca sozinho as maiores lives de GTA 6 do dia.
2. **Baixa só o áudio** da live/VOD (algumas centenas de MB para 4 h) e transcreve localmente, marcando risadas, gritos e picos de volume em relação ao normal do streamer.
3. **"Lê a sala":** velocidade do chat comparada ao normal, termos do chat (CLIP IT, LMAO, sequências de `?`), o gráfico **"mais repetidos"** do YouTube e os **clipes que espectadores já criaram na Twitch**, tudo combinado numa "curva de hype".
4. **IA julga a transcrição em blocos de 12 min**, com nota rigorosa; os melhores vão para uma rodada final com três perguntas: um estranho para de rolar em 2 s? Faz sentido sem contexto? Tem desfecho dentro do clipe?
5. Não repete momento e **avisa música com copyright**.
6. Baixa só os minutos necessários, **detecta a facecam**, escolhe o layout cena a cena, corta silêncio, põe título-gancho nos 3 primeiros segundos, legenda palavra por palavra e normaliza volume para Shorts.
7. **Autochecagem** (duração, loudness, quadros pretos, rosto), legenda com hashtags e página para assistir e copiar.
8. **Modo ao vivo:** grava em segundo plano, avalia a cada 20 s e, quando o chat explode, mostra o último minuto ao Claude, que decide sim/não. Clipe pronto ~3 min após o momento.
9. **Aprendizado:** depois de alguns dias, cruza views dos Shorts com os tipos de momento/streamer e passa a preferir o que performa melhor.
10. Roda como **skill do Claude Code** (assinatura) ou de graça com **Ollama + modelo local** (Qwen 3.5 9B/27B), com escolhas piores.

A skill em si é distribuída na comunidade do autor no Skool (cadastro necessário); este repositório **não** usa o código dele.

## Comparação com o nosso plano

| Ponto | Vídeo | Nosso MVP | Ação sugerida |
|---|---|---|---|
| Descoberta das maiores lives | YouTube, Twitch, Kick | Twitch + YouTube → **Kick adicionada** | ✅ feito (T036, `clipper top`) |
| Ingestão ao vivo | grava e avalia a cada 20 s | buffer de segmentos de 2 s, score a cada 1 s | manter |
| Modo VOD (live já encerrada) | principal modo: só áudio + transcrição | não previsto | **nova história** (US10) |
| Sinal "mais repetidos" do YouTube | sim | não | adicionar ao scorer no modo VOD |
| Clipes já feitos pelos espectadores na Twitch | sim, ao segundo | não | adicionar como sinal (Get Clips por broadcaster) |
| Sinais de áudio do streamer (riso/grito) | via transcrição + loudness | só loudness | avaliar classificador de eventos de áudio |
| Julgamento por LLM | sim, 2 rodadas | não (score linear + humano) | **nova etapa opcional** entre detector e fila; humano continua aprovando (Art. II) |
| Facecam automática / layout por cena | sim | layout fixo por canal; facecam automática em P3 | subir prioridade de T101 |
| Título-gancho, legenda palavra a palavra, loudness para Shorts | sim | legenda sim; resto não | incluir em T052 |
| Aviso de música com copyright | sim | só flag manual | avaliar identificação automática |
| Autochecagem do clipe | sim | parcial (teste de contrato) | adicionar etapa de QC no render |
| Aprendizado com views | sim | US9 (P3) | manter P3 |
| Publicação | manual (página para copiar) | fila de revisão + pasta + Shorts (P2) | manter |

## Lições do vídeo para o dia 19

- O primeiro clipe publicado leva a maior parte das views; cópias tardias quase não performam. Latência importa mais que perfeição.
- Focar nos **2–3 maiores streamers** assim que entrarem ao vivo (o `clipper top --watch 60` serve exatamente para isso).
- Para monetizar no YouTube Shorts é preciso cumprir os requisitos do Programa de Parcerias, e canais que só republicam podem ser recusados: acrescentar algo próprio (título, comentário, edição).
- Clipar apenas streamers que aceitam cortes (ver `docs/compliance.md`).
