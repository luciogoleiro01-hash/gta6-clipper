# Spec 008 — Streamer em outro idioma com legenda traduzida

## Contexto
O operador quer clipar streamers gringos (ex.: IShowSpeed, em inglês) para o público brasileiro. Hoje a fala é
transcrita só em português e a legenda está desligada no estilo KaBuM. Além disso, a grade "Quem gravar agora"
só mostra quem está ao vivo em GTA VI, e o operador não entendia por que "até 3" gravava 2.

## Histórias
- **US1 (P1)** Dado um streamer marcado com idioma inglês, quando um clipe dele é cortado, então o vertical sai com
  legenda em português do Brasil, no tempo da fala, mesmo com a legenda desligada no Visual do canal.
- **US2 (P1)** Dado que não há IA disponível, quando o clipe é feito, então a legenda sai no idioma original e o
  editor avisa como ligar a tradução.
- **US3 (P2)** Dado o modo ao vivo ligado, quando alguém da lista não está em GTA VI, então a grade mostra o nome
  desmarcável com o motivo (fora do ar, outro jogo, agendada, não conferido).
- **US4 (P2)** Na página Streamers o operador escolhe o idioma da live de cada streamer.

## Requisitos
- FR-801 Idioma por streamer na lista de vigia: pt (padrão), en, es.
- FR-802 Transcrição no idioma da live; tradução frase a frase para pt-BR coloquial, com a mesma IA da curadoria
  (Claude com chave ou Ollama local). Título, gancho e capa usam o texto traduzido.
- FR-803 O editor mostra que a legenda foi traduzida e o texto original; o operador revisa antes de aprovar (Art. II).
- FR-804 Sistema mostra qual IA está ativa e como instalar o Ollama de graça.
- NFR-801 Só texto vai para a IA, nunca vídeo. Crédito ao streamer inalterado (Art. III).

## Fora de escopo
Dublagem; tradução do chat; idiomas além de en/es.
