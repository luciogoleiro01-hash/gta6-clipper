"""Capas: quebra de linha e palavras em amarelo."""

from __future__ import annotations

from clipper.postprocess import thumbnail


def test_split_lines_balances() -> None:
    lines = thumbnail.split_lines("Gaules não acreditou no que aconteceu no GTA 6")
    assert 2 <= len(lines) <= 3
    assert max(map(len, lines)) - min(map(len, lines)) <= 10
    assert thumbnail.split_lines("") == []


def test_highlight_prefers_keywords_then_last_line() -> None:
    lines = ["GAULES NÃO", "ACREDITOU NISSO"]
    assert thumbnail.highlight_words(lines, lambda w: w == "ACREDITOU") == {2}
    assert thumbnail.highlight_words(lines, None) == {2}  # "NISSO" é palavra vazia


def test_headline_balances_and_picks_emoji(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from PIL import Image

    from clipper.postprocess import headline

    assert headline.balance("a personalização de carros no gta 6 está insana") == [
        "A PERSONALIZAÇÃO DE CARROS", "NO GTA 6 ESTÁ INSANA"]
    assert headline.pick_emoji("a policia chegou") == "1f6a8"
    assert headline.pick_emoji("carros bonitos") == headline.DEFAULT_EMOJI
    p = headline.headline_png("A personalização de carros no GTA 6 está insana!🔥", tmp_path / "t.png")
    im = Image.open(p)
    assert im.width == 1080 and 100 < im.height < 220 and im.mode == "RGBA"
    s = headline.spoiler_png(tmp_path / "s.png")
    assert Image.open(s).size == (1080, 1920)
