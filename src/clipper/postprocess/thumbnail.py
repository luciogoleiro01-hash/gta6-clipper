"""Capas no estilo dos cortes de podcast: rosto do streamer recortado e grande, frase do gancho em letras
grossas com a palavra forte em amarelo, fundo do jogo e etiqueta com o nome do streamer (Art. III).

Gera `<vertical>.capa.jpg` (1280×720, YouTube) e `<vertical>.capa_vertical.jpg` (1080×1920, capa do TikTok).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FONT = ROOT / "assets" / "fonts" / "Anton-Regular.ttf"
YELLOW = (255, 230, 0)
WHITE = (255, 255, 255)
NIGHT = (21, 18, 46)
MAGENTA = (255, 61, 139)
ORANGE = (255, 181, 71)
PLATFORM_COLORS = {"twitch": (123, 75, 216), "youtube": (217, 54, 54), "kick": (46, 158, 79)}
STOP = {"o", "a", "os", "as", "de", "do", "da", "dos", "das", "no", "na", "nos", "nas", "e", "um", "uma", "que",
        "pra", "para", "com", "em", "por", "ao", "se", "eu", "ele", "ela", "isso", "esse", "essa", "nisso"}


@dataclass(frozen=True)
class Shot:
    t: float          # segundos no arquivo
    face: tuple[int, int, int, int] | None   # x, y, w, h no quadro original
    score: float


def _norm(w: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", w.lower()) if unicodedata.category(c) != "Mn")


def split_lines(text: str, max_lines: int = 3) -> list[str]:
    """Quebra a frase em até 3 linhas parecidas no tamanho (cabe mais grande do que uma linha só)."""
    words = text.upper().split()
    if len(words) <= 2:
        return [" ".join(words)] if words else []
    n = min(max_lines, max(2, round(len(" ".join(words)) / 11)))
    best: list[str] = [" ".join(words)]
    best_cost = float("inf")

    def rec(i: int, left: int, acc: list[str]) -> None:
        nonlocal best, best_cost
        if left == 1:
            lines = acc + [" ".join(words[i:])]
            lens = [len(x) for x in lines]
            cost = max(lens) * 10 + (max(lens) - min(lens))
            if cost < best_cost:
                best, best_cost = lines, cost
            return
        for j in range(i + 1, len(words) - left + 2):
            rec(j, left - 1, acc + [" ".join(words[i:j])])

    rec(0, min(n, len(words)), [])
    return best


def highlight_words(lines: list[str], keyword: callable | None = None) -> set[int]:  # type: ignore[valid-type]
    """Índices (na frase inteira) das palavras que vão em amarelo: as palavras fortes, ou a última linha."""
    words = [w for ln in lines for w in ln.split()]
    picked = {i for i, w in enumerate(words) if keyword and keyword(re.sub(r"[^\w]", "", w))}
    if not picked and lines:
        start = len(words) - len(lines[-1].split())
        picked = {i for i in range(start, len(words)) if _norm(re.sub(r"[^\w]", "", words[i])) not in STOP}
    return picked


def pick_shot(src: Path, start: float, end: float, samples: int = 24) -> Shot:
    """O quadro com o rosto maior e mais nítido (de preferência perto do pico, no meio do trecho)."""
    import cv2  # type: ignore[import-not-found]

    from clipper.postprocess.reframe import YUNET, make_detector

    cap = cv2.VideoCapture(str(src))
    fw, fh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    dw = 960
    scale = dw / max(1, fw)
    dh = int(round(fh * scale))
    yn = None
    if YUNET.is_file() and hasattr(cv2, "FaceDetectorYN"):
        yn = cv2.FaceDetectorYN.create(str(YUNET), "", (dw, dh), 0.6, 0.3, 20)

    def detect(img):  # type: ignore[no-untyped-def]
        if yn is not None:
            _, faces = yn.detect(img)
            return [tuple(float(v) for v in f) for f in (faces if faces is not None else [])]
        base = make_detector(dw, dh)
        return [(*d[:4], *([0.0] * 10), d[4]) for d in (base(img) if base else [])]

    best = Shot((start + end) / 2, None, -1.0)
    span = max(0.5, end - start)
    for i in range(samples):
        t = start + span * (0.1 + 0.8 * i / max(1, samples - 1))
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        dets = detect(cv2.resize(frame, (dw, dh)))
        if not dets:
            continue
        d = max(dets, key=lambda d: d[2] * d[3] * d[14])
        x, y, w, h, conf = d[0], d[1], d[2], d[3], d[14]
        # rosto de frente e olhando para a câmera: olhos bem separados e acima do meio do rosto
        eye_dx = abs(d[6] - d[4]) / max(1.0, w)
        eyes_y = ((d[5] + d[7]) / 2 - y) / max(1.0, h)
        frontal = min(1.0, eye_dx / 0.42) if d[4] else 0.8
        up = 1.0 if eyes_y < 0.45 else max(0.4, 1 - (eyes_y - 0.45) * 3)
        bx = (int(x / scale), int(y / scale), int(w / scale), int(h / scale))
        roi = frame[max(0, bx[1]):bx[1] + bx[3], max(0, bx[0]):bx[0] + bx[2]]
        sharp = cv2.Laplacian(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() if roi.size else 0
        center = 1 - abs((t - start) / span - 0.55)
        score = conf * (bx[2] * bx[3]) ** 0.5 * min(sharp, 400) ** 0.5 * (0.7 + 0.3 * center) * frontal ** 2 * up
        if score > best.score:
            best = Shot(t, bx, score)
    cap.release()
    return best


def read_frame(src: Path, t: float):  # type: ignore[no-untyped-def]
    import cv2  # type: ignore[import-not-found]

    cap = cv2.VideoCapture(str(src))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("não consegui ler o quadro para a capa")
    return frame


def cutout(frame, face: tuple[int, int, int, int], area: tuple[int, int, int, int] | None):  # type: ignore[no-untyped-def]
    """Recorta o streamer (cabeça e ombros) com fundo transparente. Devolve imagem RGBA do Pillow."""
    import cv2  # type: ignore[import-not-found]
    import numpy as np
    from PIL import Image

    fh, fw = frame.shape[:2]
    x, y, w, h = face
    # janela: a facecam (se conhecida) ou um retângulo em volta do rosto
    if area:
        ax, ay, aw, ah = area
    else:
        ax, ay, aw, ah = x - w * 1.6, y - h * 0.8, w * 4.2, h * 3.4
    ax, ay = int(max(0, ax)), int(max(0, ay))
    aw, ah = int(min(fw - ax, aw)), int(min(fh - ay, ah))
    crop = frame[ay:ay + ah, ax:ax + aw].copy()
    fx, fy = x - ax, y - ay
    mask = np.full(crop.shape[:2], cv2.GC_PR_BGD, np.uint8)
    # corpo provável: elipse sob o rosto; rosto: certo
    body = np.zeros_like(mask)
    cv2.ellipse(body, (int(fx + w / 2), int(fy + h * 2.1)), (int(w * 1.5), int(h * 1.5)), 0, 0, 360, 1, -1)
    mask[body == 1] = cv2.GC_PR_FGD
    head = np.zeros_like(mask)
    cv2.ellipse(head, (int(fx + w / 2), int(fy + h * 0.45)), (int(w * 0.62), int(h * 0.78)), 0, 0, 360, 1, -1)
    mask[head == 1] = cv2.GC_FGD
    border = max(2, int(min(aw, ah) * 0.05))
    mask[:border, :] = cv2.GC_BGD
    mask[:, :border] = cv2.GC_BGD
    mask[:, -border:] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(crop, mask, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
        alpha = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    except cv2.error:
        alpha = (body | head) * 255
    # fica só com a parte ligada ao rosto, fecha buracos e suaviza a borda
    n, lab = cv2.connectedComponents(alpha)
    cid = lab[int(min(lab.shape[0] - 1, fy + h / 2)), int(min(lab.shape[1] - 1, fx + w / 2))]
    if cid:
        alpha = np.where(lab == cid, 255, 0).astype(np.uint8)
    k = max(3, int(w * 0.08)) | 1
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    # o corpo some na base da facecam: corta reto lá embaixo (como nas capas de podcast)
    alpha[-border:, :] = alpha[-border - 1:-border, :] if ah > border + 1 else alpha[-border:, :]
    # nada muito longe do rosto (cadeira, luzes e enfeites da facecam)
    cx = int(fx + w / 2)
    alpha[:, :max(0, cx - int(w * 1.75))] = 0
    alpha[:, cx + int(w * 1.75):] = 0
    alpha = cv2.GaussianBlur(alpha, (0, 0), max(1.0, w * 0.012))
    # a base some num degradê, para o corte reto da facecam não aparecer
    fade = max(4, int(ah * 0.18))
    ramp = np.linspace(1.0, 0.0, fade)[:, None]
    alpha[-fade:, :] = (alpha[-fade:, :] * ramp).astype(np.uint8)
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(np.dstack([rgb, alpha]), "RGBA")
    return img, (fx, fy, w, h)


def _enhance(img):  # type: ignore[no-untyped-def]
    from PIL import ImageEnhance, ImageFilter

    rgb, a = img.convert("RGB"), img.getchannel("A")
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2))
    rgb = ImageEnhance.Contrast(rgb).enhance(1.12)
    rgb = ImageEnhance.Color(rgb).enhance(1.18)
    rgb.putalpha(a)
    return rgb


def _outline(person, px: int):  # type: ignore[no-untyped-def]
    """Contorno branco grosso em volta do recorte, mais a sombra, como nas capas de podcast."""
    from PIL import Image, ImageFilter

    a = person.getchannel("A")
    grown = a.filter(ImageFilter.MaxFilter(px * 2 + 1)).point(lambda v: 255 if v > 40 else 0)
    grown = grown.filter(ImageFilter.GaussianBlur(1.2))
    # o contorno também some no degradê da base
    fade = max(4, int(person.height * 0.20))
    ramp = Image.linear_gradient("L").resize((person.width, fade)).point(lambda v: 255 - v)
    mask = Image.new("L", person.size, 255)
    mask.paste(ramp, (0, person.height - fade))
    from PIL import ImageChops

    grown = ImageChops.multiply(grown, mask)
    stroke = Image.new("RGBA", person.size, WHITE + (0,))
    stroke.putalpha(grown)
    shadow = Image.new("RGBA", person.size, (0, 0, 0, 0))
    shadow.putalpha(grown.filter(ImageFilter.GaussianBlur(px * 1.6)).point(lambda v: int(v * 0.75)))
    out = Image.new("RGBA", person.size, (0, 0, 0, 0))
    out.alpha_composite(shadow, (px // 2, px))
    out.alpha_composite(stroke)
    out.alpha_composite(person)
    return out


def _background(frame, size: tuple[int, int], hide: tuple[int, int, int, int] | None, blur: float):  # type: ignore[no-untyped-def]
    """O jogo preenchendo a capa, escurecido, com a facecam original borrada para não aparecer duas vezes."""
    import cv2  # type: ignore[import-not-found]
    from PIL import Image, ImageEnhance, ImageFilter

    img = frame.copy()
    if hide:
        x, y, w, h = hide
        roi = img[y:y + h, x:x + w]
        if roi.size:
            img[y:y + h, x:x + w] = cv2.GaussianBlur(roi, (0, 0), 25)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    W, H = size
    s = max(W / pil.width, H / pil.height) * 1.08
    pil = pil.resize((int(pil.width * s), int(pil.height * s)), Image.LANCZOS)
    left, top = (pil.width - W) // 2, (pil.height - H) // 2
    pil = pil.crop((left, top, left + W, top + H))
    if blur:
        pil = pil.filter(ImageFilter.GaussianBlur(blur))
    pil = ImageEnhance.Brightness(pil).enhance(0.78)
    pil = ImageEnhance.Color(pil).enhance(1.25)
    return pil.convert("RGBA")


def _gradient(size: tuple[int, int], horizontal: bool, strength: int = 215):  # type: ignore[no-untyped-def]
    """Escurece o lado do texto (noite de Vice City) e dá um brilho magenta-laranja do lado do rosto."""
    from PIL import Image

    W, H = size
    g = Image.new("RGBA", size)
    px = g.load()
    for i in range(W if horizontal else H):
        f = i / ((W if horizontal else H) - 1)
        dark = int(strength * max(0.0, 1 - f * 1.6)) if horizontal else int(strength * max(0.0, (f - 0.35) / 0.65))
        for j in range(H if horizontal else W):
            px[(i, j) if horizontal else (j, i)] = NIGHT + (dark,)
    return g


def _glow(size: tuple[int, int], center: tuple[int, int], radius: int):  # type: ignore[no-untyped-def]
    from PIL import Image, ImageDraw, ImageFilter

    g = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    cx, cy = center
    d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=MAGENTA + (150,))
    d.ellipse((cx - radius * 0.6, cy - radius * 0.4, cx + radius * 0.7, cy + radius * 0.8), fill=ORANGE + (120,))
    return g.filter(ImageFilter.GaussianBlur(radius * 0.45))


def _font(size: int):  # type: ignore[no-untyped-def]
    from PIL import ImageFont

    return ImageFont.truetype(str(FONT), size) if FONT.exists() else ImageFont.load_default(size)


def draw_headline(img, lines: list[str], box: tuple[int, int, int, int], yellow: set[int],  # type: ignore[no-untyped-def]
                  align: str = "left", max_size: int = 230) -> int:
    """Escreve as linhas no maior tamanho que cabe em `box` (x, y, w, h). Devolve a altura usada."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img)
    x0, y0, bw, bh = box
    size = max_size
    while size > 30:
        f = _font(size)
        widths = [d.textlength(ln, font=f) for ln in lines]
        lh = int(size * 1.02)
        if max(widths) <= bw and lh * len(lines) <= bh:
            break
        size -= 4
    f = _font(size)
    lh = int(size * 1.02)
    stroke = max(4, size // 14)
    total = lh * len(lines)
    y = y0 + (bh - total) // 2
    idx = 0
    for ln in lines:
        words = ln.split()
        space = d.textlength(" ", font=f)
        lw = sum(d.textlength(w, font=f) for w in words) + space * (len(words) - 1)
        x = x0 if align == "left" else x0 + (bw - lw) / 2
        for w in words:
            color = YELLOW if idx in yellow else WHITE
            d.text((x + stroke * 0.6, y + stroke * 0.9), w, font=f, fill=(0, 0, 0, 170))  # sombra
            d.text((x, y), w, font=f, fill=color, stroke_width=stroke, stroke_fill=(0, 0, 0))
            x += d.textlength(w, font=f) + space
            idx += 1
        y += lh
    return total


def draw_tag(img, text: str, xy: tuple[int, int], color: tuple[int, int, int], size: int,  # type: ignore[no-untyped-def]
             anchor_right: bool = False) -> None:
    """Etiqueta com o nome do streamer (crédito visível também na capa)."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img)
    f = _font(size)
    tw = d.textlength(text, font=f)
    pad_x, pad_y = int(size * 0.55), int(size * 0.28)
    x, y = xy
    if anchor_right:
        x -= int(tw + pad_x * 2)
    d.rounded_rectangle((x, y, x + tw + pad_x * 2, y + size + pad_y * 2), radius=int(size * 0.35), fill=color + (255,))
    d.text((x + pad_x, y + pad_y - size * 0.08), text, font=f, fill=WHITE)


def make_thumbnails(src: Path, start: float, end: float, hook: str, streamer: str, platform: str,
                    out_base: Path, area: tuple[int, int, int, int] | None = None,
                    keyword: callable | None = None) -> dict[str, str]:  # type: ignore[valid-type]
    """Cria as duas capas e devolve {"youtube": caminho, "tiktok": caminho}."""
    from PIL import Image

    shot = pick_shot(src, start, end)
    frame = read_frame(src, shot.t)
    lines = split_lines(hook or streamer) or [streamer.upper()]
    yellow = highlight_words(lines, keyword)
    name = streamer.upper()
    tag_color = PLATFORM_COLORS.get(platform, MAGENTA)
    person = None
    face_box = (0, 0, 1, 1)
    if shot.face:
        person, face_box = cutout(frame, shot.face, area)
        person = _enhance(person)
    hide = area if area else None
    out: dict[str, str] = {}

    # ---- 1280×720 (YouTube) ----
    W, H = 1280, 720
    img = _background(frame, (W, H), hide, blur=1.5)
    img.alpha_composite(_gradient((W, H), horizontal=True))
    if person is not None:
        # o corpo encosta na borda de baixo e o rosto fica perto de 42% da altura, com no máximo 52% de tamanho
        below = person.height - (face_box[1] + face_box[3] / 2)
        k = min((H * 0.60) / max(1.0, below), (H * 0.40) / face_box[3])
        pw, ph = int(person.width * k), int(person.height * k)
        p = _outline(person.resize((pw, ph), Image.LANCZOS), 10)
        fcx = (face_box[0] + face_box[2] / 2) * k
        px, py = int(W * 0.75 - fcx), H - ph + 12
        img.alpha_composite(_glow((W, H), (int(W * 0.76), int(H * 0.5)), int(H * 0.5)))
        img.alpha_composite(p, (px, py))
        text_box = (44, 34, int(W * 0.54), H - 150)
    else:
        text_box = (60, 40, W - 120, H - 170)
    draw_headline(img, lines, text_box, yellow)
    draw_tag(img, name, (52, H - 104), tag_color, 54)
    yt = out_base.with_name(out_base.name + ".capa.jpg")
    img.convert("RGB").save(yt, quality=92)
    out["youtube"] = str(yt)

    # ---- 1080×1920 (capa do TikTok) ----
    W, H = 1080, 1920
    img = _background(frame, (W, H), hide, blur=6)
    img.alpha_composite(_gradient((W, H), horizontal=False, strength=235))
    if person is not None:
        below = person.height - (face_box[1] + face_box[3] / 2)
        k = min((H * 0.30) / max(1.0, below), (H * 0.22) / face_box[3], W * 1.2 / person.width)
        pw, ph = int(person.width * k), int(person.height * k)
        p = _outline(person.resize((pw, ph), Image.LANCZOS), 12)
        fcx = (face_box[0] + face_box[2] / 2) * k
        px, py = int(W / 2 - fcx), int(H * 0.66) - ph
        img.alpha_composite(_glow((W, H), (W // 2, int(H * 0.38)), int(W * 0.55)))
        img.alpha_composite(p, (px, py))
        draw_headline(img, lines, (60, int(H * 0.60), W - 120, int(H * 0.28)), yellow, align="center", max_size=230)
    else:
        draw_headline(img, lines, (60, int(H * 0.3), W - 120, int(H * 0.4)), yellow, align="center", max_size=240)
    tag_w = _font(64).getlength(name) + 2 * int(64 * 0.55)
    draw_tag(img, name, (int((W - tag_w) / 2), int(H * 0.905)), tag_color, 64)
    tk = out_base.with_name(out_base.name + ".capa_vertical.jpg")
    img.convert("RGB").save(tk, quality=92)
    out["tiktok"] = str(tk)
    return out
