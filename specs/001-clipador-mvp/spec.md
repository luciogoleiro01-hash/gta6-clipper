# Especificação: Clipador de lives de GTA VI (MVP)

| Campo | Valor |
|---|---|
| **Feature ID** | `001-clipador-mvp` |
| **Branch** | `001-clipador-mvp` |
| **Status** | Rascunho → aguardando revisão |
| **Criada em** | 2026-11-17 |
| **Janela de uso** | 19/11/2026 00:00 – 21/11/2026 23:59 (BRT), com uso contínuo depois |
| **Autor** | — |

---

## 1. Contexto e problema

GTA VI será lançado em 19/11/2026. Nas primeiras 48 horas, centenas de streamers vão abrir lives simultâneas no Twitch e no YouTube. Os melhores momentos (primeiras reações, bugs, cenas engraçadas, recordes) viralizam em poucas horas, e quem posta primeiro captura a maior parte da audiência em Shorts, Reels e TikTok.

Fazer isso manualmente não escala: uma pessoa consegue acompanhar duas ou três lives ao mesmo tempo e leva de 10 a 20 minutos para produzir um clipe vertical legendado.

**Objetivo:** permitir que um operador (ou uma equipe pequena) acompanhe dezenas de lives em paralelo, receba candidatos a clipe já cortados e formatados, e aprove ou descarte cada um em segundos.

## 2. Personas

| Persona | Descrição | O que precisa |
|---|---|---|
| **Operador** | Dono do canal de cortes; roda o sistema e decide o que publicar | Ver candidatos rápido, aprovar com um clique, confiar que nada sai sem ele |
| **Revisor** | Ajudante que tria a fila nos horários de pico | Fila clara, atalhos de teclado, ver contexto (antes/depois do corte) |
| **Streamer de origem** | Dono do conteúdo original | Crédito visível, link para o canal, poder pedir remoção |

## 3. Histórias de usuário

Prioridade: **P1** = obrigatório para o dia 19; **P2** = desejável para o dia 20; **P3** = pós-lançamento.

### US1 — Monitorar lives de GTA VI automaticamente (P1)

Como operador, quero que o sistema encontre e passe a acompanhar sozinho as lives de GTA VI dos canais que escolhi, para não precisar abrir cada uma.

**Critérios de aceite**
1. **Dado** um canal da allowlist que entra ao vivo na categoria GTA VI, **quando** o sistema verifica as lives, **então** começa a gravar o buffer desse canal em até 60 s após o início da live.
2. **Dado** um canal que sai do ar ou troca de categoria, **então** o sistema para de gravar em até 120 s e libera os recursos.
3. **Dado** que existem mais lives elegíveis do que a capacidade configurada (`max_concurrent_streams`), **então** o sistema prioriza pela ordem: prioridade manual do canal → número de espectadores.
4. **Dado** o modo `discover`, **quando** houver lives de GTA VI fora da allowlist com mais de `discover_min_viewers` espectadores, **então** elas aparecem numa lista de sugestões para o operador autorizar, mas **não** são gravadas sem autorização.

### US1b — Ranking das maiores lives de GTA VI (P1)

Como operador, quero ver a qualquer momento quais são as lives de GTA VI com mais espectadores no YouTube, na Twitch e na Kick, para decidir em quais canais focar.

**Critérios de aceite**
1. **Dado** o comando de ranking, **quando** executado, **então** o sistema consulta as três plataformas e devolve uma lista única ordenada por espectadores, com plataforma, canal, título, espectadores, idioma, horário de início e link.
2. A busca filtra pela categoria GTA VI na Twitch e na Kick e, no YouTube, pelo título: precisa citar GTA 6/VI **fora de hashtags** e, por padrão, **não** pode citar outro GTA (GTA 5/V, GTA Online, San Andreas), o que elimina lives de outros jogos que só usam `#gta6`. A opção `--mistas` desliga a segunda regra.
3. Filtros opcionais: plataforma, idioma, mínimo de espectadores e quantidade de resultados.
3b. O ranking pode mostrar, na mesma rodada, o **top mundial sem filtro** e o **top Brasil** (lives em português). Para o Brasil, o YouTube faz uma segunda busca regionalizada (`regionCode=BR`, `relevanceLanguage=pt`); quando a plataforma não informa o idioma, ele é estimado pelo título.
4. Se uma plataforma falhar ou estiver sem credencial, o ranking sai com as demais e informa qual faltou; nunca falha por inteiro.
5. Modo contínuo: repetir a cada N segundos e salvar cada rodada (histórico para ver quem está subindo).
6. O ranking só **sugere** canais; gravar um canal continua exigindo que ele esteja na allowlist (US1.4, Art. III).

### US1c — Lista de vigia de streamers (P1, prazo 18/11 08:00)

