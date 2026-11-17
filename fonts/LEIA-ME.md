# Fontes locais (não versionadas)

Coloque aqui o arquivo da fonte da legenda no estilo GTA, por exemplo `pricedown bl.otf`
(Pricedown Black, da Typodermic, em https://www.dafont.com/pricedown.font).

- O clipador procura qualquer `.otf`/`.ttf` com "pricedown" no nome nesta pasta (ou instalada no Windows).
- Sem a fonte, a legenda usa Impact.
- `LEGENDA_FONTE=C:\caminho\da\fonte.otf` no `.env` força outra fonte.

**Licença:** a Pricedown Black é gratuita para vídeo renderizado (Typodermic Desktop License), mas o
arquivo da fonte não pode ser redistribuído. Por isso esta pasta está no `.gitignore`: nunca suba a fonte
para o GitHub.
