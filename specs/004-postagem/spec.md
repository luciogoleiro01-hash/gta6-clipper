# 004 — Postagem assistida (grátis)

## Contexto
O operador quer, depois de aprovar um corte, chegar à postagem no YouTube Shorts e no TikTok com um clique,
sem pagar serviço de terceiros. As APIs oficiais deixam os vídeos privados até uma auditoria que leva semanas;
os serviços já auditados são pagos. Esta feature fica no meio: o painel prepara tudo e quem publica é o operador,
na página oficial da rede.

## História
- **US30 (P1)** Dado um corte aprovado, quando o operador clica em "Abrir envio" de uma rede, então o texto daquela
  rede vai para a área de transferência, a página oficial de envio abre e o vídeo aprovado aparece selecionado numa
  pasta, pronto para arrastar.
- **US31 (P1)** Dado que publicou, quando o operador marca como postado (com o link, se quiser), então o corte deixa
  de contar como pendente para aquela rede.

## Requisitos
- FR-300 Só cortes aprovados aparecem em Postar e podem ser preparados (Art. II).
- FR-301 O texto de cada rede é editável e validado: título do YouTube até 100 caracteres sem `<` `>`,
  descrição até 5.000, legenda do TikTok até 2.200.
- FR-302 Todo texto sugerido mantém o crédito e o link da live do streamer (Art. III).
- FR-303 O clipador não envia nada às redes: não chama APIs de publicação.
- FR-304 O link marcado precisa ser do domínio da rede.

## Fora de escopo
Publicação automática por API (exige auditoria do Google/TikTok ou serviço pago); fica para uma spec futura.
