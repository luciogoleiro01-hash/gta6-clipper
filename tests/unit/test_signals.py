"""T041 — sinais e pontuação (research R6): léxico, parsers de chat e scorer com histerese."""

from __future__ import annotations

import json
import random
from pathlib import Path

from clipper.signals.chat_twitch import parse_irc
from clipper.signals.chat_youtube import parse_youtube_chat_line
from clipper.signals.lexicon import Lexicon
from clipper.signals.scorer import Scorer

ROOT = Path(__file__).resolve().parents[2]


# ---------- léxico ----------

def test_lexicon_pt_en() -> None:
    lx = Lexicon.load([ROOT / "config/lexicon/pt.yaml", ROOT / "config/lexicon/en.yaml"])
    assert lx.weight("KKKKKKKKK") > 0
    assert lx.weight("CLIPA ISSO") >= 1.5
    assert lx.weight("mds que isso") > 0
    assert lx.weight("OMEGALUL OMEGALUL") > 0
    assert lx.weight("LMAOOO") > 0
    assert lx.weight("boa tarde chat") == 0
    assert lx.weight("kk") == 0  # 'kk' sozinho é muito comum, não é reação forte


# ---------- parsers ----------

def test_parse_twitch_irc_privmsg() -> None:
    raw = ("@badge-info=;display-name=Fulano;tmi-sent-ts=1795057200123;user-id=1 "
           ":fulano!fulano@fulano.tmi.twitch.tv PRIVMSG #gaules :KKKKKK CLIPA")
    ts, user, text = parse_irc(raw)  # type: ignore[misc]
    assert ts == 1795057200123 and user == "fulano" and text == "KKKKKK CLIPA"
    assert parse_irc(":tmi.twitch.tv 001 justinfan123 :Welcome") is None
    assert parse_irc("PING :tmi.twitch.tv") is None


def test_parse_youtube_live_chat_line() -> None:
    line = json.dumps({"replayChatItemAction": {"actions": [{"addChatItemAction": {"item": {
        "liveChatTextMessageRenderer": {
            "message": {"runs": [{"text": "MDS "}, {"emoji": {"shortcuts": [":face-with-tears-of-joy:"]}},
                                 {"text": " KKKK"}]},
            "authorName": {"simpleText": "Beltrano"},
            "timestampUsec": "1795057200500000",
        }}}}]}})
    msgs = parse_youtube_chat_line(line)
    assert msgs == [(1795057200500, "Beltrano", "MDS :face-with-tears-of-joy: KKKK")]
    assert parse_youtube_chat_line("{}") == []
    assert parse_youtube_chat_line("não é json") == []


# ---------- scorer ----------

def _feed_quiet(sc: Scorer, start_s: int, end_s: int, rng: random.Random) -> None:
    for s in range(start_s, end_s):
        t = s * 1000
        for _ in range(rng.choice([1, 2, 2, 3])):  # ~2 mensagens/s, sem reação
            sc.add_chat(t + rng.randint(0, 999), 0.0)
        if s % 2 == 0:
            sc.add_audio(t, -30 + rng.uniform(-2, 2))


def test_quiet_stream_never_triggers() -> None:
    rng = random.Random(1)
    sc = Scorer(warmup_s=60)
    _feed_quiet(sc, 0, 600, rng)
    cands = [c for s in range(0, 600) if (c := sc.tick(s * 1000 + 999))]
    assert cands == []


def test_spike_creates_one_candidate_with_breakdown() -> None:
    rng = random.Random(2)
    sc = Scorer(warmup_s=60)
    _feed_quiet(sc, 0, 300, rng)
    for s in range(300, 310):  # explosão: 25 msg/s, quase todas "KKKK"/"CLIPA", e grito
        for _ in range(25):
            sc.add_chat(s * 1000 + rng.randint(0, 999), 1.2)
        if s % 2 == 0:
            sc.add_audio(s * 1000, -12.0)
    _feed_quiet(sc, 310, 420, rng)
    cands = [c for s in range(0, 420) if (c := sc.tick(s * 1000 + 999))]
    assert len(cands) == 1
    c = cands[0]
    assert 300_000 <= c.peak_ms <= 311_000
    assert c.score >= 0.55
    assert set(c.signals) == {"chat_velocity", "chat_reaction", "audio_peak"}
    assert c.signals["chat_reaction"]["contrib"] > 0


def test_min_gap_merges_close_spikes() -> None:
    rng = random.Random(3)
    sc = Scorer(warmup_s=60, min_gap_s=45)
    _feed_quiet(sc, 0, 300, rng)
    for start in (300, 320):  # dois picos a 20 s de distância → um candidato só
        for s in range(start, start + 5):
            for _ in range(25):
                sc.add_chat(s * 1000 + rng.randint(0, 999), 1.2)
        _feed_quiet(sc, start + 5, start + 15, rng)
    _feed_quiet(sc, 335, 450, rng)
    cands = [c for s in range(0, 450) if (c := sc.tick(s * 1000 + 999))]
    assert len(cands) == 1


