# Tarefas — 002-qualidade-opus

Legenda: `[P]` paralelizável · `[USn]` história · estimativa entre parênteses.

## Fase 0 — Testes de contrato
- [x] **T200 [US16]** Esquema de `config/marca.yaml` e teste de contrato (padrões, valores inválidos) — `tests/contract/test_marca_schema.py` (20 min)

## Fase 1 — Módulos (testes primeiro)
- [x] **T201 [P][US16]** `postprocess/style.py` carrega identidade visual (FR-031) (30 min)
- [x] **T202 [P][US10]** `postprocess/reframe.py`: YuNet + Haar, trajetória suavizada, sendcmd (FR-021, FR-022) (1 h 30)
- [x] **T203 [P][US11][US12]** `postprocess/captions.py`: karaokê, palavras-chave, gancho, emojis (FR-023–026) (1 h 30)
- [x] **T204 [P][US13][US14]** `postprocess/curation.py`: janela inteligente, nota local, IA opcional (FR-027–029, NFR-006) (1 h 30)
- [x] **T205 [P][US15]** `postprocess/cleanup.py`: pausas e remapeamento (FR-030) (45 min)

## Fase 2 — Integração
- [x] **T206 [US10–16]** `vertical.render_plan` executa o plano (layout `follow`, overlays, sendcmd, janela, pausas, afftdn) (1 h 30)
- [x] **T207 [US13][US17]** `job.process_clip` monta o plano; `job.apply_edits` (FR-032) (45 min)
- [x] **T208 [US13][US17]** Revisão: nota e motivo, ordenação, editor completo (FR-027, FR-032) (1 h)
- [x] **T209** `clipper preparar` confere modelo YuNet e emojis; `doctor` mostra IA de curadoria disponível (20 min)

## Fase 3 — Verificação
- [x] **T210** Render real dos 2 clipes do Gaules conferido quadro a quadro; ajuste fino de tamanhos (45 min)
- [x] **T211** Docs: quickstart da Fase D, README (créditos Twemoji/YuNet), `marca.yaml` comentado (20 min)

## Fase 4 — Variantes e análise (pedido de 17/11, 17:30)
- [x] **T212 [US19]** Curadoria em quatro notas, tipo de gancho, relevância, título curto; IA com o mesmo formato (FR-035) (1 h)
- [x] **T213 [US18]** Variantes de layout no render e no job; aprovação escolhe a versão (FR-033, FR-034) (1 h)
- [x] **T214 [US19]** Painel de análise na revisão (anel da nota, barras, transcrição) (FR-036) (45 min)
- [x] **T215** Teste real com o Gaules nas duas versões; sync para o notebook (30 min)

```mermaid
graph LR
  T200 --> T201 --> T206
  T202 --> T206
  T203 --> T206
  T205 --> T206
  T204 --> T207
  T206 --> T207 --> T208 --> T210
  T209 --> T210 --> T211
```

**Plano de corte:** se faltar tempo, T205 (pausas) e IA externa de T204 saem; o resto é P1.

## Análise de consistência
| Item | Situação |
|---|---|
| FR-021…032, NFR-005/006 | todos cobertos por T201–T208 |
| Contratos | `marca.yaml` → T200 |
| Art. II | nenhuma tarefa publica; editor devolve para a fila |
| Art. III | T206 mantém o crédito obrigatório e fora do alcance de gancho/emoji |
