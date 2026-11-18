# 007 — Correções do ao vivo, escolha de streamers e padrão viral (18/11/2026, tarde)

Relato do operador: não cortava nada mesmo ligado; Kick com "Buffer 0:00" e "sem chat"; queria escolher quem gravar;
edição do título se perdia; títulos, legendas e hashtags fracos (0–4 visualizações); capas no estilo KaBuM.

## Causas e correções
- **Nada cortado:** a sessão nova reaproveitava `run_1`, relia 5 h de segmentos velhos (travando a análise das duas
  lives) e ignorava os segmentos novos, que tinham os mesmos nomes. Agora cada sessão tem pasta própria, as sobras
  são apagadas ao começar e só segmentos dos últimos 90 s são medidos.
- **Kick:** chat lido pelo websocket público (Pusher). Se o chat não chegar em 3 min, a live passa a usar só o
  volume com limite 0,55 (antes 0,70, quase inatingível).
- **Escolha de streamers (US70):** o operador marca quem gravar entre os que estão ao vivo; vale na hora.
- **Editor (US71):** trocar de aba não apaga o que foi digitado; o título do post é mantido.
- **Padrão viral (US72):** gancho e títulos descrevem o momento (tipo detectado na fala e no chat), com o nome do
  streamer e "GTA 6" no começo; poucas hashtags; pergunta para puxar comentário; crédito sempre (Art. III).
  Nunca um pedaço de fala com reticências. Os títulos sem IA são neutros para não prometer o que não aconteceu.
- **Capa (US73):** quadro do próprio vertical, com o rosto mais nítido e expressivo, fora da abertura e do zoom.
- **Vídeo:** a base da câmera (faixas de "último sub", metas) fica de fora; "GTA 6" nunca quebra de linha.
