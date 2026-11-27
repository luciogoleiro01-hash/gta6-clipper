# ADR 0005 — Cloudflare Tunnel para abrir o painel pela internet

- **Status:** aceito
- **Data:** 2026-11-26

## Contexto
O operador quer usar o clipador como um site, de qualquer lugar (celular, outro PC). O trabalho pesado (gravar,
ffmpeg, Whisper, Ollama) precisa continuar no PC dele: hospedar isso na nuvem custaria R$ 300–1.500/mês e a Vercel
não roda tarefas longas.

## Decisão
Usar o **cloudflared** (programa livre da Cloudflare, um executável) em modo *quick tunnel*: o painel ganha um endereço
`https://<nome>.trycloudflare.com` sem conta, sem domínio e sem abrir portas no roteador. O painel baixa o
cloudflared sozinho para `tools/cloudflared/`.

Quem chega pelo túnel (cabeçalho `CF-Connecting-IP`) **precisa entrar com senha**; a janela do aplicativo no próprio PC
continua sem senha. Sem senha definida, o acesso remoto fica bloqueado. A senha é guardada só como hash PBKDF2 em
`data/acesso.json` (fora do git, Art. VIII.3); a sessão é um cookie assinado, `HttpOnly`, `Secure`, de 30 dias.
Muitas senhas erradas seguidas travam o login por alguns minutos.

## Alternativas
| Opção | Prós | Contras |
|---|---|---|
| Túnel nomeado da Cloudflare | Endereço fixo | Exige conta e domínio próprio |
| Tailscale | Rede privada | Precisa instalar app em cada aparelho |
| Abrir porta no roteador | Sem programa extra | Inseguro, IP muda, nem todo provedor deixa |

## Consequências
Quinta dependência de infraestrutura, opcional (só liga se o operador ativar). O endereço do quick tunnel muda a cada vez
que o túnel liga; um endereço fixo exige migrar para túnel nomeado (domínio próprio).
