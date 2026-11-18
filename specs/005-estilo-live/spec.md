# 005 — Estilo de live (referência: Shorts from Brazuka) e capas

## Contexto
O operador escolheu como referência os Shorts do canal Shorts from Brazuka (18/11/2026): câmera do streamer em
cima e jogo embaixo, título amarelo grande nos primeiros segundos com uma linha menor entre parênteses, e o chat
da live aparecendo por cima do jogo no lugar da legenda. Também pediu capas no estilo dos cortes de podcast.

## Histórias
- **US50 (P1)** Dado um corte de live com chat, quando o vertical é gerado, então as mensagens daquele trecho
  aparecem por cima do jogo, no tempo em que foram enviadas, como no chat da Twitch.
- **US51 (P1)** Dado um gancho, quando o vertical é gerado, então ele aparece grande em amarelo nos primeiros
  segundos, com a linha entre parênteses embaixo (se houver).
- **US52 (P1)** Dado um corte pronto, então existem duas capas: 1280×720 (YouTube) e 1080×1920 (TikTok), com o
  rosto do streamer recortado, o texto da capa e o nome do streamer.
- **US53 (P2)** O operador muda subtítulo, texto da capa e liga/desliga o chat no editor.

## Requisitos
- FR-500 O chat nunca cobre o crédito ao streamer (Art. III); a capa também traz o nome do streamer.
- FR-501 Bots, comandos, links e ofensas graves não vão para o vídeo; no máximo uma mensagem a cada 0,8 s.
- FR-502 Padrões novos em `config/marca.yaml`: versoes camera, legenda false, emojis false, chat true,
  gancho_estilo titulo, capa true. Tudo continua configurável no painel (Visual do canal).
- FR-503 Fontes incluídas só com licença livre (OFL).

## Fora de escopo
Cor de nome real da Twitch e emotes como imagem.
