---
name: clip-review
description: Use para calibrar o detector de momentos do GTA6 Clipper a partir de clipes aprovados e rejeitados, ou para explicar por que um candidato foi gerado.
---

# Calibrar o detector

## Explicar um candidato
1. `sqlite3 data/clipper.db "select signals, score, threshold_at_creation, trigger from candidate where id='<id>'"`.
2. Mostre a contribuição de cada sinal (`contrib = w × clamp(z,0,5)/5`) e qual dominou.
3. Se só `chat_velocity` contribuiu, suspeite de sorteio, bot ou raid.

## Calibrar pesos e limiar
1. Extraia decisões:
   ```sql
   select c.signals, c.score, cl.review_state
   from candidate c join clip cl on cl.candidate_id = c.id
   where cl.review_state in ('approved','rejected','exported','published');
   ```
2. Calcule taxa de aprovação por faixa de score (0,55–0,6, 0,6–0,7, …) e por sinal dominante.
3. Proponha: novo limiar (o menor em que a aprovação ≥ 40 %, SC-002) e ajuste de pesos (aumente o peso dos sinais dominantes em aprovados).
4. Valide com `uv run clipper eval tests/eval` antes de aplicar; precisão ≥ 0,5 e recall ≥ 0,7 (SC-004).
5. Ao vivo: `uv run clipper threshold set <valor>`. Mudança de pesos exige editar `config/clipper.yaml` e reiniciar.

Nunca proponha publicar ou aprovar automaticamente (constituição, Art. II).