Como operador, quero acompanhar uma lista fixa de streamers grandes e ser avisado no instante em que cada um entra ao vivo em GTA VI, porque os primeiros clipes de cada um são os que mais performam. Vários streamers brasileiros vão começar em 18/11 às 08:00 (BRT) usando o horário da Nova Zelândia.

**Critérios de aceite**
1. A lista vive num arquivo editável (`config/vigia.yaml`) com, por streamer: nome, canais no YouTube (ID), Twitch e Kick (login), permissão para clipar (`sim`/`nao`/`verificar`) e uma nota.
2. A cada rodada, cada streamer aparece com o estado em cada plataforma: **ao vivo em GTA VI**, **ao vivo em outro jogo** (com o nome do jogo quando a plataforma informa), **agendada** (YouTube, com data e hora) ou **offline**; e o número de espectadores quando ao vivo.
3. Canal que não existe aparece como **não encontrado**, sem derrubar a vigia.
4. Quando um streamer **passa** a estar ao vivo em GTA VI, o sistema emite um alerta visível e sonoro uma única vez por transição.
5. Streamer com `permissao_clipar: nao` aparece marcado como **não clipar**.
6. Twitch e Kick: o estado "GTA VI" vem da categoria escolhida pelo streamer. YouTube: vem do título (GTA 6/VI fora de hashtags; a regra de "outro GTA" não se aplica aqui).
7. A vigia do YouTube usa no máximo ~3.500 unidades de cota por dia na configuração padrão.

### US2 — Detectar momentos marcantes (P1)

Como operador, quero que o sistema identifique sozinho os trechos com maior chance de viralizar, para que eu só olhe o que importa.

**Critérios de aceite**
1. O sistema avalia continuamente, para cada live, sinais de: velocidade do chat, termos de reação no chat (ex.: `KKKK`, `LUL`, `CLIP`, `OMG`, emotes configurados), volume/picos de áudio e variação de espectadores.
2. Quando a pontuação combinada passar do limiar configurado, um **candidato** é criado com horário de pico, pontuação e a contribuição de cada sinal.
3. Dois candidatos da mesma live a menos de `min_gap_seconds` (padrão 45 s) são fundidos em um.
4. No conjunto de avaliação rotulado, o detector atinge **precisão ≥ 0,5** e **recall ≥ 0,7** no limiar padrão (ver §7).
5. O operador pode marcar manualmente um momento ("clipar agora") numa live monitorada, e isso cria um candidato com pontuação máxima.

### US3 — Gerar o clipe pronto para Shorts/Reels/TikTok (P1)

Como operador, quero receber o clipe já cortado, vertical e legendado, para publicar sem abrir um editor.

**Critérios de aceite**
1. Para cada candidato, o sistema gera em até **90 s** (sem GPU: até 180 s):
   - `original.mp4`: corte horizontal na resolução da ingestão, janela `[pico − pre_roll, pico + post_roll]` (padrão −25 s / +10 s, máximo 60 s).
   - `vertical.mp4`: 1080×1920, layout configurável por canal (gameplay centralizado; ou facecam em cima + gameplay embaixo).
   - `subs.srt`: legenda em pt-BR (ou no idioma detectado da live).
   - `thumb.jpg`: quadro do pico.
2. A versão vertical tem legenda queimada e o crédito `@canal · Twitch/YouTube` visível durante todo o clipe.
3. O sistema sugere 3 títulos e hashtags para o clipe.
4. O clipe nunca começa ou termina no meio de uma palavra quando houver transcrição (ajuste de até ±2 s nas bordas).

### US4 — Revisar e aprovar a fila (P1)

Como revisor, quero uma fila em que eu veja, aprove, ajuste ou descarte candidatos rapidamente.

**Critérios de aceite**
1. A fila mostra os candidatos ordenados por pontuação × recência, com player, canal, horário, pontuação e quais sinais dispararam.
2. Ações: **aprovar**, **descartar**, **ajustar bordas** (±5 s por clique, re-renderiza), **editar título**, **trocar layout**.
3. Todas as ações têm atalho de teclado (ex.: `A` aprovar, `D` descartar, `←/→` ajustar).
4. Dois revisores ao mesmo tempo não pegam o mesmo candidato (trava por candidato com expiração).
5. Candidatos não revisados em `review_ttl_minutes` (padrão 120) expiram e saem da fila (continuam no histórico).

### US5 — Exportar clipes aprovados (P1)

Como operador, quero que os clipes aprovados fiquem prontos num lugar previsível, com tudo que preciso para postar.

