"""YouTube Data API v3: lives de GTA VI por espectadores simultâneos (research R3, R3b).

Custo por chamada de `top()`: ~101 unidades de cota (search.list 100 + videos.list 1).
"""

from __future__ import annotations

import re

import httpx

from .models import LiveStream, MissingCredentials, PlatformError, guess_lang_from_title, iso_to_ms, short_lang

API = "https://www.googleapis.com/youtube/v3"
QUOTA_COST_PER_CALL = 101
DEFAULT_KEYWORDS = ("gta 6", "gta vi", "gta6", "gtavi", "grand theft auto vi", "grand theft auto 6")

_HASHTAG = re.compile(r"#[^\s#]+")
_GTA6 = re.compile(r"\b(gta\s*(6|vi)|grand\s+theft\s+auto\s+(6|vi))\b", re.IGNORECASE)
# Outro GTA citado no título: em geral é live de GTA 5/Online/San Andreas "esperando o 6".
# "gta v" não pode casar com "gta vi" (o \b depois do v garante isso).
_OTHER_GTA = re.compile(
    r"\b(gta\s*(5|v|iv|4|online)|grand\s+theft\s+auto\s+(5|v|iv|4)|gta\s+san\s+andreas|san\s+andreas)\b",
    re.IGNORECASE,
)


def is_gta6_title(title: str, strict: bool = True) -> bool:
    """True se o título é de uma live de GTA VI.

    - Hashtags nunca contam (`#gta6` em live de outro jogo é o falso positivo mais comum).
    - Com `strict`, descarta títulos que também citam outro GTA (GTA 5, GTA Online, San Andreas).
    """
    text = _HASHTAG.sub(" ", title)
    if not _GTA6.search(text):
        return False
    return not (strict and _OTHER_GTA.search(text))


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
        strict: bool = True,
        name: str = "youtube",
    ) -> None:
        self.name = name
        self._c = client
        self._key = api_key
        self.query = query
        self.strict = strict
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
            if it.get("id", {}).get("videoId")
            and is_gta6_title(it.get("snippet", {}).get("title", ""), strict=self.strict)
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
                language=short_lang(sn.get("defaultAudioLanguage") or sn.get("defaultLanguage"))
                or guess_lang_from_title(sn.get("title", "")),
                started_at_ms=iso_to_ms(live.get("actualStartTime")),
                thumbnail=((sn.get("thumbnails") or {}).get("high") or {}).get("url"),
                stream_id=v["id"],
            ))
        out.sort(key=lambda s: s.viewers, reverse=True)
        return out[:limit]
