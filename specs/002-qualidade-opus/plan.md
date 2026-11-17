# Plano — 002-qualidade-opus

| Campo | Valor |
|---|---|
| **Spec** | [spec.md](spec.md) · **Pesquisa** [research.md](research.md) |
| **Data** | 2026-11-17 · **Prazo** antes do ensaio do lançamento |

## 1. Resumo
O pós-processamento ganha um "roteiro de render" (`RenderPlan`): janela de início/fim, palavras, gancho, trajetória
do rosto, emojis, pausas e estilo. O `job` monta o plano a partir da transcrição, da curadoria e da identidade visual;
o `vertical` só executa. O editor da revisão altera o plano salvo no `.json` do corte e pede um novo render.

## 2. Contexto técnico
Mesmo stack do 001. Novos: modelo YuNet (`models/`), PNGs Twemoji (`assets/emoji/`), `config/marca.yaml`.
Nenhuma dependência Python nova (IA externa via `httpx`, já instalado).

## 3. Verificação constitucional
| Artigo | Status | Nota |
|---|---|---|
| I — Spec antes do código | ✅ | Esta spec + plano antes de T200 |
| II — Humano no circuito | ✅ | Nenhum caminho novo publica; editor só refaz e devolve para a fila |
| III — Crédito | ✅ | Crédito continua obrigatório no render; gancho fica no topo, emoji acima da legenda, nunca no rodapé |
| IV — Termos das plataformas | ✅ | Nada novo acessa plataforma; IA externa só recebe texto da fala |
| V — Simplicidade | ⚠️ | Mais filtros no ffmpeg; tudo opcional pelo `marca.yaml` (ver §8) |
| VI — Testes primeiro | ✅ | Cada módulo novo com teste unitário; render real em teste de integração |
| VII — Observabilidade | ✅ | `.json` do corte guarda plano, nota, motivo e tempos |
| VIII — Recursos finitos | ✅ | Rastreamento a 5 qps e 640 px; IA externa com tempo limite de 20 s |

## 4. Componentes
```mermaid
flowchart LR
  T[transcriber: palavras] --> C[curation: janela, nota, gancho]
  S[style: marca.yaml] --> P
  C --> P[RenderPlan]
  R[reframe: trajetória do rosto] --> P
  E[captions: ASS karaokê + emojis] --> P
  P --> V[vertical: ffmpeg]
  V --> J[job: .json do corte]
  J --> UI[revisão: editor] -->|edits| J
```

| Módulo | Responsabilidade |
|---|---|
| `postprocess/style.py` | Carrega e valida `config/marca.yaml` |
| `postprocess/reframe.py` | YuNet/Haar, trajetória suavizada, arquivo `sendcmd` |
| `postprocess/captions.py` | Blocos, palavra ativa, palavras-chave, ASS do gancho, escolha de emojis |
| `postprocess/curation.py` | Janela inteligente, nota local, IA opcional, gancho |
| `postprocess/cleanup.py` | Mapa de pausas e remapeamento de tempo |
| `postprocess/vertical.py` | Executa o plano (filtros, overlays, sendcmd) |
| `postprocess/job.py` | Orquestra; `apply_edits` para o editor |
| `review/app.py` | Editor: janela, gancho, legenda, layout, emojis, pausas |

## 5. Testes
Unitários: suavização/zona morta, sendcmd, blocos karaokê, palavras-chave, emojis com espaçamento, janela
inteligente, nota local, parser tolerante da IA, remapeamento de pausas, `marca.yaml`.
Integração: render com plano completo (tamanho, duração após janela e pausas, ASS e overlays), editor ponta a ponta.

## 8. Complexity Tracking
| Exceção | Por quê | Alternativa simples rejeitada |
|---|---|---|
| `sendcmd` com centenas de comandos | movimento suave sem render em duas passadas | expressão gigante no `crop` (limite do ffmpeg) |
| Overlays de emoji por PNG | libass não desenha emoji colorido | sem emoji (operador pediu) |
