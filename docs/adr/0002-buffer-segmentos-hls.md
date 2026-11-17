# ADR 0002 — Buffer em anel de segmentos `.ts` de 2 s

- **Status:** aceito
- **Data:** 2026-11-17

## Contexto
Precisamos do trecho *anterior* ao pico (pre-roll de 25 s), sem gravar lives inteiras.

## Decisão
`ffmpeg -c copy -f segment -segment_time 2` grava segmentos MPEG-TS nomeados pelo horário de parede; um podador remove os mais velhos que `buffer_minutes`.

## Alternativas consideradas
| Opção | Prós | Contras |
|---|---|---|
| Gravar live inteira | Permite recortar qualquer coisa depois | ~1,3 GB/h por live; 200 GB/dia |
| Só Twitch Create Clip | Oficial, sem disco | Só Twitch, sem controle de bordas, rate limit próprio |
| Buffer em RAM (pipe circular) | Sem disco | Perde tudo em crash; complexo |
| Segmentos `.ts` em disco | `-c copy` (CPU ~0), corte por concatenação, sobrevive a crash | Precisão de corte de ±1 segmento antes do ajuste fino |

## Consequências
Ingestão quase sem CPU; o gargalo passa a ser o render vertical, que é limitado por workers.
