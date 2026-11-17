"""T203 — legenda karaokê, palavras-chave, gancho, emojis e texto vindo do editor."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from clipper.postprocess.captions import (
    W_,
    blocks_of,
    caption_events,
    emoji_for,
    is_keyword,
    plan_emojis,
    words_from_lines,
    write_ass,
)
from clipper.postprocess.style import Style


def _w(*items: tuple[float, float, str]) -> list[W_]:
    return [W_(a, b, t) for a, b, t in items]


WORDS = _w((0.0, 0.3, "olha"), (0.3, 0.6, "a"), (0.6, 1.0, "polícia!"),
           (1.5, 1.8, "kkkkk"), (1.8, 2.2, "caraca"), (2.2, 2.6, "mano"), (4.0, 4.4, "100"), (4.4, 4.8, "estrelas"))


def test_keywords() -> None:
    for w in ("polícia!", "kkkkk", "Caraca", "100", "nãooo", "GTA", "Leonida"):
        assert is_keyword(w), w
    for w in ("a", "o", "então", "tipo"):
        assert not is_keyword(w), w


def test_karaoke_one_event_per_word_no_overlap() -> None:
    ev = caption_events(WORDS, Style())
    assert len(ev) == len(WORDS)
    assert all(a.end <= b.start + 1e-9 for a, b in zip(ev, ev[1:], strict=False))
    first = ev[0].text
    assert first.startswith("{\\c&HFFFFFF&\\t(0,80,\\fscx114") and "OLHA" in first  # palavra ativa
    assert "{\\c&H6EFF3C&}POLÍCIA!" in first                                          # destaque
    ev2 = caption_events(WORDS, replace(Style(), legenda_karaoke=False))
    assert len(ev2) == 3 and "\\t(" not in ev2[0].text


def test_emojis_spaced_and_known() -> None:
    assert emoji_for("kkkkkk") == "1f602" and emoji_for("POLÍCIA") == "1f6a8" and emoji_for("mesa") is None
    cues = plan_emojis(WORDS, min_gap=3.5, available={"1f602", "1f6a8", "1f631"})
    assert [c.code for c in cues] == ["1f6a8", "1f6a8"]  # polícia em 0.6 e estrelas em 4.4 (kkkk cai no intervalo)
    assert cues[1].start - cues[0].start >= 3.5
    assert len(plan_emojis(WORDS, min_gap=4.0, available={"1f6a8"})) == 1
    weak = plan_emojis(WORDS, min_gap=4.0, available={"1f440", "1f6a8"})
    assert weak[0].code == "1f6a8"  # "olha" (👀) cede para "polícia" (🚨) logo depois


def test_ass_has_hook_and_caption(tmp_path: Path) -> None:
    p = write_ass(tmp_path / "a.ass", WORDS, Style(), "Pricedown Black", caption_y=946,
                  hook="ele não acreditou no mapa", duration=20)
    txt = p.read_text(encoding="utf-8")
    assert "Style: Gancho,Pricedown Black,64" in txt and ",3,16,0,5," in txt   # caixa opaca
    assert "Dialogue: 2,0:00:00.00,0:00:03.50,Gancho" in txt and "ELE NÃO ACREDITOU NO MAPA" in txt
    assert txt.count("Style: Corte") == 1 and "\\pos(540,946)" in txt
    no_hook = write_ass(tmp_path / "b.ass", WORDS, replace(Style(), gancho=False), "X", 946, hook="oi")
    assert "Gancho,," not in no_hook.read_text(encoding="utf-8")


def test_editor_lines_back_to_words() -> None:
    blocks = blocks_of(WORDS, Style())
    assert [b[2] for b in blocks] == ["olha a polícia!", "kkkkk caraca mano", "100 estrelas"]
    words = words_from_lines(blocks, ["olha a viatura!", "kkkkk caraca mano", "cem estrelas"])
    assert [w.text for w in words][:3] == ["olha", "a", "viatura!"]
    assert words[0].start == 0.0 and abs(words[2].end - 1.0) < 1e-6
    more = words_from_lines(blocks, ["uma", "duas linhas", "três", "quatro"])
    assert more[0].start == 0.0 and abs(more[-1].end - 4.8) < 0.01
