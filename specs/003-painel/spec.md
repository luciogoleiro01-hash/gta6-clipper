# Spec 003 — Painel único (substitui os .bat)

| Campo | Valor |
|---|---|
| **Status** | Pedido do operador em 18/11/2026 11:56 ("um só, tipo um dashboard com todas as funcionalidades") |
| **Depende de** | 001 (captura, detecção, revisão) e 002 (qualidade de corte) |

## Contexto
Hoje o operador abre vários `.bat` (ranking, ao vivo, revisar, teste) e cada um é uma janela preta. Janelas pretas
congelam com um clique e não mostram bem o que está acontecendo. Ele quer **um atalho** que abra **um painel** no
navegador com tudo, com acabamento de produto profissional (referência de layout: Opus Clip).

## Histórias
- **US20 (P1)** Dado o atalho único, quando o operador abre, então o painel abre no navegador e mostra o resumo:
  o que está gravando, cortes novos, lives em alta.
- **US21 (P1)** Ligar e desligar o modo ao vivo pelo painel (lista de vigia ou links), ver cada live com estado,
  chat/min, nota atual e aquecimento, e cortar na hora com um botão.
- **US22 (P1)** Lista de clipes no estilo do Opus Clip (vídeo, título, análise, transcrição, ações) e editor
  completo (legenda com tempo, gancho, trecho, enquadramento).
- **US23 (P2)** Ranking de lives de GTA VI (mundo e Brasil) dentro do painel, com "gravar esta live".
- **US24 (P2)** Gerenciar a lista de streamers (adicionar, tirar, ver quem está ao vivo) sem editar arquivo.
- **US25 (P2)** Editar a identidade visual (marca.yaml) por formulário.
- **US26 (P3)** Página de sistema: chaves configuradas, ffmpeg, modelos, avisos.

## Requisitos
| ID | Requisito |
|---|---|
| FR-037 | Um comando/atalho sobe o painel (127.0.0.1 apenas) e abre o navegador. |
| FR-038 | O modo ao vivo roda dentro do painel; parar o painel para as gravações. |
| FR-039 | O painel mostra o registro de eventos (o que antes saía na janela preta). |
| FR-040 | Tudo que os .bat faziam fica acessível no painel; os .bat continuam funcionando. |
| FR-041 | Nenhuma ação do painel publica nada (Art. II); aprovar só copia para `data/aprovados`. |
| NFR-007 | Painel responde em < 300 ms com 2 lives gravando no notebook. |

## Fora de escopo
Postagem nas redes (próxima spec, com aprovação de um clique), contas e login no painel (só roda no próprio PC).
