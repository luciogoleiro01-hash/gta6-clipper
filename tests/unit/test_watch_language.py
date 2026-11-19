"""Ensaio com link de quem está na vigia herda o idioma de lá (spec 008); falha no vertical não perde a fala."""

from __future__ import annotations

from pathlib import Path

import pytest

from clipper.discovery.watchlist import WatchEntry
from clipper.live import Target, with_watch_language

SPEED = WatchEntry(nome="IShowSpeed", youtube=["UCWsDFcIhY2DBi3GB5uykGXA"], idioma="en")
GAULES = WatchEntry(nome="Gaules", twitch=["Gaules"])


def test_youtube_video_link_matches_by_channel_name() -> None:
    t = Target("youtube:qSyo5d-dVzA", "IShowSpeed (YouTube)", "youtube", "https://www.youtube.com/watch?v=qSyo5d-dVzA")
    assert with_watch_language(t, [GAULES, SPEED]).language == "en"


def test_matches_by_channel_id_and_twitch_name() -> None:
    t = Target("youtube:UCWsDFcIhY2DBi3GB5uykGXA", "x (YouTube)", "youtube", "u")
    assert with_watch_language(t, [SPEED]).language == "en"
    tw = Target("twitch:gaules", "gaules (Twitch)", "twitch", "u")
    assert with_watch_language(tw, [SPEED, GAULES]).language == "pt"


def test_unknown_streamer_stays_portuguese() -> None:
    t = Target("kick:alguem", "alguem (Kick)", "kick", "u")
    assert with_watch_language(t, [SPEED]).language == "pt"


def test_failed_render_keeps_words_for_redo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clipper.postprocess import job
    from clipper.postprocess.captions import W_
    from clipper.postprocess.vertical import RenderError

    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")

    def boom(*a: object, **k: object) -> dict:
        raise RenderError("ffmpeg falhou no vertical: teste")

    monkeypatch.setattr(job, "render_plan", boom)
    plano = {"inicio": 1.0, "fim": 5.0, "gancho": "olha isso", "layout": "auto", "legenda": True}
    out = job._render(clip, {"streamer": "IShowSpeed (YouTube)", "plataforma": "youtube"},
                      [W_(1.2, 1.6, "caraca"), W_(1.6, 2.0, "mano")], plano)
    assert out["estado"] == "erro"
    saved = job.read_meta(clip)
    assert saved["palavras"] == [[1.2, 1.6, "caraca"], [1.6, 2.0, "mano"]] and saved["plano"]["gancho"] == "olha isso"
    assert [w.text for w in job._words(saved)] == ["caraca", "mano"]   # o editor refaz com a legenda


def test_links_box_accepts_streamer_name_from_list() -> None:
    from clipper.live import targets_from_text

    paulinho = WatchEntry(nome="Paulinho o LOKO", youtube=["UCdlJx-w37viXFNq__qZ7ARQ"], twitch=["paulinholokobr"])
    [t] = targets_from_text("ishowspeed", [GAULES, SPEED])
    assert t.platform == "youtube" and t.url == "https://www.youtube.com/channel/UCWsDFcIhY2DBi3GB5uykGXA/live"
    assert with_watch_language(t, [SPEED]).language == "en"     # sai com legenda traduzida
    [p] = targets_from_text("  Paulinho o LOKO ", [paulinho])   # um canal só: não grava a mesma live 2 vezes
    assert p.platform == "youtube"
    [k] = targets_from_text("kick.com/coringa", [])
    assert k.key == "kick:coringa"
    [h] = targets_from_text("@IShowSpeed", [])
    assert h.platform == "youtube"
    with pytest.raises(ValueError, match="nome de alguém da lista"):
        targets_from_text("Fulano Desconhecido", [SPEED])
