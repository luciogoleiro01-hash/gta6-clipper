# 011 — Tela Criar no estilo OpusClip

## Por quê

O operador pediu um painel "quase idêntico ao OpusClip, mas de graça". No OpusClip, antes de gerar os cortes, a pessoa
escolhe uma receita, o estilo da legenda e do gancho, e vê como fica passando o mouse. Aqui o visual ficava espalhado
na página "Visual do canal", em campos soltos de cor e número, sem ver o resultado.

## O que muda

1. **Estilos de legenda** (`LEGENDA_ESTILOS`): Amarelo com pulo, Uma por vez, Karaokê, Marca-texto, Palavras-chave
   e Limpo. Cada um é só um conjunto de campos da marca. Ganhou dois efeitos novos: marca-texto atrás da palavra
   falada (`legenda_marcador`) e legenda sem caixa alta (`legenda_maiusculas`).
2. **Estilos de gancho** (`GANCHO_ESTILOS`): Divisa, Título amarelo e Caixa (os que já existiam), agora com nome
   e descrição.
3. **Prévias reais**: ao passar o mouse num estilo, o painel toca 4 s de um corte do próprio operador renderizado
   com aquele estilo, pelo mesmo `render_plan` dos verticais. Ficam em `data/previas/`. A chave do cache inclui
   a marca atual, então mudar uma cor gera prévias novas. Sem corte com fala, o cartão mostra um desenho do estilo.
4. **Receitas**: 4 prontas e as do operador, salvas em `config/receitas.yaml`. Um clique aplica tudo na marca.
5. **Tela Criar**: de onde cortar, receitas, legendas, gancho, ajustes (spoiler, zoom, emojis, chat, limpeza de fala,
   seguir o rosto, capas), recorte (formato, duração, nota mínima, lives) e um resumo com "Ligar ao vivo".
7. **Descartar libera o disco**: cada corte ocupa ~100 MB (original + vertical + capas). Ao descartar, os
   arquivos são apagados e fica só o `.json` com as notas (serve para calibrar o detector). Em Sistema,
   "Liberar espaço" faz o mesmo com os descartados de antes.
6. **Tema escuro neutro**, como o OpusClip, mantendo o degradê da marca.

## Fora daqui (próximas)

- Página de cortes em grade por nota, com janela de detalhes (como "Meus projetos" do OpusClip).
- Editor por texto (apagar palavra corta o vídeo), "momentos a incluir" por pedido, formatos 1:1 e 16:9.
- B-roll: não entra (pouco valor para gameplay).

## Constituição

- Art. II: nada aqui exporta nem publica; a tela só muda o visual e liga a gravação.
- Art. III: as prévias usam o mesmo render, com o crédito ao streamer.
