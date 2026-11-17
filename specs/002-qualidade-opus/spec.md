# Spec 002 — Qualidade de corte estilo Opus Clip

| Campo | Valor |
|---|---|
| **Status** | Aprovada pelo operador em 17/11/2026 (pedido direto; padrões abaixo decididos por ele ou assumidos e marcados) |
| **Depende de** | [001-clipador-mvp](../001-clipador-mvp/spec.md) (captura, detecção, vertical, revisão) |
| **Backup antes da mudança** | branch `backup/pre-fase-d` no GitHub e `gta6-clipper-BACKUP-2026-11-17.zip` no PC do operador |

## 1. Contexto

O MVP já acha as lives com mais engajamento, detecta picos e entrega um vertical com câmera em cima, jogo embaixo,
legenda e crédito. O operador quer o acabamento das ferramentas pagas de corte (referência: Opus Clip e a skill
pública "Clipper do GTA 6" do Davi Xavier), **sem** pagar por minuto e **sem** perder o controle: tudo roda no PC
dele e nada é publicado sem aprovação (constituição, Art. II).

## 2. Personas

- **Operador** (dono dos canais de cortes): aprova, ajusta e posta. Não é programador.
- **Espectador do feed** (TikTok, Reels, Shorts): decide em 1–2 s se para de rolar.

## 3. Histórias

### US10 — Enquadramento que acompanha o rosto (P1)
**Dado** um trecho com o streamer em cena, **quando** o vertical é gerado, **então** o recorte da câmera acompanha
o rosto suavemente (sem tremer), mantendo-o centralizado; em live só de câmera (sem jogo), o vídeo inteiro vira 9:16
seguindo o rosto.

### US11 — Legenda dinâmica palavra por palavra (P1)
**Dado** a fala transcrita, **quando** o vertical é gerado, **então** a legenda aparece em blocos curtos com a palavra
falada no momento destacada (cor e leve "pulo"), palavras-chave (gírias de reação, nomes do jogo, números) em cor de
destaque e um emoji contextual ocasional sobre a legenda.

### US12 — Gancho nos primeiros segundos (P1)
**Dado** um corte, **quando** ele começa, **então** um título curto de gancho (maiúsculas, caixa de alto contraste)
aparece nos primeiros segundos. O operador pode editar o texto.

### US13 — Nota de viralidade e curadoria (P1)
**Dado** um corte pronto, **quando** ele entra na fila, **então** recebe uma nota de 0 a 99 com o porquê, a fila é
ordenada pela nota, e cortes que começam com enrolação ou não têm fala útil recebem nota baixa. Quando houver IA
disponível (local ou por chave do operador), ela lê a fala e sugere nota, título e o melhor início/fim.

### US14 — Corte no ponto certo (P1)
**Dado** a fala com tempos por palavra, **quando** o vertical é gerado, **então** ele começa no início de uma frase
(nunca no meio de palavra, sem "é…", "então…" na abertura) e termina logo depois da reação.

### US15 — Limpeza de fala (P2)
**Dado** um corte, **quando** o operador liga "tirar pausas", **então** silêncios longos são removidos (cortes secos
sincronizados com a legenda) e o áudio recebe redução leve de ruído.

### US16 — Identidade visual (brand kit) (P1)
**Dado** o arquivo de identidade do canal, **quando** qualquer corte é gerado, **então** fonte, cores, tamanhos,
gancho, emojis, marca d'água e posição seguem esse arquivo, sem mexer em código.

### US17 — Editor na página de aprovação (P1)
**Dado** um corte na fila, **quando** o operador ajusta início/fim, texto do gancho, texto da legenda, layout,
emojis ou pausas e pede para refazer, **então** o vertical é refeito com as escolhas e volta para a fila.

### US18 — Duas versões de cada corte (P1)
**Dado** um corte com a câmera do streamer, **quando** o vertical é gerado, **então** saem duas versões: câmera em
cima e jogo embaixo, e o jogo inteiro no meio com fundo desfocado (legenda na faixa de baixo). Na revisão o operador
vê as duas e aprova uma ou ambas. Pedido do operador em 17/11, com print de referência.

### US19 — Análise de viralidade em quatro notas (P1)
**Dado** um corte, **quando** ele entra na fila, **então** o painel mostra a nota total (0–99) e quatro notas de 0 a 25 —
**Gancho**, **Engajamento**, **Valor** e **Compartilhamento** — mais o tipo de gancho (pergunta, humor, reação,
descoberta, fala), a relevância (%), um título curto, o horário do trecho na live, a duração e a transcrição.
Com IA disponível, ela dá as quatro notas; sem IA, regras locais. Referência: painel do Opus Clip enviado pelo
operador em 17/11.

