# 010 — Cortes fiéis: legenda, títulos, nota mínima e jogo de câmera (22/11/2026)

Relato do operador (38 cortes de 19/11, 35 descartados): vídeos sem legenda das falas; títulos "X não acreditou no
que viu" / "X riu muito" sem acontecer; nota mínima não funciona; jogo de câmera (corte para o rosto) só com o
Alanzoka. Referência de produto: OpusClip (legendas animadas, reframe, nota de viralidade, editor).

## Causas e correções
- **Sem legenda (T1000):** `marca.yaml` tinha `legenda: false` (estilo KaBuM de 18/11). Volta a `true`; o editor já
  tem Ajustes > Legenda para desligar por corte.
- **Títulos falsos (T1001):** o tipo do momento contava cada "KKKK" do chat; com o chat da Kick funcionando, os 38
  cortes viraram "risada". Agora a fala decide; o chat só reforça um assunto quando ≥ 25% das mensagens falam dele,
  e emoções (risada/susto) só pela fala. "mano"/"não" não disparam mais "susto". Títulos genéricos neutros (sem
  "pela primeira vez"); gancho de reserva "{NOME} NO GTA 6". Com título da IA, as alternativas são neutras e a
  pergunta do post é a da IA. O prompt proíbe inventar emoção que a fala não mostra.
- **Nota mínima (T1002):** comandos ("!sorteio") e ondas de cópia (mesmo texto sem reação, ≥ 4 usuários em 20 s)
  não contam na nota (aparecem no vídeo); sem chat vale a nota escolhida (antes 0,55 fixo); a nota muda com o ao
  vivo ligado (slider + `POST /api/painel/ao-vivo/limiar`).
- **Jogo de câmera (T1003):** a moldura da facecam não era achada quando o rosto é pequeno (coringa: rosto 47 px numa
  câmera de 480 px) e o recorte caía num quadradinho de 180×138; a busca agora alcança ~10 rostos. O zoom exigia
  câmera ≥ 300 px: câmera pequena ganha "punch-in" 1,6× na faixa de cima (nítido) e a grande segue em tela cheia;
  até 3 zooms por corte (picos do áudio). O título só sai durante o zoom de tela cheia.
- **Modelo da IA (T1004):** sem `OLLAMA_MODELO`, usa a lista testada (`MODELOS_PREFERIDOS`) em vez do último
  baixado; qwen3/deepseek-r1 rodam com `think: false`. `_claude/comparar_modelos.py` compara qwen2.5:7b × qwen3:14b
  nos cortes reais antes de trocar.

## Medido nos cortes reais
- Tipo do momento, 38 cortes: antes 38× "risada"; agora carro 9, mapa 5, dinheiro 3, bug 2, susto 2, polícia 1,
  assalto 1, realismo 1, neutro 14.
- Facecam: coringa 180×138 → 472×264 (moldura inteira); allanstag e IShowSpeed corretos.

## Próximas etapas (pedido do operador)
Interface no fluxo do OpusClip (tela inicial com link/ao vivo, cartões com nota, editor por texto, estilos de
legenda com prévia), "momentos a incluir" por prompt e proporções 9:16/1:1/16:9 — spec própria.
