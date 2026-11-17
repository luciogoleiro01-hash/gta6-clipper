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
    monkeypatch.setattr(recorder_mod, "source_command", lambda platform, url: fake_live_cmd(40))
    lines: list[str] = []
    session = LiveSession(tmp_path, max_lives=2, tests=[target_from_url("https://www.twitch.tv/fake")],
                          pre_s=6, post_s=2, buffer_minutes=1, echo=lines.append)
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
