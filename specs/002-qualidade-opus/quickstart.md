# Quickstart — Fase D (qualidade estilo Opus)

1. Rode `instalar-windows.bat` (atualiza tudo; não precisa baixar nada novo além do que ele já baixa).
2. `uv run clipper doctor` deve mostrar: `Rosto: YuNet`, `Emojis: 23 disponíveis`, `Fonte da legenda: Pricedown Black`,
   `Identidade visual: marca.yaml ok` e a curadoria em uso.
3. `teste-vertical-gaules.bat` → cada linha mostra nota, layout e gancho.
4. `revisar.bat` → cartões ordenados pela nota. Abra **Editar corte** para mudar trecho, gancho, layout, emojis,
   pausas ou legenda e clique em **Refazer vídeo com estas escolhas**.
5. Visual do canal: edite `config/marca.yaml` (cores, tamanhos, gancho, emojis) e refaça o vertical.
6. IA de curadoria (opcional): `ANTHROPIC_API_KEY=` no `.env`, ou instale o Ollama e baixe um modelo
   (`ollama pull qwen3.5:9b`). `CURADORIA=desligada` volta para as regras locais.

Como voltar para antes da Fase D: o código anterior está na branch `backup/pre-fase-d` do GitHub e no
`gta6-clipper-BACKUP-2026-11-17.zip` em Documentos.
