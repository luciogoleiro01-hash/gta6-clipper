"""Tipos compartilhados da descoberta de lives (US1, US1b)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Protocol


class PlatformError(Exception):
    """Falha ao consultar uma plataforma (rede, HTTP, formato inesperado)."""


class MissingCredentials(PlatformError):
    """Credencial da plataforma não configurada."""


@dataclass(frozen=True)
class LiveStream:
    platform: str  # twitch | youtube | kick
    channel_id: str
    login: str
    display_name: str
    title: str
    viewers: int
    url: str
    language: str | None = None
    started_at_ms: int | None = None
    thumbnail: str | None = None
    stream_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class StreamSource(Protocol):
    platform: str

    async def top(self, limit: int) -> list[LiveStream]: ...


def iso_to_ms(value: str | None) -> int | None:
    """Converte ISO 8601 (com Z ou offset) para ms UTC; None se ausente ou inválido."""
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def is_gta6_category(name: str | None) -> bool:
    """Categoria da Twitch/Kick é GTA VI? Aceita sufixos como 'Grand Theft Auto VI (GTA)'."""
    if not name:
        return False
    base = re.sub(r"\s*\([^)]*\)\s*$", "", name).casefold().strip()
    return base in {"grand theft auto vi", "grand theft auto 6", "gta vi", "gta 6"}


_NO_LANG = {"zxx", "und", "mul", ""}
_LANG_NAMES = {"portuguese": "pt", "português": "pt", "english": "en", "spanish": "es", "español": "es"}


def short_lang(value: str | None) -> str | None:
    """`pt-BR` → `pt`; `Portuguese` → `pt`; `zxx`/`und` (sem idioma) → None."""
    if not value:
        return None
    v = value.strip().lower()
    if v in _LANG_NAMES:
        return _LANG_NAMES[v]
    code = v.split("-")[0].split("_")[0]
    return None if code in _NO_LANG else code


_PT_HINTS = re.compile(
    r"(ç|ã|õ|\b(ao vivo|jogando|lançamento|amanhã|hoje|pra|você|vocês|não|tá|galera|primeira|"
    r"jogo|chegou|brasil|br|pt-br|ptbr|meu|minha|com os inscritos|zerando)\b)",
    re.IGNORECASE,
)
_ES_HINTS = re.compile(r"(ñ|¿|¡|\b(mañana|hoy|en vivo|jugando|nuevas?|queda|el|los|las|para el)\b)", re.IGNORECASE)


def guess_lang_from_title(title: str) -> str | None:
    """Palpite barato de idioma pelo título, usado só quando a plataforma não informa.

    Devolve `pt` com 2+ pistas de português e nenhuma pista mais forte de espanhol; senão None.
    """
    pt = len(_PT_HINTS.findall(title))
    es = len(_ES_HINTS.findall(title))
    return "pt" if pt >= 2 and pt > es else None
