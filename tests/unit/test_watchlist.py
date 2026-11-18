"""US1c — lista de vigia. Respostas no formato das APIs oficiais, sem rede."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from clipper.discovery.kick import KickDiscovery
from clipper.discovery.twitch import TwitchDiscovery
from clipper.discovery.watchlist import ChannelStatus, WatchEntry, Watchlist, load_watchlist
from clipper.discovery.youtube import YouTubeDiscovery

ROOT = Path(__file__).resolve().parents[2]


def _json(data: object, status: int = 200) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(data), headers={"content-type": "application/json"})


def test_versioned_watchlist_loads() -> None:
    entries = load_watchlist(ROOT / "config/vigia.yaml")
    names = [e.nome for e in entries]
    assert names[:2] == ["Alanzoka", "Skorpion Gamer"] and len(entries) == 10
    assert entries[-1].nome == "IShowSpeed" and entries[-1].idioma == "en"
    alan = entries[0]
    assert alan.permissao_clipar == "verificar"
    assert alan.youtube == ["UCIwspRtKNszHhIhl36gREjQ"] and alan.twitch == ["alanzoka"]
    assert all(e.permissao_clipar in {"sim", "nao", "verificar"} for e in entries)


# ---------- Twitch ----------

def twitch_handler(request: httpx.Request) -> httpx.Response:
    url = urlparse(str(request.url))
    q = parse_qs(url.query)
    if url.netloc == "id.twitch.tv":
        return _json({"access_token": "tok", "expires_in": 5000000})
    if url.path == "/helix/users":
        assert set(q["login"]) == {"alanzoka", "samiraclose", "naoexiste"}
        return _json({"data": [{"id": "1", "login": "alanzoka"}, {"id": "2", "login": "samiraclose"}]})
    if url.path == "/helix/streams":
        assert set(q["user_login"]) == {"alanzoka", "samiraclose"}
        return _json({"data": [
            {"user_login": "alanzoka", "game_name": "Grand Theft Auto VI", "viewer_count": 41000,
             "title": "GTA 6 DIA 1", "started_at": "2026-11-18T11:00:00Z"},
            {"user_login": "samiraclose", "game_name": "Just Chatting", "viewer_count": 3000,
             "title": "papo antes do GTA", "started_at": "2026-11-18T10:00:00Z"},
        ]})
    raise AssertionError(url.path)


async def test_twitch_channel_status() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(twitch_handler)) as c:
        st = await TwitchDiscovery(c, "cid", "sec").channel_status(["alanzoka", "SamiraClose", "naoexiste"])
    assert st["alanzoka"].state == "live" and st["alanzoka"].is_gta6 and st["alanzoka"].viewers == 41000
    assert st["samiraclose"].state == "live" and not st["samiraclose"].is_gta6
    assert st["samiraclose"].category == "Just Chatting"
    assert st["naoexiste"].state == "not_found"


async def test_twitch_offline_channel() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = urlparse(str(request.url))
        if url.netloc == "id.twitch.tv":
            return _json({"access_token": "tok", "expires_in": 5000000})
        if url.path == "/helix/users":
            return _json({"data": [{"id": "1", "login": "alanzoka"}]})
        return _json({"data": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        st = await TwitchDiscovery(c, "cid", "sec").channel_status(["alanzoka"])
    assert st["alanzoka"].state == "offline"


# ---------- Kick ----------

async def test_kick_channel_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = urlparse(str(request.url))
        if url.netloc == "id.kick.com":
            return _json({"access_token": "k", "expires_in": 3600})
        assert url.path == "/public/v1/channels"
        assert set(parse_qs(url.query)["slug"]) == {"davyjones", "samiraclose"}
        return _json({"data": [
            {"slug": "davyjones", "stream_title": "GTA 6 COM OS PIRATAS",
             "category": {"id": 66, "name": "Grand Theft Auto VI (GTA)"},
             "stream": {"is_live": True, "viewer_count": 5200, "start_time": "2026-11-18T11:00:00Z"}},
            {"slug": "samiraclose", "stream_title": "", "category": {"id": 1, "name": "Just Chatting"},
             "stream": {"is_live": False, "viewer_count": 0}},
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        st = await KickDiscovery(c, "kid", "ks").channel_status(["davyjones", "samiraclose"])
    assert st["davyjones"].state == "live" and st["davyjones"].is_gta6 and st["davyjones"].viewers == 5200
    assert st["samiraclose"].state == "offline"


# ---------- YouTube ----------

def youtube_handler(request: httpx.Request) -> httpx.Response:
    url = urlparse(str(request.url))
    q = parse_qs(url.query)
    if url.path.endswith("/playlistItems"):
        pl = q["playlistId"][0]
        vids = {"UUaaaaaaaaaaaaaaaaaaaaaa": ["live1", "old1"], "UUbbbbbbbbbbbbbbbbbbbbbb": ["sched1"],
                "UUcccccccccccccccccccccc": ["old2"]}.get(pl)
        if vids is None:
            return _json({"error": {"code": 404}}, 404)
        return _json({"items": [{"contentDetails": {"videoId": v}} for v in vids]})
    if url.path.endswith("/videos"):
        return _json({"items": [
            {"id": "live1", "snippet": {"channelId": "UCaaaaaaaaaaaaaaaaaaaaaa", "title": "GTA 6 AO VIVO",
                                        "liveBroadcastContent": "live"},
             "liveStreamingDetails": {"concurrentViewers": "88000", "actualStartTime": "2026-11-18T11:00:00Z"}},
            {"id": "old1", "snippet": {"channelId": "UCaaaaaaaaaaaaaaaaaaaaaa", "title": "vídeo antigo",
                                       "liveBroadcastContent": "none"}},
            {"id": "sched1", "snippet": {"channelId": "UCbbbbbbbbbbbbbbbbbbbbbb", "title": "GTA VI 8h",
                                         "liveBroadcastContent": "upcoming"},
             "liveStreamingDetails": {"scheduledStartTime": "2099-11-18T11:00:00Z"}},
            {"id": "old2", "snippet": {"channelId": "UCcccccccccccccccccccccc", "title": "react",
                                       "liveBroadcastContent": "none"}},
        ]})
    raise AssertionError(url.path)


async def test_youtube_channel_status_live_scheduled_offline_notfound() -> None:
    ids = ["UCaaaaaaaaaaaaaaaaaaaaaa", "UCbbbbbbbbbbbbbbbbbbbbbb", "UCcccccccccccccccccccccc",
           "UCdddddddddddddddddddddd"]
    async with httpx.AsyncClient(transport=httpx.MockTransport(youtube_handler)) as c:
        yt = YouTubeDiscovery(c, api_key="yk")
        st = await yt.channel_status(ids)
    a, b, cc, d = (st[i] for i in ids)
    assert a.state == "live" and a.is_gta6 and a.viewers == 88000
    assert a.url == "https://www.youtube.com/watch?v=live1"
    assert b.state == "scheduled" and b.scheduled_ms == 4098682800000  # data no futuro: o teste não vence
    assert cc.state == "offline"
    assert d.state == "not_found"
    assert yt.quota_used == 5  # 4 playlistItems + 1 videos


# ---------- transições e alertas ----------

def _st(state: str, gta6: bool = False) -> ChannelStatus:
    return ChannelStatus(platform="twitch", channel="x", state=state, is_gta6=gta6, viewers=10)


def test_alert_only_on_transition_into_gta6() -> None:
    wl = Watchlist([WatchEntry(nome="Davy Jones", twitch=["x"])])
    assert wl.update({("twitch", "x"): _st("offline")}) == []
    assert wl.update({("twitch", "x"): _st("live", gta6=False)}) == []  # ao vivo em outro jogo
    alerts = wl.update({("twitch", "x"): _st("live", gta6=True)})
    assert len(alerts) == 1 and "Davy Jones" in alerts[0] and "twitch" in alerts[0].lower()
    assert wl.update({("twitch", "x"): _st("live", gta6=True)}) == []  # continua: não repete
    wl.update({("twitch", "x"): _st("offline")})
    assert len(wl.update({("twitch", "x"): _st("live", gta6=True)})) == 1  # voltou: alerta de novo


def test_first_round_already_live_alerts() -> None:
    wl = Watchlist([WatchEntry(nome="Cross", youtube=["UC1"])])
    alerts = wl.update({("youtube", "UC1"): ChannelStatus("youtube", "UC1", "live", True, 500)})
    assert len(alerts) == 1


def test_priority_orders_targets_and_takes_slot() -> None:
    """Prioridade (opcional) passa na frente; sem ela vale quem tem mais espectadores (escolha do operador, 18/11)."""
    from dataclasses import replace

    from clipper.discovery.watchlist import ChannelStatus, load_watchlist
    from clipper.live import LiveSession, Target, pick_targets

    wl = load_watchlist(Path("config/vigia.yaml"))
    assert all(e.prioridade == 0 for e in wl) and any(e.nome == "Paulinho o LOKO" for e in wl)
    st = {("twitch", "alanzoka"): ChannelStatus("twitch", "alanzoka", "live", True, 232754, url="https://t/alan"),
          ("youtube", "UCJAbkIY17zAmCTNQHH0bQoQ"): ChannelStatus("youtube", "UCJAbkIY17zAmCTNQHH0bQoQ", "live",
                                                                True, 159112, url="https://y/davy"),
          ("youtube", "UCdlJx-w37viXFNq__qZ7ARQ"): ChannelStatus("youtube", "UCdlJx-w37viXFNq__qZ7ARQ", "live",
                                                                True, 50000, url="https://y/paulinho")}
    order = [t.label for t in pick_targets(wl, st)]
    assert order == ["Alanzoka (Twitch)", "Davy Jones (YouTube)", "Paulinho o LOKO (YouTube)"]  # por espectadores
    wl2 = [replace(e, prioridade=10) if e.nome == "Paulinho o LOKO" else e for e in wl]
    assert pick_targets(wl2, st)[0].label == "Paulinho o LOKO (YouTube)"

    s = LiveSession.__new__(LiveSession)
    s.max_lives, s.tests, stopped = 2, [], []
    s.recorders = {"twitch:alanzoka": object(), "youtube:UCJAbkIY17zAmCTNQHH0bQoQ": object()}
    s.targets = {"twitch:alanzoka": Target("twitch:alanzoka", "Alanzoka (Twitch)", "twitch", "u", 232754, 0),
                 "youtube:UCJAbkIY17zAmCTNQHH0bQoQ": Target("youtube:UCJAbkIY17zAmCTNQHH0bQoQ", "Davy", "youtube",
                                                            "u", 159112, 0)}

    def stop(key: str, why: str) -> None:
        stopped.append(key)
        s.recorders.pop(key)

    s._stop_rec = stop  # type: ignore[method-assign]
    s._make_room(pick_targets(wl, st))
    assert stopped == []                    # sem prioridade, ninguém perde a vaga
    s._make_room(pick_targets(wl2, st))
    assert stopped == ["twitch:alanzoka"] or stopped == ["youtube:UCJAbkIY17zAmCTNQHH0bQoQ"]
