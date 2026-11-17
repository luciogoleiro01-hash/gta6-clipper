"""Kick Public API (docs.kick.com): lives de uma categoria por espectadores (research R3b).

Requer um app criado em kick.com → Configurações → Desenvolvedor (client id/secret).
"""

from __future__ import annotations

import re
import time

import httpx

from .models import (
    LiveStream,
    MissingCredentials,
    PlatformError,
    guess_lang_from_title,
    is_gta6_category,
    iso_to_ms,
    short_lang,
)
from .watchlist import ChannelStatus


def _norm(name: str) -> str:
    """'Grand Theft Auto VI (GTA)' → 'grand theft auto vi'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).casefold().strip()


TOKEN_URL = "https://id.kick.com/oauth/token"
API = "https://api.kick.com/public/v1"


class KickDiscovery:
    platform = "kick"

    def __init__(
        self,
        client: httpx.AsyncClient,
        client_id: str,
        client_secret: str,
        category_name: str = "Grand Theft Auto VI",
        category_id: int | None = None,
    ) -> None:
        self._c = client
        self._id = client_id
        self._secret = client_secret
        self.category_name = category_name
        self.category_id = category_id
        self._token: str | None = None
        self._token_exp = 0.0

    async def _auth(self) -> dict[str, str]:
        if not (self._id and self._secret):
            raise MissingCredentials("KICK_CLIENT_ID/KICK_CLIENT_SECRET ausentes")
        if not self._token or time.time() > self._token_exp - 60:
            r = await self._c.post(TOKEN_URL, data={
                "grant_type": "client_credentials", "client_id": self._id, "client_secret": self._secret,
            })
            if r.status_code != 200:
                raise PlatformError(f"Kick: token recusado ({r.status_code})")
            body = r.json()
            self._token = body["access_token"]
            self._token_exp = time.time() + int(body.get("expires_in", 3600))
        return {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}

    async def _get(self, path: str, params: dict[str, object]) -> dict:
        r = await self._c.get(f"{API}{path}", params=params, headers=await self._auth())
        if r.status_code == 429:
            raise PlatformError("Kick: limite de requisições atingido (429)")
        if r.status_code != 200:
            raise PlatformError(f"Kick: {path} respondeu {r.status_code}")
        return r.json()

    async def resolve_category_id(self) -> int:
        if self.category_id:
            return self.category_id
        data = (await self._get("/categories", {"q": self.category_name})).get("data") or []
        wanted = _norm(self.category_name)
        exact = [c for c in data if str(c.get("name", "")).casefold().strip() == self.category_name.casefold()]
        # A Kick usa sufixos como "Grand Theft Auto VI (GTA)": compara sem o trecho entre parênteses,
        # mas exige o nome inteiro (não confunde "Grand Theft Auto V" com "VI").
        loose = [c for c in data if _norm(str(c.get("name", ""))) == wanted]
        pick = (exact or loose or [None])[0]
        if not pick:
            names = ", ".join(str(c.get("name")) for c in data[:5]) or "nenhuma"
            raise PlatformError(f"Kick: categoria '{self.category_name}' não encontrada (vistas: {names});"
                                " fixe kick_category_id")
        self.category_id = int(pick["id"])
        return self.category_id

    async def top(self, limit: int) -> list[LiveStream]:
        cat = await self.resolve_category_id()
        body = await self._get("/livestreams", {"category_id": cat, "sort": "viewer_count",
                                                "limit": max(1, min(100, limit))})
        out: list[LiveStream] = []
        for s in body.get("data") or []:
            slug = s.get("slug") or str(s.get("channel_id", ""))
            out.append(LiveStream(
                platform="kick",
                channel_id=f"kick:{s.get('broadcaster_user_id', slug)}",
                login=slug,
                display_name=slug,
                title=s.get("stream_title", ""),
                viewers=int(s.get("viewer_count", 0)),
                url=f"https://kick.com/{slug}",
                language=short_lang(s.get("language")) or guess_lang_from_title(s.get("stream_title", "")),
                started_at_ms=iso_to_ms(s.get("started_at")),
                thumbnail=s.get("thumbnail") if isinstance(s.get("thumbnail"), str) else None,
            ))
        out.sort(key=lambda s: s.viewers, reverse=True)
        return out[:limit]

    async def channel_status(self, slugs: list[str]) -> dict[str, ChannelStatus]:
        """Estado de canais específicos (US1c). 1 chamada por lote de 50 slugs."""
        out: dict[str, ChannelStatus] = {}
        slugs = list(dict.fromkeys(x.lower() for x in slugs))
        for i in range(0, len(slugs), 50):
            batch = slugs[i:i + 50]
            data = (await self._get("/channels", {"slug": batch})).get("data") or []
            by_slug = {str(c.get("slug", "")).lower(): c for c in data}
            for slug in batch:
                url = f"https://kick.com/{slug}"
                c = by_slug.get(slug)
                if c is None:
                    out[slug] = ChannelStatus("kick", slug, "not_found", url=url)
                    continue
                stream = c.get("stream") or {}
                cat = (c.get("category") or {}).get("name")
                if stream.get("is_live"):
                    out[slug] = ChannelStatus(
                        "kick", slug, "live", is_gta6=is_gta6_category(cat),
                        viewers=int(stream.get("viewer_count") or 0), title=c.get("stream_title", ""),
                        category=cat, url=url, started_at_ms=iso_to_ms(stream.get("start_time")))
                else:
                    out[slug] = ChannelStatus("kick", slug, "offline", category=cat, url=url)
        return out
