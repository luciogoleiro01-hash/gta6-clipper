"""Twitch Helix: lives de uma categoria ordenadas por espectadores (research R1, R3b)."""

from __future__ import annotations

import time

import httpx

from .models import LiveStream, MissingCredentials, PlatformError, is_gta6_category, iso_to_ms
from .watchlist import ChannelStatus

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
HELIX = "https://api.twitch.tv/helix"


class TwitchDiscovery:
    platform = "twitch"

    def __init__(
        self,
        client: httpx.AsyncClient,
        client_id: str,
        client_secret: str,
        game_name: str = "Grand Theft Auto VI",
        game_id: str | None = None,
    ) -> None:
        self._c = client
        self._id = client_id
        self._secret = client_secret
        self.game_name = game_name
        self.game_id = game_id
        self._token: str | None = None
        self._token_exp = 0.0

    async def _auth(self) -> dict[str, str]:
        if not (self._id and self._secret):
            raise MissingCredentials("TWITCH_CLIENT_ID/TWITCH_CLIENT_SECRET ausentes")
        if not self._token or time.time() > self._token_exp - 60:
            r = await self._c.post(TOKEN_URL, params={
                "client_id": self._id, "client_secret": self._secret, "grant_type": "client_credentials",
            })
            if r.status_code != 200:
                raise PlatformError(f"Twitch: token recusado ({r.status_code})")
            body = r.json()
            self._token = body["access_token"]
            self._token_exp = time.time() + int(body.get("expires_in", 3600))
        return {"Client-Id": self._id, "Authorization": f"Bearer {self._token}"}

    async def _get(self, path: str, params: dict[str, object]) -> dict:
        r = await self._c.get(f"{HELIX}{path}", params=params, headers=await self._auth())
        if r.status_code == 429:
            raise PlatformError("Twitch: limite de requisições atingido (429)")
        if r.status_code != 200:
            raise PlatformError(f"Twitch: {path} respondeu {r.status_code}")
        return r.json()

    async def resolve_game_id(self) -> str:
        if self.game_id:
            return self.game_id
        data = (await self._get("/games", {"name": self.game_name}))["data"]
        if not data:
            raise PlatformError(f"Twitch: categoria '{self.game_name}' não encontrada; fixe twitch_game_id")
        self.game_id = str(data[0]["id"])
        return self.game_id

    async def top(self, limit: int) -> list[LiveStream]:
        game_id = await self.resolve_game_id()
        out: list[LiveStream] = []
        cursor: str | None = None
        while len(out) < limit:
            params: dict[str, object] = {"game_id": game_id, "first": min(100, limit - len(out)), "type": "live"}
            if cursor:
                params["after"] = cursor
            body = await self._get("/streams", params)
            for s in body.get("data", []):
                out.append(LiveStream(
                    platform="twitch",
                    channel_id=f"twitch:{s['user_id']}",
                    login=s["user_login"],
                    display_name=s.get("user_name") or s["user_login"],
                    title=s.get("title", ""),
                    viewers=int(s.get("viewer_count", 0)),
                    url=f"https://www.twitch.tv/{s['user_login']}",
                    language=s.get("language") or None,
                    started_at_ms=iso_to_ms(s.get("started_at")),
                    thumbnail=(s.get("thumbnail_url") or "").replace("{width}", "640").replace("{height}", "360")
                    or None,
                    stream_id=s.get("id"),
                ))
            cursor = (body.get("pagination") or {}).get("cursor")
            if not cursor or not body.get("data"):
                break
        return out[:limit]

    async def channel_status(self, logins: list[str]) -> dict[str, ChannelStatus]:
        """Estado de canais específicos (US1c). 2 chamadas por lote de 100 logins."""
        out: dict[str, ChannelStatus] = {}
        logins = list(dict.fromkeys(x.lower() for x in logins))
        for i in range(0, len(logins), 100):
            batch = logins[i:i + 100]
            users = (await self._get("/users", {"login": batch})).get("data", [])
            exists = {u["login"].lower() for u in users}
            streams = (await self._get("/streams", {"user_login": sorted(exists), "first": 100})).get("data", []) \
                if exists else []
            live = {s["user_login"].lower(): s for s in streams}
            for login in batch:
                url = f"https://www.twitch.tv/{login}"
                if login not in exists:
                    out[login] = ChannelStatus("twitch", login, "not_found", url=url)
                elif login in live:
                    s = live[login]
                    out[login] = ChannelStatus(
                        "twitch", login, "live", is_gta6=is_gta6_category(s.get("game_name")),
                        viewers=int(s.get("viewer_count", 0)), title=s.get("title", ""),
                        category=s.get("game_name") or None, url=url,
                        started_at_ms=iso_to_ms(s.get("started_at")))
                else:
                    out[login] = ChannelStatus("twitch", login, "offline", url=url)
        return out