## 4. Requisitos

| ID | Requisito | US |
|---|---|---|
| FR-021 | O recorte da câmera DEVE seguir o rosto com suavização (sem saltos perceptíveis) e zona morta. | US10 |
| FR-022 | Live só de câmera DEVE virar 9:16 de tela cheia seguindo o rosto. | US10 |
| FR-023 | A legenda DEVE destacar a palavra falada no momento, em blocos de até 3 palavras. | US11 |
| FR-024 | Palavras-chave DEVEM ganhar cor de destaque configurável. | US11 |
| FR-025 | Emojis contextuais DEVEM ser no máximo 1 a cada 4 s e desligáveis. | US11 |
| FR-026 | O gancho DEVE aparecer nos primeiros segundos (duração configurável) e ser editável. | US12 |
| FR-027 | Todo corte DEVE ter nota 0–99 com motivo; a fila DEVE ordenar pela nota. | US13 |
| FR-028 | Sem IA disponível, a nota DEVE vir de regras locais (sinais da live + fala). | US13 |
| FR-029 | O vertical DEVE começar em início de frase e terminar após a reação, dentro do trecho gravado. | US14 |
| FR-030 | "Tirar pausas" DEVE remover silêncios acima do limite mantendo legenda sincronizada. | US15 |
| FR-031 | Identidade visual DEVE vir de um arquivo de configuração com padrões seguros. | US16 |
| FR-032 | O editor DEVE refazer o vertical sem transcrever de novo. | US17 |
| FR-033 | Corte com facecam DEVE sair em duas versões (câmera em cima e fundo desfocado), configurável. | US18 |
| FR-034 | A aprovação DEVE permitir escolher a versão (uma ou ambas); o editor refaz todas. | US18 |
| FR-035 | Todo corte DEVE ter Gancho, Engajamento, Valor e Compartilhamento (0–25 cada); a nota total é a soma (limitada a 99). | US19 |
| FR-036 | O painel DEVE mostrar tipo de gancho, relevância, título curto, horário, duração e transcrição. | US19 |
| NFR-005 | Render de um corte de 35 s no notebook (4 threads) ≤ 3 min incluindo transcrição. | todas |
| NFR-006 | Nenhum recurso novo pode depender de serviço pago; IA externa é opcional. | US13 |

Mantidos: FR-011/Art. III (crédito sempre presente, nunca coberto pelo gancho/emoji), FR-013/Art. II (nada publicado
sem aprovação), FR-020 (marca d'água do operador).

## 5. Casos de borda
- Nenhum rosto encontrado → enquadramento fixo atual (sem acompanhar).
- Dois rostos (dupla) → segue o maior/mais central; divisão de tela fica fora de escopo (§7).
- Fala vazia ou só ruído → sem legenda, nota baixa com motivo "sem fala".
- Fonte sem algum acento → o sistema troca a letra por outra fonte (aceito).
- Operador corta o início depois do fim → editor recusa com mensagem.
- IA externa fora do ar ou lenta → nota local, sem travar a fila.

## 6. Critérios de sucesso
- Em 10 cortes reais, o rosto fica dentro do terço central em ≥ 90% dos quadros (amostragem).
- 0 cortes começando no meio de palavra nos 10 cortes do ensaio.
- Operador consegue corrigir legenda, gancho e início/fim de um corte em menos de 1 min.

## 7. Fora de escopo (por ora)
- B-roll gerado por IA (não combina com gameplay e custaria GPU/serviço pago).
- Tela dividida automática entre duas pessoas falando (raro em live de GTA).
- Postagem automática (Art. II; ver discussão de 17/11 — aprovar continua manual).
- Seguir objetos do jogo (o personagem do GTA já fica no centro da tela na terceira pessoa).
- Detectar momentos pela fala da live inteira em tempo real (hoje a captura é por chat e volume; a análise em quatro
  notas vem depois do corte). Fica como próxima fase.

## 8. Decisões assumidas (o operador pode mudar)
- Emojis ligados por padrão; "tirar pausas" desligado por padrão (em gameplay, silêncio com ação é conteúdo).
- Gancho por 3,5 s no começo, não o vídeo inteiro.
- IA de curadoria: usa a chave `ANTHROPIC_API_KEY` se existir, senão um modelo local do Ollama se estiver rodando,
  senão regras locais.
