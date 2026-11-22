# ADR 0004 — rclone para guardar os cortes aprovados no MEGA

- **Status:** aceito
- **Data:** 2026-11-22

## Contexto
O PC do operador não comporta muitos cortes (cada um tem ~100 MB) e ele quer baixar os aprovados de qualquer lugar,
como no OpusClip, sem pagar servidor.

A primeira escolha foi o Google Drive (15 GB grátis). Na implementação, o rclone avisou que o ID de aplicativo
compartilhado que ele usa para o Drive está sendo aposentado pelo Google em 2026: cada pessoa teria de criar um projeto
e uma credencial no Google Cloud. O operador preferiu o MEGA (20 GB grátis), que entra só com e-mail e senha.

## Decisão
Usar o **rclone** (programa livre, um executável só) com o remoto `mega`. O painel baixa o rclone sozinho para
`tools/rclone/` se ele não existir. A senha passa só pelo stdin de `rclone obscure` (nunca na linha de comando, onde
outros programas poderiam ler) e fica ofuscada em `data/nuvem/rclone.conf`, fora do git (Art. VIII.3). Se o login não
conferir, o arquivo é apagado na hora.

## Alternativas consideradas
| Opção | Prós | Contras |
|---|---|---|
| Google Drive pelo rclone | 15 GB, operador já usa Google | ID compartilhado aposentado em 2026: exige criar credencial no Google Cloud |
| API do MEGA direto em Python | Sem executável a mais | Bibliotecas Python do MEGA sem manutenção; criptografia própria do MEGA |
| TeraBox | 1 TB | Sem API oficial estável, velocidade limitada no plano grátis |

## Consequências
Quarta dependência de infraestrutura (além de ffmpeg, streamlink e yt-dlp), opcional: sem conectar, nada muda.
Trocar de nuvem depois é só trocar o tipo do remoto do rclone (o Drive volta a ser opção se o operador criar a
própria credencial).
