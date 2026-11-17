# 🎬 GTA6 Clipper

Clipador automático de lives da **Twitch** e do **YouTube** para o lançamento de **GTA VI** (19/11/2026, PS5 e Xbox Series X|S).

O sistema descobre lives de GTA VI, grava um buffer contínuo de cada uma, detecta momentos de pico (chat explodindo, áudio alto, palavras-chave), corta o trecho, gera a versão vertical 9:16 com legenda e crédito ao streamer, e coloca tudo numa fila de revisão humana antes de publicar.

> **Status:** em especificação (SDD). Veja [`specs/001-clipador-mvp/`](specs/001-clipador-mvp/).

---

## Como este repositório funciona (Spec-Driven Development)

Nenhum código entra sem uma especificação aprovada. O fluxo é:

```
constituição  →  spec (o quê / por quê)  →  plano (como)  →  tarefas  →  implementação  →  validação
```

| Artefato | Onde | Pergunta que responde |
|---|---|---|
| Constituição | [`.specify/memory/constitution.md`](.specify/memory/constitution.md) | Quais regras nunca quebramos? |
| Especificação | [`specs/001-clipador-mvp/spec.md`](specs/001-clipador-mvp/spec.md) | O que o sistema faz e para quem? |
| Pesquisa | [`specs/001-clipador-mvp/research.md`](specs/001-clipador-mvp/research.md) | Quais opções técnicas existem e por que escolhemos cada uma? |
| Plano técnico | [`specs/001-clipador-mvp/plan.md`](specs/001-clipador-mvp/plan.md) | Como vamos construir? |
| Modelo de dados | [`specs/001-clipador-mvp/data-model.md`](specs/001-clipador-mvp/data-model.md) | Que entidades existem e como se relacionam? |
| Contratos | [`specs/001-clipador-mvp/contracts/`](specs/001-clipador-mvp/contracts/) | CLI, config, eventos internos, API de revisão |
| Tarefas | [`specs/001-clipador-mvp/tasks.md`](specs/001-clipador-mvp/tasks.md) | Em que ordem construímos, e o que pode rodar em paralelo? |
| Quickstart | [`specs/001-clipador-mvp/quickstart.md`](specs/001-clipador-mvp/quickstart.md) | Como provar que funciona? |
| Decisões (ADRs) | [`docs/adr/`](docs/adr/) | Por que decidimos X em vez de Y? |
| Arquitetura | [`docs/architecture.md`](docs/architecture.md) | Visão geral dos componentes |
| Conformidade | [`docs/compliance.md`](docs/compliance.md) | Direitos, termos das plataformas, crédito |
| Runbook | [`docs/runbooks/launch-day.md`](docs/runbooks/launch-day.md) | O que fazer nos dias 19 e 20 |
| Referências | [`docs/referencias/`](docs/referencias/) | Análises de ferramentas e vídeos parecidos |
| Referências | [`docs/referencias/`](docs/referencias/) | Análises de ferramentas e vídeos parecidos |

Detalhes do processo em [`docs/sdd-workflow.md`](docs/sdd-workflow.md).

---

## Arquitetura em uma imagem

```mermaid
flowchart LR
    D[Discovery<br/>Twitch Helix + YouTube Data API] --> I[Ingest<br/>streamlink / yt-dlp → ffmpeg<br/>buffer em anel]
    D --> C[Chat listeners<br/>Twitch IRC/EventSub · YouTube liveChat]
    I --> A[Sinal de áudio<br/>loudness / picos]
    C --> S[Scorer<br/>z-score ponderado]
    A --> S
    S -->|score ≥ limiar| X[Clipper<br/>corte ffmpeg]
    X --> P[Pós-produção<br/>9:16 · legenda Whisper · crédito]
    P --> R[Fila de revisão<br/>humano aprova]
    R --> O[Export / Publicação]
```

---

## Já funciona: ranking das maiores lives

```bash
uv sync && cp .env.example .env   # preencha Twitch, Kick e YouTube
uv run clipper top                 # top 20 lives de GTA VI nas 3 plataformas
uv run clipper top -l pt -n 10     # só lives em português
uv run clipper top --brasil 10     # top mundial + top 10 em português
uv run clipper top --watch 60      # atualiza a cada 60 s (YouTube a cada 15 min, por causa da cota)
```

## Início rápido do pipeline completo (quando a implementação existir)

```bash
git clone https://github.com/<seu-usuario>/gta6-clipper.git
cd gta6-clipper
cp .env.example .env            # preencha as credenciais
cp config/clipper.example.yaml config/clipper.yaml
docker compose up -d            # ou: uv sync && uv run clipper run
uv run clipper review           # abre a fila de revisão em http://localhost:8787
```

Requisitos: Python 3.12, ffmpeg ≥ 6, streamlink, yt-dlp, (opcional) GPU NVIDIA para Whisper e NVENC.

---

## Estrutura

```
.specify/memory/constitution.md   regras invioláveis do projeto
specs/001-clipador-mvp/           spec, plano, tarefas e contratos do MVP
docs/                             arquitetura, ADRs, conformidade, runbooks
src/clipper/                      código (um pacote por componente do plano)
config/                           exemplos de configuração
tests/                            testes (contrato, integração, unidade)
.claude/skills/                   skills do Claude Code específicas do projeto
.github/                          CI, templates de issue e PR
```

## Contribuindo

Leia [`CONTRIBUTING.md`](CONTRIBUTING.md). Resumo: toda mudança de comportamento começa por uma alteração na spec.

## Aviso

O projeto clipa conteúdo de terceiros. Use apenas em canais que autorizam clipes, sempre com crédito visível e link para o canal original. Leia [`docs/compliance.md`](docs/compliance.md) antes de publicar qualquer coisa. GTA e Grand Theft Auto são marcas da Take-Two Interactive; este projeto não tem relação com a Rockstar Games.

## Licença

[MIT](LICENSE)
