"""Ranking unificado das lives (US1b, FR-017). Uma plataforma com erro não derruba as outras."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import LiveStream, StreamSource


@dataclass
class RankResult:
    streams: list[LiveStream]
    errors: dict[str, str] = field(default_factory=dict)
    per_platform: dict[str, int] = field(default_factory=dict)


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
    merged: list[LiveStream] = []
    errors: dict[str, str] = {}
    counts: dict[str, int] = {}
    for src, res in zip(sources, results, strict=True):
        if isinstance(res, BaseException):
            errors[src.platform] = str(res) or type(res).__name__
            continue
        counts[src.platform] = len(res)
        merged.extend(res)
    if min_viewers:
        merged = [s for s in merged if s.viewers >= min_viewers]
    if languages:
        merged = [s for s in merged if (s.language or "") in languages]
    merged.sort(key=lambda s: s.viewers, reverse=True)
    return RankResult(streams=merged[:limit], errors=errors, per_platform=counts)
