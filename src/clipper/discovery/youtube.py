"""YouTube Data API v3: lives de GTA VI por espectadores simultâneos (research R3, R3b).

Custo por chamada de `top()`: ~101 unidades de cota (search.list 100 + videos.list 1).
"""

from __future__ import annotations

import re

import httpx

from .models import LiveStream, MissingCredentials, PlatformError, iso_to_ms, short_lang

API = "https://www.googleapis.com/youtube/v3"
QUOTA_COST_PER_CALL = 101
DEFAULT_KEYWORDS = ("gta 6", "gta vi", "gta6", "gtavi", "grand theft auto vi", "grand theft auto 6")


class YouTubeDiscovery:
    platform = "youtube"

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        query: str = "GTA 6",
        keywords: tuple[str, ...] = DEFAULT_KEYWORDS,
        region_code: str | None = None,
        relevance_language: str | None = None,
    ) -> None:
        self._c = client
        self._key = api_key
        self.query = query
        self._kw = re.compile("|".join(re.escape(k) for k in keywords), re.IGNORECASE)
        self.region_code = region_code
        self.relevance_language = relevance_language
        self.quota_used = 0

    async def _get(self, path: str, params: dict[str, object]) -> dict:
        r = await self._c.get(f"{API}{path}", params={**params, "key": self._key})
        if r.status_code == 403 and "quota" in r.text.lower():
            raise PlatformError("YouTube: cota diária da API esgotada (zera à meia-noite, horário do Pacífico)")
        if r.status_code != 200:
            raise PlatformError(f"YouTube: {path} respondeu {r.status_code}")
        return r.json()

    async def top(self, limit: int) -> list[LiveStream]:
        if not self._key:
            raise MissingCredentials("YOUTUBE_API_KEY ausente")
        params: dict[str, object] = {
            "part": "snippet", "eventType": "live", "type": "video", "q": self.query,
            "order": "viewCount", "maxResults": 50,
        }
        if self.region_code:
            params["regionCode"] = self.region_code
        if self.relevance_language:
            params["relevanceLanguage"] = self.relevance_language
        search = await self._get("/search", params)
        self.quota_used += 100
        ids = [
            it["id"]["videoId"] for it in search.get("items", [])
            if it.get("id", {}).get("videoId") and self._kw.search(it.get("snippet", {}).get("title", ""))
        ]
        if not ids:
            return []
        videos = await self._get("/videos", {"part": "snippet,liveStreamingDetails", "id": ",".join(ids[:50])})
        self.quota_used += 1
        out: list[LiveStream] = []
        for v in videos.get("items", []):
            live = v.get("liveStreamingDetails") or {}
            if "concurrentViewers" not in live:  # live encerrada entre as duas chamadas
                continue
            sn = v.get("snippet", {})
            out.append(LiveStream(
                platform="youtube",
                channel_id=f"youtube:{sn.get('channelId', '')}",
                login=sn.get("channelId", ""),
                display_name=sn.get("channelTitle", ""),
                title=sn.get("title", ""),
                viewers=int(live["concurrentViewers"]),
                url=f"https://www.youtube.com/watch?v={v['id']}",
                language=short_lang(sn.get("defaultAudioLanguage") or sn.get("defaultLanguage")),
                started_at_ms=iso_to_ms(live.get("actualStartTime")),
                thumbnail=((sn.get("thumbnails") or {}).get("high") or {}).get("url"),
                stream_id=v["id"],
            ))
        out.sort(key=lambda s: s.viewers, reverse=True)
        return out[:limit]
