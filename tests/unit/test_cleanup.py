"""T205 — tirar pausas: só silêncios longos, com respiro, e tempos remapeados."""

from __future__ import annotations

from clipper.postprocess.captions import W_
from clipper.postprocess.cleanup import is_trivial, keep_segments, remap, remap_words, select_expr, total


def test_long_pauses_removed_with_padding() -> None:
    words = [W_(0.5, 1.0, "oi"), W_(1.2, 1.6, "mano"), W_(5.0, 5.4, "olha"), W_(5.5, 6.0, "isso"),
             W_(6.8, 7.2, "kkk")]
    segs = keep_segments(words, 12.0, pause_max=1.2, pad=0.25)
    assert segs == [(0.0, 1.85), (4.75, 7.45)]
    assert total(segs) == 4.55
    assert remap(5.0, segs) == 2.1 and remap(3.0, segs) is None
    ws = remap_words(words, segs)
    assert [w.text for w in ws] == ["oi", "mano", "olha", "isso", "kkk"] and ws[2].start == 2.1
    assert select_expr(segs) == "between(t\\,0.000\\,1.850)+between(t\\,4.750\\,7.450)"


def test_no_pause_is_trivial() -> None:
    words = [W_(0.1, 0.5, "a"), W_(0.9, 1.3, "b")]
    segs = keep_segments(words, 2.0)
    assert is_trivial(segs, 2.0)
    assert keep_segments([], 9.0) == [(0.0, 9.0)]
