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
