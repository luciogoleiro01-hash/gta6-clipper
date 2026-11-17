"""Tirar pausas longas (spec 002, US15, FR-030, research R26, T205).

Os tempos aqui são do vídeo final antes do corte de pausas (0 = início da janela). Silêncios sem palavra maiores que
`pause_max` viram cortes secos, deixando `pad` segundos de respiro de cada lado. Legenda, emojis e enquadramento
são remapeados para o tempo depois dos cortes.
"""

from __future__ import annotations

from collections.abc import Sequence

from clipper.postprocess.captions import W_, WordLike

Segment = tuple[float, float]


def keep_segments(words: Sequence[WordLike], duration: float, pause_max: float = 1.2,
                  pad: float = 0.25) -> list[Segment]:
    """Trechos a manter. Sem palavras ou sem pausa longa → o vídeo inteiro."""
    if not words:
        return [(0.0, duration)]
    segs: list[Segment] = []
    cur_start = 0.0
    prev_end = 0.0
    for w in words:
        if w.start - prev_end > pause_max:
            cut_from = prev_end + pad if prev_end > 0 else 0.0
            cut_to = w.start - pad
            if cut_to - cut_from > 0.2:
                if cut_from > cur_start:
                    segs.append((round(cur_start, 3), round(cut_from, 3)))
                cur_start = cut_to
        prev_end = max(prev_end, w.end)
    if duration - prev_end > pause_max:
        segs.append((round(cur_start, 3), round(min(duration, prev_end + pad), 3)))
    else:
        segs.append((round(cur_start, 3), round(duration, 3)))
    return [s for s in segs if s[1] - s[0] > 0.05]


def remap(t: float, segs: Sequence[Segment]) -> float | None:
    """Tempo original → tempo depois dos cortes (None se caiu num trecho removido)."""
    acc = 0.0
    for a, b in segs:
        if a <= t <= b:
            return round(acc + (t - a), 3)
        acc += b - a
    return None


def total(segs: Sequence[Segment]) -> float:
    return round(sum(b - a for a, b in segs), 3)


def select_expr(segs: Sequence[Segment]) -> str:
    return "+".join(f"between(t\\,{a:.3f}\\,{b:.3f})" for a, b in segs)


def remap_words(words: Sequence[WordLike], segs: Sequence[Segment]) -> list[W_]:
    out = []
    for w in words:
        s, e = remap(w.start, segs), remap(w.end, segs)
        if s is None:
            continue
        out.append(W_(s, e if e is not None else s + (w.end - w.start), w.text))
    return out


def is_trivial(segs: Sequence[Segment], duration: float) -> bool:
    return len(segs) == 1 and segs[0][0] <= 0.01 and segs[0][1] >= duration - 0.01
