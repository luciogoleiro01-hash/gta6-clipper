"""Legenda: o loop do Whisper é cortado e as legendas nunca se sobrepõem (viraria duas linhas)."""

from __future__ import annotations

from clipper.postprocess.transcriber import Word, chunk_captions, collapse_repeats


def _words(texts: list[str], step: float = 0.1) -> list[Word]:
    return [Word(i * step, i * step + step, t) for i, t in enumerate(texts)]


def test_collapse_word_loop_keeps_three() -> None:
    out = collapse_repeats(_words(["olha"] + ["relaxa,"] * 75 + ["cuidado"]))
    assert [w.text for w in out] == ["olha", "relaxa,", "relaxa,", "relaxa,", "cuidado"]


def test_collapse_phrase_loop_and_keeps_normal_speech() -> None:
    out = collapse_repeats(_words(["eu", "não,"] * 10 + ["vai", "pro", "B."]))
    assert [w.text for w in out] == ["eu", "não,"] * 3 + ["vai", "pro", "B."]
    normal = _words(["sim,", "sim,", "sim,", "eu", "não,", "eu", "não,", "vou", "dar", "uma", "olhada"])
    assert collapse_repeats(normal) == normal


def test_captions_never_overlap() -> None:
    words = [Word(5.0, 5.05, "ai"), Word(5.05, 5.1, "meu"), Word(5.05, 5.12, "Deus!"),
             Word(5.1, 5.2, "olha!"), Word(5.17, 5.3, "isso!")]
    caps = chunk_captions(words)
    assert len(caps) >= 3
    for a, b in zip(caps, caps[1:], strict=False):
        assert a.end <= b.start + 1e-9
        assert a.end - a.start >= 0.2 - 1e-9
