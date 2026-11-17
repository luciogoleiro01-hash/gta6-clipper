# ADR 0003 — Chat como sinal principal do detector, com combinação linear explicável

- **Status:** aceito
- **Data:** 2026-11-17

## Contexto
Não há dados rotulados de GTA VI antes do lançamento, e o operador precisa entender por que cada clipe foi sugerido (Art. VII.3).

## Decisão
Score = soma ponderada de z-scores truncados de 4 sinais (velocidade do chat, termos de reação, loudness, variação de espectadores), com histerese. Pesos iniciais 0,35/0,35/0,20/0,10, calibrados no ensaio e no conjunto de avaliação.

## Alternativas consideradas
| Opção | Prós | Contras |
|---|---|---|
| Modelo de ML | Potencialmente mais preciso | Sem dados, caixa-preta |
| Detecção visual (CV) | Pega momentos sem reação no chat | GPU cara, lenta para 20 lives |
| Só gatilho manual | Precisão máxima | Não escala |

## Consequências
Explicável e ajustável ao vivo. As decisões de revisão serão guardadas para treinar pesos depois (US9).
