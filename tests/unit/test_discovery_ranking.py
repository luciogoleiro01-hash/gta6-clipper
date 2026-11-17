"""T036 — ranking unificado de lives (US1b). Respostas no formato das APIs oficiais, sem rede."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from clipper.discovery.kick import KickDiscovery
from clipper.discovery.models import LiveStream, MissingCredentials
from clipper.discovery.ranking import rank
from clipper.discovery.twitch import TwitchDiscovery
from clipper.discovery.youtube import YouTubeDiscovery


def _json(data: object, status: int = 200) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(data), headers={"content-type": "application/json"})


# ---------- Twitch ----------

def twitch_handler(request: httpx.Request) -> httpx.Response:
    url = urlparse(str(request.url))
    q = parse_qs(url.query)
    if url.netloc == "id.twitch.tv":
        return _json({"access_token": "tok", "expires_in": 5000000, "token_type": "bearer"})
    assert request.headers["Client-Id"] == "cid"
    assert request.headers["Authorization"] == "Bearer tok"
    if url.path == "/helix/games":
        assert q["name"] == ["Grand Theft Auto VI"]
        return _json({"data": [{"id": "999", "name": "Grand Theft Auto VI"}]})
    if url.path == "/helix/streams":
        assert q["game_id"] == ["999"]
        if "after" not in q:
            return _json({
                "data": [
                    {"user_id": "1", "user_login": "gaules", "user_name": "Gaules", "title": "GTA 6 DIA 1",
                     "viewer_count": 90000, "language": "pt", "started_at": "2026-11-19T03:00:00Z",
                     "thumbnail_url": "t1"},
                ],
                "pagination": {"cursor": "next"},
            })
        return _json({
            "data": [
                {"user_id": "2", "user_login": "xqc", "user_name": "xQc", "title": "GTA VI",
                 "viewer_count": 120000, "language": "en", "started_at": "2026-11-19T04:00:00Z",
                 "thumbnail_url": "t2"},
            ],
            "pagination": {},
        })
    raise AssertionError(f"rota inesperada {url.path}")


async def test_twitch_resolves_game_and_paginates() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(twitch_handler)) as c:
        tw = TwitchDiscovery(c, client_id="cid", client_secret="sec")
        streams = await tw.top(limit=10)
    assert [s.login for s in streams] == ["gaules", "xqc"]
    assert streams[0].url == "https://www.twitch.tv/gaules"
    assert streams[0].platform == "twitch"
    assert streams[0].started_at_ms == 1795057200000  # 2026-11-19T03:00:00Z


async def test_twitch_without_credentials_raises() -> None:
    async with httpx.AsyncClient() as c:
        with pytest.raises(MissingCredentials):
            await TwitchDiscovery(c, client_id="", client_secret="").top(5)


# ---------- YouTube ----------

def youtube_handler(request: httpx.Request) -> httpx.Response:
    url = urlparse(str(request.url))
    q = parse_qs(url.query)
    assert q["key"] == ["yk"]
    if url.path.endswith("/search"):
        assert q["eventType"] == ["live"] and q["order"] == ["viewCount"]
        return _json({"items": [
            {"id": {"videoId": "v1"}, "snippet": {"channelId": "c1", "channelTitle": "Canal A",
                                                   "title": "GTA 6 AO VIVO lançamento"}},
            {"id": {"videoId": "v2"}, "snippet": {"channelId": "c2", "channelTitle": "Canal B",
                                                   "title": "Minecraft live"}},  # não casa palavra-chave
        ]})
    if url.path.endswith("/videos"):
        assert q["id"] == ["v1"]
        return _json({"items": [{
            "id": "v1",
            "snippet": {"channelId": "c1", "channelTitle": "Canal A", "title": "GTA 6 AO VIVO lançamento",
                        "defaultAudioLanguage": "pt-BR"},
            "liveStreamingDetails": {"concurrentViewers": "45000", "actualStartTime": "2026-11-19T03:00:00Z"},
        }]})
    raise AssertionError(url.path)


async def test_youtube_filters_by_keyword_and_reads_concurrent_viewers() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(youtube_handler)) as c:
        streams = await YouTubeDiscovery(c, api_key="yk").top(limit=10)
    assert len(streams) == 1
    s = streams[0]
    assert (s.platform, s.viewers, s.url) == ("youtube", 45000, "https://www.youtube.com/watch?v=v1")
    assert s.language == "pt"


# ---------- Kick ----------

def kick_handler(request: httpx.Request) -> httpx.Response:
    url = urlparse(str(request.url))
    q = parse_qs(url.query)
    if url.netloc == "id.kick.com":
        assert b"grant_type=client_credentials" in request.content
        return _json({"access_token": "ktok", "expires_in": 3600, "token_type": "Bearer"})
    assert request.headers["Authorization"] == "Bearer ktok"
    if url.path == "/public/v1/categories":
        return _json({"data": [{"id": 77, "name": "Grand Theft Auto VI"}, {"id": 5, "name": "GTA V"}]})
    if url.path == "/public/v1/livestreams":
        assert q["category_id"] == ["77"] and q["sort"] == ["viewer_count"]
        return _json({"data": [
            {"broadcaster_user_id": 10, "channel_id": 11, "slug": "adinross", "stream_title": "GTA 6!!",
             "viewer_count": 70000, "language": "en", "started_at": "2026-11-19T05:00:00Z", "thumbnail": "k"},
        ]})
    raise AssertionError(url.path)


async def test_kick_resolves_category_by_exact_name() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(kick_handler)) as c:
        streams = await KickDiscovery(c, client_id="kid", client_secret="ks").top(limit=10)
    assert streams[0].url == "https://kick.com/adinross"
    assert streams[0].viewers == 70000


async def test_kick_matches_name_with_parenthetical_suffix() -> None:
    """Na Kick real a categoria se chama 'Grand Theft Auto VI (GTA)' (visto em 17/11/2026)."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = urlparse(str(request.url))
        if url.netloc == "id.kick.com":
            return _json({"access_token": "ktok", "expires_in": 3600})
        if url.path == "/public/v1/categories":
            return _json({"data": [
                {"id": 1, "name": "Grand Theft Auto"},
                {"id": 4, "name": "Grand Theft Auto IV"},
                {"id": 5, "name": "Grand Theft Auto V (GTA)"},
                {"id": 66, "name": "Grand Theft Auto VI (GTA)"},
            ]})
        assert parse_qs(url.query)["category_id"] == ["66"]
        return _json({"data": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        kd = KickDiscovery(c, client_id="kid", client_secret="ks")
        await kd.top(limit=5)
    assert kd.category_id == 66


# ---------- ranking ----------

class FakeSource:
    def __init__(self, platform: str, streams: list[LiveStream] | Exception) -> None:
        self.platform = platform
        self._streams = streams

    async def top(self, limit: int) -> list[LiveStream]:
        if isinstance(self._streams, Exception):
            raise self._streams
        return self._streams


def _s(platform: str, login: str, viewers: int, lang: str = "pt") -> LiveStream:
    return LiveStream(platform=platform, channel_id=login, login=login, display_name=login, title="GTA 6",
                      viewers=viewers, url=f"https://x/{login}", language=lang)


async def test_rank_merges_sorts_and_reports_failures() -> None:
    result = await rank(
        [
            FakeSource("twitch", [_s("twitch", "a", 100), _s("twitch", "b", 5000, "en")]),
            FakeSource("kick", [_s("kick", "c", 3000)]),
            FakeSource("youtube", MissingCredentials("YOUTUBE_API_KEY ausente")),
        ],
        limit=10,
    )
    assert [s.login for s in result.streams] == ["b", "c", "a"]
    assert result.errors == {"youtube": "YOUTUBE_API_KEY ausente"}


async def test_rank_filters_language_and_min_viewers() -> None:
    result = await rank(
        [FakeSource("twitch", [_s("twitch", "a", 100), _s("twitch", "b", 5000, "en"), _s("twitch", "c", 900)])],
        limit=10, min_viewers=500, languages={"pt"},
    )
    assert [s.login for s in result.streams] == ["c"]
