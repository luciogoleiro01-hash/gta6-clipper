"""Correções de 18/11 (tarde): sessão nova não relê gravação velha; chat da Kick."""

from __future__ import annotations

import json
from pathlib import Path

from clipper.ingest.recorder import Recorder
from clipper.signals import chat_kick


def test_new_session_clears_old_segments_and_lists(tmp_path: Path) -> None:
    old = tmp_path / "run_1"
    old.mkdir()
    for i in range(3):
        (old / f"seg_{i:06d}.ts").write_bytes(b"x")
    (old / "list.csv").write_text("seg_000000.ts,0,2\n", encoding="utf-8")
    (old / "fonte.log").write_text("log antigo", encoding="utf-8")
    rec = Recorder("twitch:x", "X", "twitch", "https://twitch.tv/x", tmp_path)
    assert rec.clear_stale() == 4
    assert not list(old.glob("seg_*.ts")) and not (old / "list.csv").exists()
    assert (old / "fonte.log").exists()          # logs ficam para diagnóstico
    assert rec._session and "run_1" not in rec._session


def test_stale_segments_are_not_measured(tmp_path: Path) -> None:
    from clipper.ingest.buffer import Segment
    from clipper.signals.lexicon import Lexicon
    from clipper.signals.pipeline import StreamSignals

    sig = StreamSignals("twitch:x", "twitch", "u", tmp_path, Lexicon.load([]))
    seen: list[Path] = []
    import clipper.signals.pipeline as pl

    orig = pl.segment_loudness
    pl.segment_loudness = lambda p: seen.append(p) or -20.0  # type: ignore[assignment]
    try:
        now = 10_000_000
        segs = [Segment(tmp_path / f"s{i}.ts", now - 3_600_000 + i * 2000, now - 3_598_000 + i * 2000)
                for i in range(500)] + [Segment(tmp_path / "novo.ts", now - 4000, now - 2000)]
        sig.add_segments(segs, now_ms=now)
    finally:
        pl.segment_loudness = orig
    assert seen == [tmp_path / "novo.ts"]       # 500 pedaços de 1 h atrás: ignorados


def test_kick_pusher_message_is_parsed() -> None:
    data = {"content": "KKKKK [emote:37226:KEKW]", "sender": {"username": "Fulano"},
            "created_at": "2026-11-18T20:00:00+00:00"}
    raw = json.dumps({"event": "App\\\\Events\\\\ChatMessageEvent", "data": json.dumps(data)})
    ts, user, text = chat_kick.parse_event(raw)  # type: ignore[misc]
    assert user == "fulano" and text == "KKKKK KEKW" and ts == 1795032000000
    assert chat_kick.parse_event('{"event":"pusher:pong"}') is None


def test_no_chat_switches_to_audio_threshold(tmp_path: Path) -> None:
    from clipper.signals.lexicon import Lexicon
    from clipper.signals.pipeline import StreamSignals

    sig = StreamSignals("kick:x", "kick", "u", tmp_path, Lexicon.load([]), threshold=0.5)
    assert sig.has_chat
    sig.tick(sig.started_ms + 200_000)
    assert not sig.has_chat and sig.scorer.threshold == 0.5   # a nota escolhida, não 0,55 fixo (22/11)


def test_chat_commands_and_copy_waves_do_not_raise_the_score(tmp_path: Path) -> None:
    """19/11: 231 mensagens "allanstagkishow" em 20 s (sorteio) cortavam vídeo sem nada acontecer."""
    from clipper.signals.lexicon import Lexicon
    from clipper.signals.pipeline import StreamSignals

    lex = Lexicon.load([])
    sig = StreamSignals("kick:x", "kick", "u", tmp_path, lex)
    t0 = sig.started_ms
    for i in range(50):
        sig.on_chat(t0 + i * 100, f"user{i}", "allanstagkishow")
        sig.on_chat(t0 + i * 100 + 50, f"bot{i}", "!sorteio")
    assert sig.chat_ignoradas >= 96 and sum(sig.scorer._count.values()) <= 3   # só os 3 primeiros contaram
    assert len(sig.chat_log) == 100                                           # mas aparecem no vídeo
    reacao = "KKKKKKKK" if lex.weight("KKKKKKKK") > 0 else None
    if reacao:   # reação repetida por todo mundo é momento de verdade: conta
        antes = sum(sig.scorer._count.values())
        for i in range(20):
            sig.on_chat(t0 + 30_000 + i * 100, f"fan{i}", reacao)
        assert sum(sig.scorer._count.values()) == antes + 20


def test_threshold_changes_while_live(tmp_path: Path) -> None:
    from clipper.live import LiveSession
    from clipper.signals.lexicon import Lexicon
    from clipper.signals.pipeline import StreamSignals

    s = LiveSession.__new__(LiveSession)
    s.threshold = 0.4
    a = StreamSignals("kick:a", "kick", "u", tmp_path, Lexicon.load([]), threshold=0.4)
    a.tick(a.started_ms + 200_000)     # ficou sem chat
    b = StreamSignals("twitch:b", "twitch", "u", tmp_path, Lexicon.load([]), threshold=0.4)
    s.signals = {"a": a, "b": b}
    s.set_threshold(0.65)
    assert a.scorer.threshold == b.scorer.threshold == 0.65 and s.threshold == 0.65
