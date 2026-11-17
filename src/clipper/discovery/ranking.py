"""Ranking unificado das lives (US1b, FR-017). Uma fonte com erro não derruba as outras."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import LiveStream, StreamSource


@dataclass
class RankResult:
    streams: list[LiveStream]                      # top `limit` depois dos filtros
    errors: dict[str, str] = field(default_factory=dict)
    per_platform: dict[str, int] = field(default_factory=dict)
    all_streams: list[LiveStream] = field(default_factory=list)  # tudo, sem filtros, ordenado

    def top_language(self, lang: str, limit: int) -> list[LiveStream]:
        return [s for s in self.all_streams if s.language == lang][:limit]


def _source_name(src: StreamSource) -> str:
    return getattr(src, "name", None) or src.platform


async def rank(
    sources: Iterable[StreamSource],
    limit: int = 20,
    min_viewers: int = 0,
    languages: set[str] | None = None,
    per_source_limit: int | None = None,
) -> RankResult:
    sources = list(sources)
    fetch = per_source_limit or max(limit, 25)
    results = await asyncio.gather(*(s.top(fetch) for s in sources), return_exceptions=True)
    seen: dict[str, LiveStream] = {}
    errors: dict[str, str] = {}
    counts: dict[str, int] = {}
    for src, res in zip(sources, results, strict=True):
        name = _source_name(src)
        if isinstance(res, BaseException):
            errors[name] = str(res) or type(res).__name__
            continue
        counts[name] = len(res)
        for s in res:  # a mesma live pode vir de duas buscas (ex.: YouTube mundial e Brasil)
            if s.url not in seen or s.viewers > seen[s.url].viewers:
                seen[s.url] = s
    merged = sorted(seen.values(), key=lambda s: s.viewers, reverse=True)
    filtered = merged
    if min_viewers:
        filtered = [s for s in filtered if s.viewers >= min_viewers]
    if languages:
        filtered = [s for s in filtered if (s.language or "") in languages]
    return RankResult(streams=filtered[:limit], errors=errors, per_platform=counts, all_streams=merged)
