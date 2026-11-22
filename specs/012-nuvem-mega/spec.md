# 012 — Cortes aprovados na nuvem (MEGA)

## Por quê
Cada corte ocupa ~100 MB e o PC do operador não aguenta guardar muitos. No OpusClip os cortes ficam num servidor e a
pessoa baixa quando quer. Aqui, de graça: o corte aprovado vai para o MEGA do próprio operador, 20 GB grátis (ADR 0004). O Google Drive foi
considerado, mas o acesso compartilhado do rclone ao Drive está sendo desligado em 2026.

## Como funciona
1. Em **Sistema → Nuvem**, o operador digita e-mail e senha do MEGA (e o código de 6 dígitos, se usa 2 etapas) e clica
   em **Conectar MEGA**. O painel baixa o rclone se precisar e confere o login. Nenhum .bat, nenhum terminal.
2. Ao **aprovar** um corte, os vídeos aprovados e o texto de postar sobem sozinhos para `GTA6 Clipper/<data>/` no MEGA.
   O painel mostra "no MEGA" no corte e o espaço usado.
3. Opção **Apagar do PC depois de enviar**: depois de subir, apaga a cópia aprovada e os arquivos do corte no PC
   (fica só o `.json`). Começa desligada.
4. Falhou o envio (sem internet, MEGA cheio)? O corte fica marcado com o erro e tem **Enviar de novo**.

## Regras
- Só sobe corte **aprovado** por uma pessoa (Art. II). Guardar no Drive do operador não é publicar.
- A senha nunca vai na linha de comando: passa pelo stdin de `rclone obscure` e fica ofuscada em `data/nuvem/`,
  fora do git (Art. VIII.3). Login errado não deixa nada salvo.

## Fora daqui
- Aplicativo de PC com janela própria e os .bat virando botões (spec 013).
