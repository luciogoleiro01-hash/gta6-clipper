"""Estilo KaBuM (referência do operador, 18/11): título branco fixo na divisa câmera/jogo, aviso de spoiler na
abertura e zoom no rosto no pico da reação. Gera PNGs que o ffmpeg põe por cima do vídeo.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from clipper.postprocess.captions import EMOJI_DIR, EMOJI_RULES

ROOT = Path(__file__).resolve().parents[3]
FONT = ROOT / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"
TITLE_FONT = ROOT / "assets" / "fonts" / "Anton-Regular.ttf"
DEFAULT_EMOJI = "1f525"  # 🔥
_EMOJI_CHARS = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")


def pick_emoji(text: str) -> str:
    """Emoji do fim do título: o da primeira palavra que tem regra (😂, 🚨...), ou 🔥."""
    from clipper.postprocess.captions import norm

    for w in text.split():
        n = norm(w)
        for pat, code in EMOJI_RULES:
            if pat.match(n) and (EMOJI_DIR / f"{code}.png").exists():
                return code
    return DEFAULT_EMOJI


def balance(text: str, max_lines: int = 2) -> list[str]:
    # "GTA 6" / "GTA VI" nunca quebra no meio (junta com "~" e devolve o espaço no fim)
    text = re.sub(r"\bGTA\s+(6|VI)\b", lambda m: "GTA~" + m.group(1), text, flags=re.I)
    words = text.upper().split()
    if len(words) < 4 or max_lines < 2:
        return [" ".join(words).replace("~", " ")] if words else []
    best, cost = [" ".join(words)], 1e9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        c = max(len(a), len(b)) + 0.2 * abs(len(a) - len(b))
        if c < cost:
            best, cost = [a, b], c
    return [ln.replace("~", " ") for ln in best]


def headline_png(text: str, out: Path, width: int = 1080, max_size: int = 76, emoji: str | None = None) -> Path:
    """Título em branco (Montserrat ExtraBold), 2 linhas centradas, sombra curta e emoji colorido no fim."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    clean = _EMOJI_CHARS.sub("", text).strip()
    lines = balance(clean)
    code = emoji or pick_emoji(clean)
    em_path = EMOJI_DIR / f"{code}.png"
    max_w = int(width * 0.88)
    size = max_size
    probe = ImageDraw.Draw(Image.new("L", (10, 10)))
    while size > 28:
        f = ImageFont.truetype(str(FONT), size)
        widths = [probe.textlength(ln, font=f) for ln in lines]
        widths[-1] += size * 1.15 if em_path.exists() else 0
        if max(widths) <= max_w:
            break
        size -= 2
    f = ImageFont.truetype(str(FONT), size)
    lh = int(size * 1.18)
    h = lh * len(lines) + 24
    img = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(img), ImageDraw.Draw(shadow)
    y = 10
    em_xy = None
    for i, ln in enumerate(lines):
        lw = probe.textlength(ln, font=f) + (size * 1.15 if i == len(lines) - 1 and em_path.exists() else 0)
        x = (width - lw) / 2
        ds.text((x + 2, y + 4), ln, font=f, fill=(0, 0, 0, 230), stroke_width=3, stroke_fill=(0, 0, 0, 230))
        d.text((x, y), ln, font=f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(20, 20, 20, 255))
        if i == len(lines) - 1:
            em_xy = (int(x + probe.textlength(ln, font=f) + size * 0.15), int(y + size * 0.02))
        y += lh
    out_img = Image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(3)), img)
    if em_xy and em_path.exists():
        em = Image.open(em_path).convert("RGBA").resize((int(size * 1.0), int(size * 1.0)), Image.LANCZOS)
        out_img.alpha_composite(em, em_xy)
    out_img.save(out)
    return out


def spoiler_png(out: Path, size: tuple[int, int] = (1080, 1920)) -> Path:
    """Abertura "AVISO DE SPOILER": fundo escuro e "GTA VI" com as cores do canal (sem o logo oficial)."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = size
    img = Image.new("RGBA", size, (8, 6, 18, 255))
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(str(FONT), 64)
    t1 = "AVISO DE SPOILER"
    d.text(((W - d.textlength(t1, font=f1)) / 2, H * 0.40), t1, font=f1, fill=(255, 255, 255))
    f2 = ImageFont.truetype(str(TITLE_FONT), 230)
    t2 = "GTA VI"
    tw = d.textlength(t2, font=f2)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).text(((W - tw) / 2, H * 0.45), t2, font=f2, fill=255)
    grad = Image.new("RGBA", size)
    gp = ImageDraw.Draw(grad)
    top, bot = int(H * 0.45), int(H * 0.45 + 300)
    for yy in range(H):
        k = min(1.0, max(0.0, (yy - top) / max(1, bot - top)))
        gp.line([(0, yy), (W, yy)], fill=(255, int(61 + (181 - 61) * k), int(139 + (71 - 139) * k), 255))
    img.paste(grad, (0, 0), mask)
    img.save(out)
    return out


def loudest_moment(src: Path, start: float, dur: float, ffmpeg: str = "ffmpeg") -> float | None:
    """Segundo (desde `start`) com o meio segundo mais alto do áudio, longe das pontas. None se não der."""
    picos = loud_moments(src, start, dur, ffmpeg, max_n=1)
    return picos[0] if picos else None


def loud_moments(src: Path, start: float, dur: float, ffmpeg: str = "ffmpeg", max_n: int = 3,
                 min_gap: float = 6.0) -> list[float]:
    """Até `max_n` picos claros do áudio (segundos desde `start`), do mais alto ao mais baixo, separados por
    `min_gap` s e longe das pontas. Para o jogo de câmera: corta para o rosto em cada reação (22/11)."""
    import numpy as np

    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
                            "-i", str(src), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                           capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    pcm = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)
    win = 4000
    if pcm.size < win * 6:
        return []
    n = pcm.size // win
    rms = np.sqrt((pcm[: n * win].reshape(n, win) ** 2).mean(axis=1))
    lo, hi = 4, max(5, n - 4)          # nada nos 2 s do começo nem do fim
    if hi <= lo:
        return []
    claro = 1.6 * float(np.median(rms) + 1)   # sem pico claro: sem zoom
    out: list[float] = []
    for k in sorted(range(lo, hi), key=lambda i: -rms[i]):
        if rms[k] < claro or len(out) >= max_n:
            break
        t = k * 0.5
        if all(abs(t - o) >= min_gap for o in out):
            out.append(t)
    return out
