# 014 — Gravar os mais assistidos do Brasil

## Por quê
22/11: o operador ligou o ao vivo e só o Skorpion (102 espectadores) foi gravado, enquanto Lives em alta mostrava
LOUD Coringa (97 mil), paulinholokobr na Kick (46 mil), coringa na Kick (39 mil)… O modo automático escolhia os mais
assistidos **da lista de streamers**, e a lista tinha 10 nomes; a conta da Kick do Paulinho nem estava cadastrada.
E a gravação do Skorpion falhava: o streamlink respondia "We're experiencing technical difficulties / No playable
streams" no YouTube.

## O que muda
1. **Modo "Mais assistidos do Brasil"** (o padrão agora): ao ligar, pega o topo de Lives em alta (Brasil) e grava
   os N primeiros (N = lives ao mesmo tempo). Confere o ranking de novo a cada hora (cada busca gasta ~200 unidades
   da cota diária de 10 mil do YouTube).
2. **Art. III.3**: só se grava quem está na lista. Quem estiver no topo e não estiver na lista entra nela sozinho com
   `permissao_clipar: verificar` e uma nota com a data. Quem está com `nao` nunca é gravado.
3. **Mesma pessoa, outra plataforma**: a conta nova vai para o cadastro que já existe (paulinholokobr na Kick →
   "Paulinho o LOKO"; "coringa" na Kick → "LOUD Coringa"), e a pessoa ocupa uma vaga só.
4. **YouTube com duas ferramentas**: se o streamlink cair logo de cara, a próxima tentativa usa o yt-dlp (e vice-versa).
   O erro mostrado no cartão é o da última tentativa, não mais o da primeira para sempre.
5. "Lista de streamers" virou "Minha lista" (o modo de antes, que continua igual).
6. **Mundo ou só Brasil** (20h03): o operador quer os 3 mais assistidos de todos. Padrão: ranking do mundo, 3 lives.
   Live em outra língua entra com `idioma` e sai com a legenda traduzida (a lista de idiomas passou de 3 para 14).
7. **Excluir em Postar**: "Não vou postar: excluir" apaga a cópia aprovada, o texto e os arquivos do corte.