**Critérios de aceite**
1. Ao aprovar, o sistema copia para `exports/AAAA-MM-DD/<canal>_<hora>_<id>/` os arquivos do clipe e um `meta.json` com título, hashtags, crédito, link da origem e horário.
2. Opcional (P2): envia uma notificação (Discord/Telegram webhook) com a prévia e o link para a pasta.

### US6 — Publicar automaticamente após aprovação (P2)

Como operador, quero que um clipe aprovado possa ser enviado direto para YouTube Shorts.

**Critérios de aceite**
1. Só clipes aprovados podem ser publicados (constituição, Art. II).
2. A publicação usa a conta autorizada pelo operador via OAuth e inclui na descrição o crédito e o link da live original.
3. Falhas de envio ficam visíveis na fila com opção de tentar de novo.

### US7 — Pedido de remoção (P2)

Como streamer de origem, quero que meus clipes sejam removidos se eu pedir.

**Critérios de aceite**
1. Um comando `clipper denylist add <canal>` para imediatamente a gravação do canal, apaga buffer e candidatos não publicados, e lista os clipes já publicados para remoção manual.

### US8 — Painel de saúde (P2)

Como operador, quero ver de relance o estado do sistema no dia do lançamento.

**Critérios de aceite**
1. Página `/status` com: lives monitoradas, uso de disco do buffer, CPU/GPU, fila de render, candidatos/hora, taxa de aprovação, erros recentes por tipo.

### US9 — Ajuste do detector por aprendizado (P3)

Como operador, quero que as aprovações/descartes melhorem o detector ao longo do tempo. *(Fora do MVP; registrar dados agora para permitir depois.)*

## 4. Requisitos funcionais

| ID | Requisito | US |
|---|---|---|
| FR-001 | O sistema DEVE consultar periodicamente (≤ 30 s) as lives na categoria GTA VI da Twitch para os canais da allowlist. | US1 |
| FR-002 | O sistema DEVE consultar as lives do YouTube dos canais da allowlist respeitando a cota diária da API (ver research R3). | US1 |
| FR-003 | O sistema DEVE manter um buffer em anel de vídeo+áudio por live com duração configurável (padrão 10 min). | US1 |
| FR-004 | O sistema DEVE recuperar-se sozinho de quedas de ingestão (reconexão com backoff, até 10 tentativas). | US1 |
| FR-005 | O sistema DEVE ler o chat de cada live monitorada em tempo real. | US2 |
| FR-006 | O sistema DEVE calcular, a cada 1 s, uma pontuação por live combinando os sinais habilitados com pesos configuráveis. | US2 |
| FR-007 | O sistema DEVE registrar cada candidato com a decomposição da pontuação por sinal. | US2 |
| FR-008 | O sistema DEVE permitir disparo manual de candidato por live. | US2 |
| FR-009 | O sistema DEVE cortar o trecho do buffer sem recodificar quando possível e recodificar apenas para a versão vertical. | US3 |
| FR-010 | O sistema DEVE transcrever o trecho e gerar legenda sincronizada. | US3 |
| FR-011 | O sistema DEVE gravar crédito ao canal de origem em todo vídeo vertical. | US3 |
| FR-012 | O sistema DEVE oferecer interface web local de revisão com as ações da US4. | US4 |
| FR-013 | O sistema NÃO DEVE publicar nem exportar para a pasta final nada que não tenha sido aprovado. | US4, US5 |
| FR-014 | O sistema DEVE gerar `meta.json` com o esquema em `contracts/clip-meta.schema.json`. | US5 |
| FR-015 | O sistema DEVE suportar allowlist e denylist por canal, editáveis em tempo de execução. | US1, US7 |
| FR-017 | O sistema DEVE gerar ranking unificado das lives de GTA VI por espectadores no YouTube, Twitch e Kick. | US1b |
| FR-018 | O sistema DEVE suportar a Kick como terceira plataforma de descoberta. | US1b |
| FR-019 | O revisor DEVE poder corrigir o texto da legenda antes de aprovar; o vertical é refeito com o texto corrigido, mantendo os tempos. | US3, US4 |
| FR-020 | O vertical DEVE trazer, abaixo do crédito ao streamer, a marca d'água do canal do operador (`MARCA_DAGUA`, padrão `@gtclipsbr` (o @grandtheftclipsBR já tinha dono no YouTube)), semitransparente e menor que o crédito, sem nunca substituí-lo. | US3 |
| FR-016 | O sistema DEVE persistir estado (lives, candidatos, decisões) para sobreviver a reinício sem perder a fila. | todas |

## 5. Requisitos não funcionais