def test_warmup_blocks_early_triggers() -> None:
    sc = Scorer(warmup_s=120)
    for s in range(0, 30):
        for _ in range(30):
            sc.add_chat(s * 1000, 1.5)
    assert all(sc.tick(s * 1000 + 999) is None for s in range(0, 30))


def test_audio_only_stream_needs_stronger_signal() -> None:
    """Kick sem chat: só o volume. Um grito isolado e forte ainda pode disparar."""
    rng = random.Random(4)
    sc = Scorer(warmup_s=60, has_chat=False)
    for s in range(0, 300, 2):
        sc.add_audio(s * 1000, -30 + rng.uniform(-1.5, 1.5))
    for s in range(300, 306, 2):
        sc.add_audio(s * 1000, -6.0)
    for s in range(306, 400, 2):
        sc.add_audio(s * 1000, -30 + rng.uniform(-1.5, 1.5))
    cands = [c for s in range(0, 400) if (c := sc.tick(s * 1000 + 999))]
    assert len(cands) == 1 and set(cands[0].signals) == {"audio_peak"}


def test_scorer_delay_waits_for_late_audio() -> None:
    """18/11: o volume de cada pedaço chega segundos depois; com atraso de avaliação ele entra na conta."""
    from clipper.signals.scorer import Scorer

    s = Scorer(has_chat=False, warmup_s=0, delay_s=8.0)
    for t in range(0, 60_000, 2000):
        s.add_audio(t, -30.0)
    s.tick(60_000)
    s.add_audio(52_000, -5.0)               # pedaço de 52 s medido só agora, 8 s depois
    s.tick(61_000)
    assert s.last_z.get("audio_peak", 0) > 2


def test_youtube_chat_restarts_and_dedupes(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import json

    from clipper.signals import chat_youtube

    def line(ts: int, txt: str) -> str:
        return json.dumps({"replayChatItemAction": {"actions": [{"addChatItemAction": {"item": {
            "liveChatTextMessageRenderer": {"message": {"runs": [{"text": txt}]}, "timestampUsec": str(ts * 1000),
                                            "authorName": {"simpleText": "fulano"}}}}}]}})

    batches = [[line(1000, "oi"), line(2000, "kkkk")], [line(2000, "kkkk"), line(3000, "caraca")], [], []]

    class FakeProc:
        def __init__(self, cmd, **kw):  # type: ignore[no-untyped-def]
            out = cmd[cmd.index("-o") + 1].replace("%(ext)s", "live_chat.json")
            with open(out, "w", encoding="utf-8") as f:
                f.write("\n".join(batches.pop(0)) + "\n")

        def poll(self) -> int:
            return 0  # terminou logo (o defeito visto ao vivo)

    monkeypatch.setattr(chat_youtube.subprocess, "Popen", FakeProc)
    tail = chat_youtube.YouTubeChatTail("https://y/x", tmp_path, restart_s=0)
    tail.start()
    first = tail.poll()
    assert [m[2] for m in first] == ["oi", "kkkk"] and tail.restarts == 1
    second = tail.poll()
    assert [m[2] for m in second] == ["caraca"]              # "kkkk" repetido no 2º lote é descartado
    assert not list(tmp_path.glob("chat_1.*"))               # arquivo da rodada anterior apagado


def test_kick_chatroom_falls_back_to_streamlink_when_cloudflare_blocks(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """A Kick recusa (403) a consulta simples: o id da sala vem pelo caminho do Streamlink, que grava a live."""
    import asyncio

    import httpx

    from clipper.signals import chat_kick

    blocked = httpx.MockTransport(lambda req: httpx.Response(403, text="Just a moment..."))
    monkeypatch.setattr(chat_kick, "_chatroom_via_streamlink", lambda slug: 4242 if slug == "coringa" else None)

    async def run() -> tuple[int | None, int | None]:
        async with httpx.AsyncClient(transport=blocked) as c:
            a = await chat_kick.chatroom_id("coringa", c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={"chatroom": {"id": 77}}))) as c:
            b = await chat_kick.chatroom_id("allanstag", c)
        return a, b

    assert asyncio.run(run()) == (4242, 77)


def test_kick_pusher_key_comes_from_kick_with_fallback() -> None:
    import asyncio

    import httpx

    from clipper.signals import chat_kick

    def kick(req: httpx.Request) -> httpx.Response:
        assert b"pusher" in req.content and b"centrifugo" not in req.content
        return httpx.Response(200, json={"data": {"connections": [
            {"credentials": {"app_key": "novachave123", "cluster": "eu"}, "provider": "pusher"}], "mode": "websocket"}})

    async def run() -> tuple[str, str]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(kick)) as c:
            a = await chat_kick.pusher_url(c)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as c:
            b = await chat_kick.pusher_url(c)
        return a, b

    a, b = asyncio.run(run())
    assert a.startswith("wss://ws-eu.pusher.com/app/novachave123?")
    assert "/app/34bf7a0ff419a2a775b9?" in b and "32cbd69e4b950bf97679" not in b   # a chave antiga dá erro 4001
