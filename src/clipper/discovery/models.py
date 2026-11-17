"""Tipos compartilhados da descoberta de lives (US1, US1b)."""

from __future__ import annotations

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


def short_lang(value: str | None) -> str | None:
    """`pt-BR` → `pt`; `English` não é código, devolve em minúsculas."""
    if not value:
        return None
    return value.split("-")[0].split("_")[0].lower()