| ID | Requisito | Meta |
|---|---|---|
| NFR-001 | Capacidade | ≥ 20 lives simultâneas em 1 máquina (8 núcleos, 32 GB RAM, GPU NVIDIA 8 GB) com ingestão em 720p30 |
| NFR-002 | Latência pico → candidato na fila | p95 ≤ 2 min (com GPU) |
| NFR-003 | Disco | Buffer ≤ 300 MB por live a 720p (10 min); alerta com 85 % do volume |
| NFR-004 | Disponibilidade | Rodar 48 h contínuas sem reinício manual |
| NFR-005 | Recuperação | Após `kill -9`, voltar ao estado anterior em ≤ 2 min, sem perder candidatos já criados |
| NFR-006 | Segurança | Interface de revisão só em `localhost` por padrão; acesso remoto exige token |
| NFR-007 | Custo de API | Zero chamadas pagas no MVP; uso de YouTube Data API dentro da cota gratuita padrão |
| NFR-008 | Idioma | Interface e documentação em pt-BR; legendas no idioma da live |

## 6. Casos de borda

- Live com **atraso/“stream delay”** alto: o chat reage antes do vídeo do buffer. → Compensar com `chat_offset_seconds` por canal (padrão 0; detectar automaticamente em P3).
- **Raid/host** que muda o conteúdo de repente: o canal sai da categoria → parar de gravar (FR-001).
- **Bot de chat** fazendo spam: ignorar mensagens de contas na lista de bots e mensagens repetidas idênticas do mesmo usuário em 5 s.
- **Música com copyright** na live: o clipe é sinalizado na revisão se o canal tiver `music_risk: true` (configurável); não tentamos identificar música no MVP.
- **Spoiler de história**: o revisor pode marcar `spoiler`, e o título sugerido ganha o prefixo `[SPOILER]`.
- **Live sub-only / restrita por idade**: não gravar (constituição, Art. IV.3).
- **Disco cheio**: pausar ingestão das lives de menor prioridade, nunca apagar candidatos pendentes.
- **Queda de internet**: todas as ingestões reconectam com backoff; candidatos em render continuam.
- **Pico de chat sem conteúdo** (ex.: sorteio, "F" coletivo): o peso de termos de reação é maior que o da velocidade pura; o revisor descarta o resto.
- **Mesmo momento em várias lives** (ex.: cena de abertura do jogo): agrupar candidatos de lives diferentes no mesmo minuto como "evento coletivo" para o revisor escolher o melhor.

## 7. Critérios de sucesso (mensuráveis)

| ID | Critério | Como medir |
|---|---|---|
| SC-001 | O operador publica ≥ 30 clipes aprovados nas primeiras 24 h | Contagem de `approved` em 19/11 |
| SC-002 | ≥ 40 % dos candidatos são aprovados | `approved / (approved + rejected)` |
| SC-003 | Tempo médio de revisão ≤ 20 s por candidato | Diferença entre `review_started_at` e `decided_at` |
| SC-004 | Precisão ≥ 0,5 e recall ≥ 0,7 no conjunto de avaliação | `tests/eval/` |
| SC-005 | Zero clipes publicados sem aprovação | Auditoria do log de publicação |
| SC-006 | Zero clipes sem crédito ao canal de origem | Verificação automática no render (teste de contrato) |

## 8. Fora do escopo (MVP)

- Upload para TikTok e Instagram (sem API pública simples para isso no prazo).
- Reconhecimento de música/Content ID.
- Edição avançada (zoom dinâmico, efeitos, memes sobrepostos).
- Multi-máquina / escalonamento horizontal.
- Detecção visual por IA (ex.: identificar explosões na tela). Avaliar em P3.

## 9. Premissas e dependências

- O operador tem uma conta de desenvolvedor Twitch (Client ID/Secret) e um projeto no Google Cloud com a YouTube Data API v3 habilitada.
- A categoria "Grand Theft Auto VI" existe na Twitch na data do lançamento; o `game_id` é resolvido por nome na inicialização.
- Os canais da allowlist autorizaram (ou têm política pública que permite) cortes do seu conteúdo. Ver `docs/compliance.md`.

## 10. Pontos a esclarecer

- `[PRECISA ESCLARECER: quais canais entram na allowlist inicial? Sugestão: 20–40 canais BR + 10 internacionais grandes]`
- `[PRECISA ESCLARECER: o MVP roda em máquina local do operador ou em VPS com GPU?]`
- `[PRECISA ESCLARECER: destino principal da publicação — YouTube Shorts do operador, TikTok manual, ou ambos?]`
- `[PRECISA ESCLARECER: idioma das legendas quando a live é em inglês — manter inglês ou traduzir para pt-BR?]`

## 11. Revisão e aceite

- [ ] Nenhum detalhe de implementação na spec
- [ ] Todos os requisitos testáveis e sem ambiguidade
- [ ] Critérios de sucesso mensuráveis
- [ ] Todos os `[PRECISA ESCLARECER]` resolvidos
- [ ] Aprovada por: ______ em ____
