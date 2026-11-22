"""Legenda dinâmica, gancho e emojis (spec 002, US11/US12, FR-023–026, research R22/R23, T203).

- Blocos de até N palavras; em modo karaokê há um evento por palavra falada: o bloco inteiro na cor da legenda e a
  palavra do momento em outra cor com um "pulo" curto.
- Palavras-chave (reação, nomes do GTA, números) ganham a cor de destaque.
- Gancho: título em caixa de alto contraste nos primeiros segundos.
- Emojis: no máximo um a cada `emoji_intervalo_min` segundos, só quando a fala tem um gatilho claro. O ASS não
  desenha emoji colorido, então aqui só se decide QUAL e QUANDO; o vertical sobrepõe o PNG (Twemoji, CC-BY 4.0).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from clipper.postprocess.style import Style, ass_color, ass_inline

ROOT = Path(__file__).resolve().parents[3]
EMOJI_DIR = ROOT / "assets" / "emoji"
W, H = 1080, 1920


class WordLike(Protocol):
    @property
    def start(self) -> float: ...
    @property
    def end(self) -> float: ...
    @property
    def text(self) -> str: ...


@dataclass(frozen=True)
class W_:  # palavra simples (quando o texto vem do editor)
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class EmojiCue:
    start: float
    end: float
    code: str  # nome do PNG em assets/emoji (ex.: 1f602)

    @property
    def path(self) -> Path:
        return EMOJI_DIR / f"{self.code}.png"


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", t)


# ---------- palavras-chave ----------
KEYWORDS = {
    # reação
    "caraca", "caramba", "nossa", "mds", "socorro", "mano", "vei", "brabo", "insano", "absurdo", "surreal",
    "incrivel", "lindo", "perfeito", "bizarro", "doideira", "loucura", "louco", "maluco", "uau", "naoo",
    "corre", "fuga", "foge", "cuidado", "morreu", "morri", "mataram", "matou", "explodiu", "bugou", "bug",
    "gol", "ganhei", "ganhamos", "venci", "perdi", "perdemos", "clipa", "clip", "omg", "wow", "insane", "crazy",
    "run", "dead", "help",
    # GTA
    "gta", "vice", "city", "leonida", "lucia", "jason", "rockstar", "policia", "procurado", "estrelas", "estrela",
    "assalto", "banco", "dinheiro", "grana", "carro", "moto", "helicoptero", "aviao", "mapa", "missao", "tiro",
    "arma", "cops", "heist", "wanted",
}
_LAUGH = re.compile(r"^(k{3,}|(ha){2,}h?|(rs){2,}|(he){2,}|kk+)$")


def is_keyword(text: str) -> bool:
    n = norm(text)
    if not n:
        return False
    if n.isdigit() or _LAUGH.match(n):
        return True
    if re.match(r"^n[a]{0,1}o{3,}$|^na+o+$", n) and len(n) > 3:  # nãoooo
        return True
    return n in KEYWORDS


# ---------- emojis ----------
EMOJI_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(k{3,}|(ha){2,}h?|(rs){2,}|kk+|risada|rindo)$"), "1f602"),            # 😂
    (re.compile(r"^(caraca|caramba|mds|nossa|socorro|uau|omg|wow|naoo+|na+o{2,})$"), "1f631"),  # 😱
    (re.compile(r"^(morreu|morri|mataram|matou|dead|morte|morto)$"), "1f480"),           # 💀
    (re.compile(r"^(policia|procurado|estrelas?|cops|wanted|viatura|sirene)$"), "1f6a8"),  # 🚨
    (re.compile(r"^(explodiu|explosao|bomba|explode|boom)$"), "1f4a5"),                  # 💥
    (re.compile(r"^(dinheiro|grana|assalto|banco|heist|milhao|milhoes|rico)$"), "1f4b0"),  # 💰
    (re.compile(r"^(carro|carrao|moto|corrida|acelera)$"), "1f697"),                      # 🚗
    (re.compile(r"^(brabo|insano|absurdo|fogo|surreal|lindo|perfeito|insane)$"), "1f525"),  # 🔥
    (re.compile(r"^(olha|olhem|viu|repara|ve)$"), "1f440"),                              # 👀
    (re.compile(r"^(chorar|chorando|choro|triste)$"), "1f62d"),                          # 😭
    (re.compile(r"^(ganhei|ganhamos|venci|campeao|gol|vitoria)$"), "1f3c6"),             # 🏆
    (re.compile(r"^(raiva|odio|irritado|puto)$"), "1f621"),                              # 😡
    (re.compile(r"^(mapa|gigante|enorme|tamanho)$"), "1f92f"),                           # 🤯
    (re.compile(r"^(sera|pensa|pensando|hmm)$"), "1f914"),                               # 🤔
    (re.compile(r"^(gracas|amem|aleluia|obrigado)$"), "1f64f"),                          # 🙏
]


WEAK_EMOJIS = {"1f440", "1f914"}  # 👀 🤔: só se não houver gatilho mais forte logo em seguida


def emoji_for(text: str) -> str | None:
    n = norm(text)
    for pat, code in EMOJI_RULES:
        if pat.match(n):
            return code
    return None


def plan_emojis(words: Sequence[WordLike], min_gap: float = 4.0, show: float = 1.3,
                available: set[str] | None = None) -> list[EmojiCue]:
    avail = available if available is not None else {p.stem for p in EMOJI_DIR.glob("*.png")}
    found = [(w.start, c) for w in words if (c := emoji_for(w.text)) and c in avail]
    cues: list[EmojiCue] = []
    for t, code in found:
        if code in WEAK_EMOJIS and any(c not in WEAK_EMOJIS and t < t2 <= t + 1.5 for t2, c in found):
            continue
        if cues and t - cues[-1].start < min_gap:
            continue
        cues.append(EmojiCue(t, t + show, code))
    return cues


# ---------- blocos ----------
def group_words(words: Sequence[WordLike], max_words: int = 3, max_chars: int = 20,
                max_gap: float = 0.7) -> list[list[WordLike]]:
    groups: list[list[WordLike]] = []
    cur: list[WordLike] = []
    for w in words:
        if cur and (len(cur) >= max_words or w.start - cur[-1].end > max_gap
                    or len(" ".join(x.text for x in cur)) + 1 + len(w.text) > max_chars):
            groups.append(cur)
            cur = []
        cur.append(w)
        if w.text.endswith((".", "!", "?")):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _clean(text: str, upper: bool = True) -> str:
    t = text.replace("{", "(").replace("}", ")").replace("\\", "/").replace("\n", " ").strip()
    return t.upper() if upper else t


def _t(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


@dataclass(frozen=True)
class CaptionEvent:
    start: float
    end: float
    text: str  # já com códigos ASS


def caption_events(words: Sequence[WordLike], style: Style) -> list[CaptionEvent]:
    """Eventos sem sobreposição (sobrepor vira duas linhas empilhadas na tela)."""
    groups = group_words(words, max_words=style.legenda_palavras_por_bloco)
    active = ass_inline(style.legenda_cor_ativa)
    hot = ass_inline(style.legenda_cor_destaque)
    pulo = style.legenda_pulo
    upper = getattr(style, "legenda_maiusculas", True)
    # marca-texto: contorno grosso colorido atrás da palavra falada (fica como um bloco de cor)
    marker = (f"\\3c{ass_inline(style.legenda_cor_marcador)}\\bord{style.legenda_contorno + 14}\\shad0"
              if getattr(style, "legenda_marcador", False) else "")
    events: list[CaptionEvent] = []

    def render(group: list[WordLike], k: int | None) -> str:
        parts = []
        for j, w in enumerate(group):
            txt = _clean(w.text, upper)
            if j == k:
                anim = (f"\\t(0,80,\\fscx{pulo}\\fscy{pulo})\\t(80,160,\\fscx100\\fscy100)" if pulo > 100 else "")
                parts.append(f"{{\\c{active}{marker}{anim}}}{txt}{{\\r}}")
            elif is_keyword(w.text):
                parts.append(f"{{\\c{hot}}}{txt}{{\\r}}")
            else:
                parts.append(txt)
        return " ".join(parts)

    for g, group in enumerate(groups):
        nxt = groups[g + 1][0].start if g + 1 < len(groups) else None
        g_end = group[-1].end
        tail = nxt if (nxt is not None and nxt - g_end < 0.6) else g_end + 0.3
        if style.legenda_karaoke:
            for k, w in enumerate(group):
                end = group[k + 1].start if k + 1 < len(group) else tail
                events.append(CaptionEvent(w.start, end, render(group, k)))
        else:
            events.append(CaptionEvent(group[0].start, tail, render(group, None)))
    # sem sobreposição e duração mínima
    out: list[CaptionEvent] = []
    for i, e in enumerate(events):
        start = max(e.start, out[-1].end) if out else e.start
        end = max(e.end, start + 0.12)
        if i + 1 < len(events):
            end = max(min(end, events[i + 1].start), start + 0.12)
        out.append(CaptionEvent(start, end, e.text))
    return out


def write_ass(path: Path, words: Sequence[WordLike], style: Style, font_name: str, caption_y: int,
              hook: str | None = None, duration: float | None = None, extra_styles: Sequence[str] = (),
              extra_events: Sequence[str] = ()) -> Path:
    """ASS completo: legenda (ancorada embaixo-centro em `caption_y`) + gancho no topo."""
    cor = ass_color(style.legenda_cor)
    preto = ass_color("#000000")
    sombra = ass_color("#000000", alpha=0x60)
    head = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Corte,{font_name},{style.legenda_tamanho},{cor},{cor},{preto},{sombra},-1,0,0,0,100,100,1,0,1,"
        f"{style.legenda_contorno},3,2,50,50,0,1",
        f"Style: Gancho,{font_name},{style.gancho_tamanho},{ass_color(style.gancho_cor_texto)},"
        f"{ass_color(style.gancho_cor_texto)},{ass_color(style.gancho_cor_fundo)},{ass_color('#000000', 0x80)},"
        f"-1,0,0,0,100,100,1,0,3,16,0,5,90,90,0,1",
        *extra_styles,
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    lines = list(head)
    if hook and hook.strip() and style.gancho and style.gancho_segundos > 0:
        until = min(style.gancho_segundos, duration) if duration else style.gancho_segundos
        lines.append(f"Dialogue: 2,{_t(0)},{_t(until)},Gancho,,0,0,0,,"
                     f"{{\\pos({W // 2},{style.gancho_y})\\fad(120,220)\\fscx92\\fscy92"
                     f"\\t(0,160,\\fscx100\\fscy100)}}{_clean(hook)}")
    for e in caption_events(words, style):
        lines.append(f"Dialogue: 0,{_t(e.start)},{_t(e.end)},Corte,,0,0,0,,{{\\pos({W // 2},{caption_y})}}{e.text}")
    lines.extend(extra_events)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def words_from_lines(blocks: Sequence[Sequence[float | str]], lines: Sequence[str]) -> list[W_]:
    """Texto corrigido no editor → palavras com tempo.

    Mesmo número de linhas que os blocos originais: cada linha fica no tempo do seu bloco. Senão, o intervalo
    falado inteiro é repartido pelo tamanho de cada linha. Dentro da linha, cada palavra recebe tempo
    proporcional ao seu número de letras.
    """
    lines = [ln.strip() for ln in lines if ln.strip()]
    if not lines:
        return []
    spans: list[tuple[float, float]]
    if len(lines) == len(blocks):
        spans = [(float(b[0]), float(b[1])) for b in blocks]
    else:
        start = float(blocks[0][0]) if blocks else 0.0
        end = float(blocks[-1][1]) if blocks else start + 1.5 * len(lines)
        total = sum(len(x) for x in lines) or 1
        spans, t = [], start
        for x in lines:
            d = (end - start) * len(x) / total
            spans.append((t, t + max(d, 0.3)))
            t += d
    out: list[W_] = []
    for (s, e), line in zip(spans, lines, strict=True):
        toks = line.split()
        total = sum(len(t) for t in toks) or 1
        t = s
        for tok in toks:
            d = (e - s) * len(tok) / total
            out.append(W_(round(t, 3), round(t + d, 3), tok))
            t += d
    return out


def blocks_of(words: Sequence[WordLike], style: Style) -> list[list[float | str]]:
    """Blocos (início, fim, texto) como o editor mostra: uma linha por bloco."""
    return [[round(g[0].start, 2), round(g[-1].end, 2), " ".join(w.text for w in g)]
            for g in group_words(words, max_words=style.legenda_palavras_por_bloco)]
