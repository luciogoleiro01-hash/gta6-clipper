# Arquitetura

Visão geral para quem chega ao projeto. O detalhamento normativo está em [`specs/001-clipador-mvp/plan.md`](../specs/001-clipador-mvp/plan.md).

## Contexto (C4 nível 1)

```mermaid
flowchart LR
    OP((Operador /<br/>Revisor)) -->|aprova clipes| SYS[GTA6 Clipper]
    SYS -->|lista lives, chat| TW[Twitch<br/>Helix · IRC · HLS]
    SYS -->|lista lives, chat| YT[YouTube<br/>Data API · HLS]
    SYS -->|publica Shorts P2| YTP[YouTube<br/>canal do operador]
    SYS -->|avisos P2| DC[Discord / Telegram]
    SYS -->|títulos opcional| AN[Claude API]
```

## Contêineres (C4 nível 2)

Um único processo, de propósito (constituição, Art. V).

```mermaid
flowchart TB
    subgraph host[Máquina com GPU]
        subgraph app[processo clipper]
            core[Pipeline asyncio<br/>discovery · ingest · signals · detector]
            pool[ProcessPool<br/>cut · whisper · render]
            web[FastAPI :8787<br/>revisão + status]
        end
        bin[[ffmpeg · streamlink · yt-dlp]]
        db[(SQLite)]
        fs[(data/<br/>buffer · clips · exports)]
        core --> bin --> fs
        pool --> fs
        core & pool & web --> db
    end
```

## Por que cada peça existe

| Peça | Problema que resolve |
|---|---|
| Buffer em anel de segmentos de 2 s | Ter o "antes" do momento sem gravar a live inteira |
| Chat como sinal principal | A reação do público é o melhor indicador de momento viral, e chega quase em tempo real |
| z-score por live | Comparar cada live com ela mesma, não lives de 500 com lives de 50 mil espectadores |
| Histerese | Evitar dezenas de candidatos para o mesmo momento |
| Fila de revisão | Humano no circuito: qualidade, contexto e responsabilidade |
| Crédito queimado no vídeo | Respeito ao criador e redução de risco de remoção |

## Escalar além do MVP

Quando 1 máquina não bastar (> ~25 lives), o corte natural é: N nós de **ingestão+sinais** (stateless, um conjunto de lives por nó) publicando candidatos numa fila (Redis Streams), e 1 nó de **render+revisão**. Isso exige ADR (Art. V) e não está no MVP.
