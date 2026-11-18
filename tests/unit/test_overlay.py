"""Estilo de live (18/11): título amarelo e chat da live no vídeo."""

from __future__ import annotations

from clipper.postprocess import overlay


def test_clean_chat_drops_bots_links_commands_and_slurs() -> None:
    msgs = [[1.0, "nightbot", "siga"], [2.0, "ana", "!sorteio"], [3.0, "bob", "veja https://x.com"],
            [4.0, "cid", "seu macaco"], [5.0, "dani", "KKKKKK"], [5.2, "edu", "rápido demais"],
            [7.0, "fer", "x" * 200]]
    out = overlay.clean_chat(msgs)
    assert [u for _, u, _ in out] == ["dani", "fer"]
    assert len(out[1][2]) == 90


def test_wrap_breaks_long_laughs() -> None:
    lines = overlay.wrap("K" * 50, 20)
    assert lines == ["K" * 20, "K" * 20, "K" * 10]


def test_chat_events_stay_inside_area_and_keep_max_visible() -> None:
    msgs = [(float(i), f"user{i}", "mensagem de teste") for i in range(12)]
    area = (30, 1000, 740, 600)
    ev = overlay.chat_events(msgs, area, duration=15, size=34, max_visible=4)
    assert ev
    import re

    for e in ev:
        y = int(re.search(r"\\pos\(\d+,(\d+)\)", e).group(1))  # type: ignore[union-attr]
        assert 1000 <= y <= 1600
    # em t=11 s aparecem no máximo 4 mensagens (2 eventos cada)
    at = [e for e in ev if e.split(",")[1] <= "0:00:11.00" < e.split(",")[2]]
    assert len(at) <= 8


def test_title_events_uppercase_and_subtitle_in_parentheses() -> None:
    ev = overlay.title_events("gaules não acreditou nisso", "caiu no bait", 1100, 7, 110)
    assert "GAULES" in ev[0] and "\\N" in ev[0]
    assert "(CAIU NO BAIT)" in ev[1]
    assert overlay.title_events("", "", 1100, 7, 110) == []


def test_name_color_is_stable() -> None:
    assert overlay.name_color("Gaules") == overlay.name_color("gaules")
