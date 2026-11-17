# Conformidade, direitos e boas práticas

> Este documento não é aconselhamento jurídico. Ele organiza o que o projeto faz para reduzir riscos; em caso de dúvida, consulte um advogado.

## 1. O conteúdo não é nosso

Lives e VODs pertencem aos streamers. O jogo pertence à Rockstar Games/Take-Two. Canais de cortes existem num acordo informal com os streamers, e esse acordo depende de crédito, de levar audiência de volta e de respeitar pedidos de remoção.

## 2. O que o sistema garante (constituição, Art. III)

| Garantia | Como |
|---|---|
| Só canais autorizados | `allowlist` com campo `permission_note` obrigatório |
| Crédito visível | `drawtext` com `@canal · Plataforma` em todo vídeo vertical; render falha sem crédito |
| Link para a origem | `meta.json` → `source.stream_url` / `vod_url`; descrição sugerida inclui o link |
| Remoção rápida | `clipper denylist add` |
| Sem publicação automática sem revisão | Art. II |

## 3. Como obter autorização

1. **Política pública:** muitos streamers dizem no painel da Twitch, na descrição do YouTube ou no Discord que liberam cortes (às vezes com regras: crédito, link, sem monetizar). Salve o link/print em `permission_note`.
2. **Pedido direto:** mensagem curta pelo Discord/e-mail comercial. Modelo:

   > Oi, [nome]! Tenho um canal de cortes de GTA 6 e queria pedir permissão para postar clipes curtos das suas lives no lançamento, sempre com seu @ no vídeo e link da live na descrição. Se preferir que eu não poste, é só avisar que tiro tudo. Valeu!

3. **Programas oficiais de clipadores:** alguns streamers têm programas próprios (com divisão de receita). Prefira esses quando existirem.

## 4. Termos das plataformas (pontos de atenção)

- **Twitch:** clipes oficiais (botão Clip / API Create Clip) são a forma prevista pela plataforma; o projeto usa esse caminho em P2 (R5). Baixar e republicar fora da Twitch depende da autorização do streamer.
- **YouTube:** reutilizar conteúdo de terceiros sem transformação ou autorização pode gerar reivindicação de direitos autorais ou desmonetização. A política de "conteúdo reutilizado" do Programa de Parcerias também se aplica a canais de cortes.
- **Rockstar/Take-Two:** a Rockstar historicamente permite vídeos de gameplay, mas tem política própria sobre uso comercial e vazamentos. Nunca publique material vazado ou anterior ao lançamento.
- **Música:** lives com música de fundo licenciada são o motivo mais comum de remoção de cortes. Use a flag `music_risk` por canal.
- **APIs:** respeitar cotas e limites (Art. IV); não usar várias chaves para burlar cota.

Releia os termos atuais de cada plataforma antes do lançamento; eles mudam.

## 5. Dados pessoais

- O chat contém nomes de usuário. O sistema guarda só contagens e termos agregados por segundo, não as mensagens, salvo `debug.persist_signals`.
- Fixtures de teste com chat real devem ter usuários anonimizados (T016).

## 6. Checklist antes de publicar

- [ ] Canal está na allowlist com `permission_note` preenchido
- [ ] Crédito aparece no vídeo
- [ ] Link da live está na descrição
- [ ] Sem música de terceiros evidente
- [ ] Título não engana (sem clickbait que distorça o que aconteceu)
- [ ] Spoiler marcado, se houver
