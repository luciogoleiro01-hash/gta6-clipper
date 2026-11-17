# Constituição do GTA6 Clipper

**Versão:** 1.0.0 · **Ratificada em:** 2026-11-17 · **Última alteração:** 2026-11-17

A constituição define as regras que nenhuma spec, plano ou PR pode violar. Se uma regra atrapalhar, altere a constituição primeiro (com PR próprio e bump de versão), nunca contorne-a.

---

## Artigo I — Especificação antes do código

1. Todo comportamento observável do sistema existe primeiro em uma `spec.md`.
2. A spec descreve **o quê** e **por quê**; nunca bibliotecas, linguagens ou frameworks. Isso pertence ao `plan.md`.
3. Toda ambiguidade é marcada como `[PRECISA ESCLARECER: ...]` e resolvida antes do plano ser aprovado.
4. Nenhum PR de código é aceito sem referenciar um ID de tarefa (`T###`) de um `tasks.md` aprovado.

## Artigo II — Humano no circuito

1. **Nenhum clipe é publicado sem aprovação humana explícita.** O sistema pode cortar, legendar e sugerir título sozinho; publicar, nunca.
2. A fila de revisão é um componente de primeira classe, com a mesma prioridade do detector.

## Artigo III — Crédito e respeito ao criador

1. Todo clipe exportado carrega, gravado no vídeo, o nome do canal de origem e a plataforma.
2. Todo clipe carrega nos metadados o link da live/VOD original.
3. O sistema só monitora canais presentes na **lista de permissão** (`allowlist`) ou canais cujo status de autorização esteja registrado. Canais que pedirem remoção vão para a `denylist` e seus clipes são apagados.
4. Nunca removemos marca d'água, overlay ou identificação do streamer.

## Artigo IV — Cumprir os termos das plataformas

1. Usamos as APIs oficiais (Twitch Helix/EventSub, YouTube Data API v3) sempre que existirem para a função.
2. Respeitamos limites de taxa e cotas; o código deve tratar `429` e quota esgotada com backoff, nunca com rotação de chaves para burlar limite.
3. Não contornamos DRM, paywall, sub-only ou conteúdo restrito por idade.

## Artigo V — Simplicidade primeiro

1. MVP é **um único processo Python** + SQLite + sistema de arquivos local. Filas distribuídas, Kubernetes e microsserviços só entram com um ADR que mostre a necessidade com números.
2. No máximo **3 dependências de infraestrutura** no MVP (ffmpeg, streamlink, yt-dlp). Cada nova exige ADR.
3. Sem abstrações especulativas: interface só quando houver duas implementações reais (ex.: `Platform` para Twitch e YouTube).

## Artigo VI — Testes guiam a implementação

1. Para cada contrato em `contracts/`, um teste de contrato é escrito **antes** da implementação e deve falhar primeiro.
2. Testes de integração usam fixtures gravadas (segmentos de vídeo curtos, logs de chat reais anonimizados), não mocks das plataformas.
3. O detector de momentos tem um conjunto de avaliação (`tests/eval/`) com momentos rotulados à mão; mudanças no scorer precisam mostrar precisão/recall nesse conjunto.

## Artigo VII — Observabilidade

1. Logs estruturados em JSON, um evento por linha, com `stream_id` e `clip_id` sempre que existirem.
2. Cada estágio do pipeline expõe contadores (streams ativas, segmentos gravados, candidatos detectados, clipes aprovados/rejeitados, erros por tipo).
3. O operador deve conseguir responder "por que este clipe foi cortado?" olhando apenas o registro do candidato (sinais e pesos que dispararam).

## Artigo VIII — Recursos finitos

1. Disco é limitado: o buffer em anel tem tamanho máximo configurado por stream e é podado continuamente.
2. Toda stream tem orçamento de CPU/GPU; o sistema degrada (reduz qualidade de ingestão, pausa streams de menor prioridade) antes de travar.
3. Segredos ficam só em variáveis de ambiente; nunca em arquivos versionados.

---

## Governança

- Alterações na constituição: PR com label `constitution`, justificativa e bump de versão semântico (MAJOR remove/redefine artigo, MINOR adiciona, PATCH esclarece).
- Toda revisão de plano (`plan.md`) inclui a seção **Verificação constitucional**, com cada artigo marcado como ✅ ou com justificativa de exceção registrada em `Complexity Tracking`.
