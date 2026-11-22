"""T040 — modo ao vivo: escolha de quem gravar, link de teste e corte manual de ponta a ponta."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import pytest

import clipper.ingest.recorder as recorder_mod
from clipper.discovery.watchlist import ChannelStatus, WatchEntry
from clipper.live import LiveSession, pick_targets, target_from_url

from .test_recorder_and_cut import fake_live_cmd

ROOT = Path(__file__).resolve().parents[2]


def test_target_from_url() -> None:
    assert target_from_url("https://www.twitch.tv/Gaules").key == "twitch:gaules"
    assert target_from_url("https://kick.com/davyjones?x=1").url == "https://kick.com/davyjones"
    yt = target_from_url("https://www.youtube.com/watch?v=fvKv0L8aUJs")
    assert yt.key == "youtube:fvKv0L8aUJs" and yt.platform == "youtube"
    assert target_from_url("https://youtu.be/fvKv0L8aUJs").key == "youtube:fvKv0L8aUJs"
    with pytest.raises(ValueError):
        target_from_url("https://example.com/x")


def _live(platform: str, ch: str, gta6: bool, viewers: int) -> ChannelStatus:
    return ChannelStatus(platform, ch, "live", gta6, viewers, url=f"https://{platform}/{ch}")


def test_pick_targets_gta6_only_best_platform_and_permission() -> None:
    entries = [
        WatchEntry(nome="Davy Jones", twitch=["davyjones"], kick=["davyjones"]),
        WatchEntry(nome="Samira", twitch=["samiraclose"]),
        WatchEntry(nome="Bloqueado", twitch=["blk"], permissao_clipar="nao"),
        WatchEntry(nome="Cross", youtube=["UC1"]),
    ]
    st = {
        ("twitch", "davyjones"): _live("twitch", "davyjones", True, 900),
        ("kick", "davyjones"): _live("kick", "davyjones", True, 5000),  # multistream: grava a maior
        ("twitch", "samiraclose"): _live("twitch", "samiraclose", False, 3000),  # outro jogo
        ("twitch", "blk"): _live("twitch", "blk", True, 99999),  # sem permissão
        ("youtube", "UC1"): ChannelStatus("youtube", "UC1", "scheduled", True),
    }
    picked = pick_targets(entries, st)
    assert [(t.key, t.viewers) for t in picked] == [("kick:davyjones", 5000)]
    assert {t.key for t in pick_targets(entries, st, any_game=True)} == {"kick:davyjones", "twitch:samiraclose"}


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa de ffmpeg")
async def test_manual_clip_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recorder_mod, "source_command", lambda platform, url, tool=None: fake_live_cmd(40))
    lines: list[str] = []
    session = LiveSession(tmp_path, max_lives=2, tests=[target_from_url("https://www.twitch.tv/fake")],
                          pre_s=6, post_s=2, buffer_minutes=1, render=False, echo=lines.append)
    keys: asyncio.Queue[str] = asyncio.Queue()

    async def drive() -> None:
        await asyncio.sleep(12)  # deixa o buffer encher
        keys.put_nowait("1")
        for _ in range(40):
            await asyncio.sleep(0.5)
            if any("CLIPE PRONTO" in x for x in lines):
                break
        keys.put_nowait("q")

    await asyncio.wait_for(asyncio.gather(session.run(keys), drive()), timeout=60)
    assert any("GRAVANDO fake (Twitch)" in x for x in lines)
    done = [x for x in lines if "CLIPE PRONTO" in x]
    assert done, "\n".join(lines)
    clips = list((tmp_path / "clipes").rglob("*.mp4"))
    assert len(clips) == 1 and clips[0].stat().st_size > 10_000
    meta = [json.loads(x) for x in (tmp_path / "clipes" / "clipes.jsonl").read_text().splitlines()]
    assert meta[0]["gatilho"] == "manual" and meta[0]["fim_ms"] - meta[0]["inicio_ms"] == 8000
    assert any("parou de gravar" in x for x in lines)  # encerrou os processos ao sair


class FakeChatSignals:
    """StreamSignals com chat sintético: calmo, depois uma explosão de 'KKKK CLIPA'."""

    def __new__(cls, target, work, lexicon):  # type: ignore[no-untyped-def]
        import threading
        import time as _t

        from clipper.signals.pipeline import StreamSignals

        sig = StreamSignals(target.key, target.platform, target.url, work, lexicon, threshold=0.55, warmup_s=8)

        def start() -> None:
            def feed() -> None:
                t0 = _t.time()
                while _t.time() - t0 < 30:
                    el = _t.time() - t0
                    burst = 14 <= el < 18
                    for _ in range(25 if burst else 2):
                        sig.on_chat(int(_t.time() * 1000), f"u{_t.time_ns()}", "KKKKKK CLIPA" if burst else "oi")
                    _t.sleep(1)
            threading.Thread(target=feed, daemon=True).start()

        sig.start = start  # type: ignore[method-assign]
        return sig


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa de ffmpeg")
async def test_auto_clip_from_chat_burst(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clipper.signals.lexicon import Lexicon

    monkeypatch.setattr(recorder_mod, "source_command", lambda platform, url, tool=None: fake_live_cmd(45))
    lines: list[str] = []
    lx = Lexicon.load([ROOT / "config/lexicon/pt.yaml"])
    session = LiveSession(tmp_path, max_lives=1, tests=[target_from_url("https://www.twitch.tv/fake")],
                          buffer_minutes=1, auto_pre_s=6, auto_post_s=3, lexicon=lx,
                          signals_factory=lambda t, w: FakeChatSignals(t, w, lx), render=False,
                          echo=lines.append)
    keys: asyncio.Queue[str] = asyncio.Queue()

    async def drive() -> None:
        for _ in range(80):
            await asyncio.sleep(0.5)
            if any("CLIPE PRONTO" in x for x in lines):
                break
        keys.put_nowait("q")

    await asyncio.wait_for(asyncio.gather(session.run(keys), drive()), timeout=60)
    assert any("MOMENTO DETECTADO" in x for x in lines), "\n".join(lines)
    clips = list((tmp_path / "clipes").rglob("*_auto.mp4"))
    assert len(clips) == 1, "\n".join(lines)
    meta = [json.loads(x) for x in (tmp_path / "clipes" / "clipes.jsonl").read_text().splitlines()]
    assert meta[0]["gatilho"] == "auto" and meta[0]["nota"] >= 0.55 and "chat_reaction" in meta[0]["sinais"]


def test_youtube_link_credit_uses_channel_name(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Link de vídeo do YouTube: o @ do crédito é o nome do canal, não o código do vídeo (Art. III)."""
    import httpx

    from clipper import live

    class R:
        def json(self) -> dict:
            return {"items": [{"snippet": {"channelTitle": "Skipnho"}}]}

    monkeypatch.setenv("YOUTUBE_API_KEY", "x")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    t = live.with_channel_name(live.target_from_url("https://www.youtube.com/watch?v=uW_HVRaziQ8"))
    assert t.label == "Skipnho (YouTube)" and t.key == "youtube:uW_HVRaziQ8"
    tw = live.target_from_url("https://www.twitch.tv/gaules")
    assert live.with_channel_name(tw) == tw
    monkeypatch.setattr(live, "youtube_channel_name", lambda url: None)
    assert live.with_channel_name(live.target_from_url("https://youtu.be/uW_HVRaziQ8")).label == "uW_HVRaziQ8 (YouTube)"


def test_channel_live_link_resolves_current_video(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Link /channel/UC…/live ou /@canal/live: grava o vídeo da live atual e credita o canal."""
    from clipper import live

    t = live.target_from_url("https://www.youtube.com/channel/UCdlJx-w37viXFNq__qZ7ARQ")
    assert t.key == "youtube:UCdlJx-w37viXFNq__qZ7ARQ" and t.url.endswith("/channel/UCdlJx-w37viXFNq__qZ7ARQ/live")
    h = live.target_from_url("https://www.youtube.com/@gameplayrj/live")
    assert h.key == "youtube:@gameplayrj" and h.key != t.key
    monkeypatch.setattr(live, "youtube_live_video", lambda url: ("abcdefghijk", "PAULINHO O LOKO"))
    r = live.with_channel_name(t)
    assert r.label == "PAULINHO O LOKO (YouTube)" and r.url == "https://www.youtube.com/watch?v=abcdefghijk"
    assert r.key == t.key
    monkeypatch.setattr(live, "youtube_live_video", lambda url: None)
    assert live.with_channel_name(h) == h  # fora do ar: mantém o link do canal
