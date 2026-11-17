"""YouTube Data API v3: lives de GTA VI por espectadores simultâneos (research R3, R3b).

Custo por chamada de `top()`: ~101 unidades de cota (search.list 100 + videos.list 1).
"""

from __future__ import annotations

import asyncio
import re
import time

import httpx

from .models import LiveStream, MissingCredentials, PlatformError, guess_lang_from_title, iso_to_ms, short_lang
from .watchlist import ChannelStatus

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

    async def _uploads(self, channel_id: str) -> list[str] | None:
        """Últimos vídeos do canal pela playlist de uploads (UU...). 1 unidade. None = canal não existe."""
        r = await self._c.get(f"{API}/playlistItems", params={
            "part": "contentDetails", "playlistId": "UU" + channel_id[2:], "maxResults": 5, "key": self._key})
        self.quota_used += 1
        if r.status_code == 404:
            return None
        if r.status_code == 403 and "quota" in r.text.lower():
            raise PlatformError("YouTube: cota diária da API esgotada (zera à meia-noite, horário do Pacífico)")
        if r.status_code != 200:
            raise PlatformError(f"YouTube: playlistItems respondeu {r.status_code}")
        return [it["contentDetails"]["videoId"] for it in r.json().get("items", [])]

    async def channel_status(self, channel_ids: list[str]) -> dict[str, ChannelStatus]:
        """Estado de canais específicos (US1c): ao vivo, agendada, offline ou não encontrado.

        Lives em andamento e agendadas aparecem na playlist de uploads do canal. Custo: 1 unidade por canal
        + 1 por lote de 50 vídeos (contra 100 por canal se usássemos search.list).
        """
        if not self._key:
            raise MissingCredentials("YOUTUBE_API_KEY ausente")
        ids = list(dict.fromkeys(channel_ids))
        uploads = await asyncio.gather(*(self._uploads(c) for c in ids))
        all_videos = [v for vs in uploads if vs for v in vs]
        details: dict[str, dict] = {}
        for i in range(0, len(all_videos), 50):
            body = await self._get("/videos", {"part": "snippet,liveStreamingDetails",
                                               "id": ",".join(all_videos[i:i + 50])})
            self.quota_used += 1
            details.update({v["id"]: v for v in body.get("items", [])})
        now_ms = int(time.time() * 1000)
        out: dict[str, ChannelStatus] = {}
        for cid, vids in zip(ids, uploads, strict=True):
            chan_url = f"https://www.youtube.com/channel/{cid}"
            if vids is None:
                out[cid] = ChannelStatus("youtube", cid, "not_found", url=chan_url)
                continue
            live, sched = None, None
            for v in (details.get(x) for x in vids):
                if not v:
                    continue
                kind = v.get("snippet", {}).get("liveBroadcastContent")
                lsd = v.get("liveStreamingDetails") or {}
                if kind == "live" and live is None:
                    live = v
                elif kind == "upcoming":
                    when = iso_to_ms(lsd.get("scheduledStartTime"))
                    # agendamentos "eternos" esquecidos no passado não contam
                    if when and when > now_ms - 6 * 3600 * 1000 and (sched is None or when < sched[1]):
                        sched = (v, when)
            if live:
                sn, lsd = live["snippet"], live.get("liveStreamingDetails") or {}
                out[cid] = ChannelStatus(
                    "youtube", cid, "live", is_gta6=is_gta6_title(sn.get("title", ""), strict=False),
                    viewers=int(lsd.get("concurrentViewers") or 0), title=sn.get("title", ""),
                    url=f"https://www.youtube.com/watch?v={live['id']}",
                    started_at_ms=iso_to_ms(lsd.get("actualStartTime")))
            elif sched:
                v, when = sched
                out[cid] = ChannelStatus(
                    "youtube", cid, "scheduled", is_gta6=is_gta6_title(v["snippet"].get("title", ""), strict=False),
                    title=v["snippet"].get("title", ""), url=f"https://www.youtube.com/watch?v={v['id']}",
                    scheduled_ms=when)
            else:
                out[cid] = ChannelStatus("youtube", cid, "offline", url=chan_url)
        return out
