"""Títulos, descrição e hashtags sugeridos (research R9, modo template)."""

from __future__ import annotations

import re

PLATFORM_LABEL = {"twitch": "Twitch", "youtube": "YouTube", "kick": "Kick"}


def streamer_name(label: str) -> str:
    """'Cross (YouTube)' → 'Cross'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()


def credit_text(label: str, platform: str) -> str:
    return f"@{streamer_name(label)} · {PLATFORM_LABEL.get(platform, platform)}"


def suggest(label: str, platform: str, source_url: str, transcript: str = "") -> dict[str, object]:
    nome = streamer_name(label)
    tag = "#" + re.sub(r"\W+", "", nome)
    falas = [f.strip() for f in re.split(r"[.!?]", transcript) if 8 <= len(f.strip()) <= 60]
    titulos = [
        f"{nome} NÃO ACREDITOU no que aconteceu no GTA 6 😱",
        f"{nome} perdeu a cabeça no GTA 6 😂",
        f"\"{falas[0]}\" — {nome} no GTA 6" if falas else f"O primeiro dia de {nome} no GTA 6 🔥",
    ]
    hashtags = ["#GTA6", "#GTAVI", "#GrandTheftAuto6", tag, "#shorts", "#cortes"]
    descricao = (f"{nome} jogando GTA 6 ao vivo.\n"
                 f"Créditos: {nome} ({PLATFORM_LABEL.get(platform, platform)}) — live completa: {source_url}\n"
                 + " ".join(hashtags))
    return {"titulos": titulos, "hashtags": hashtags, "descricao": descricao}
