# 013 — Aplicativo de PC

## Por quê
O operador não quer abrir vários .bat nem deixar uma janela preta aberta. Quer um ícone que abre o programa, como um
aplicativo. Site na nuvem (Vercel e afins) não serve: o clipador grava lives por horas, usa ffmpeg, Whisper e a IA no
PC, e nada disso roda num serviço de site.

## Como funciona
1. **Atalho "GTA6 Clipper"** com ícone próprio. Abre sem janela preta (`pythonw`).
2. O programa liga o painel e abre uma **janela própria** (Edge ou Chrome no modo aplicativo, com perfil separado em
   `data/janela/`): sem barra de endereço e sem abas, com o ícone na barra de tarefas.
3. **Fechar a janela desliga tudo**, como fechar a janela preta fazia. Se o ao vivo estiver gravando, a janela avisa
   antes de fechar.
4. Clicar no ícone com o programa já aberto só abre a janela de novo, sem ligar um segundo painel.
5. **Sistema → Fechar o programa** desliga tudo pelo painel.
6. Sem Edge nem Chrome, abre no navegador padrão e o programa fica rodando até "Fechar o programa".

## Fora daqui
- Trocar os .bat de manutenção (atualizar, comparar modelos) por botões: próxima.
