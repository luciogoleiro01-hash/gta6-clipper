# 017 — O painel como site, acessível de qualquer lugar

## Por quê
O operador quer abrir o clipador como um site (celular, outro computador), sem pagar servidor (ADR 0005).

## O que muda
1. **Login**: quem acessa pela internet entra com senha. No próprio PC (janela do aplicativo) não pede senha.
   Sem senha definida, ninguém de fora entra. 5 senhas erradas seguidas travam por 5 minutos.
2. **Sistema → Acesso pela internet**: definir/trocar a senha, ligar/desligar o túnel, ver e copiar o endereço.
   O túnel liga sozinho junto com o programa se estiver ativado.
3. **Celular**: abaixo de 760 px o menu vira uma barra embaixo (estilo do Kept) e as telas viram uma coluna.

## Regras
- Senha só como hash; cookie assinado, HttpOnly, Secure (Art. VIII.3).
- Nada muda no Art. II: postar continua manual, agora também pelo celular.
