"""Render vertical 1080×1920 para Shorts/Reels/TikTok (FR-011, research R8).

Layouts:
- `auto` (padrão): detecta o rosto do streamer. Achou facecam → `stack`; rosto grande (live só de câmera)
  → `center`; não achou → `blur`.
- `stack`: facecam em cima (40% da tela) e jogo embaixo — o formato clássico de cortes.
- `blur`: a live inteira (16:9) no centro, fundo com a mesma imagem ampliada e borrada.
- `center`: recorte 9:16 do centro.

Crédito ao streamer é obrigatório (constituição, Art. III): sem texto de crédito o render falha.
Textos vão em arquivos ao lado do clipe e o ffmpeg roda nessa pasta, para não ter de escapar caminhos.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from clipper.tools import ffmpeg_has_encoder, ffmpeg_path

W, H = 1080, 1920
VIDEO_H = 608  # 1080 × 9/16
VIDEO_Y = (H - VIDEO_H) // 2
TOP_H = 830    # facecam no layout stack: ~43% da tela, como os cortes da KaBuM (18/11)
BOTTOM_H = H - TOP_H
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

# Fonte grossa e condensada, no estilo dos cortes (Impact no Windows); depois Arial Bold.
FONT_CANDIDATES = [
    "C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
]


# Fonte da legenda no estilo GTA. O arquivo NÃO vai para o repositório (a licença da Typodermic não
# permite redistribuir a fonte): o operador baixa e coloca em `fonts/`. Sem ela, fica a Impact.
PROJECT_FONTS = Path(__file__).resolve().parents[3] / "fonts"
CAPTION_FONT_HINTS = ("pricedown",)


def font_family(path: Path) -> str | None:
    """Nome da família (tabela `name`, ID 1) de um .ttf/.otf, que é o que a legenda ASS usa."""
    import struct

    try:
        data = path.read_bytes()
        num = struct.unpack(">H", data[4:6])[0]
        for i in range(num):
            tag, _cs, off, _ln = struct.unpack(">4sIII", data[12 + 16 * i: 28 + 16 * i])
            if tag != b"name":
                continue
            _fmt, count, str_off = struct.unpack(">HHH", data[off: off + 6])
            found: dict[int, str] = {}
            for j in range(count):
                plat, _enc, _lang, nid, ln, so = struct.unpack(">HHHHHH", data[off + 6 + 12 * j: off + 18 + 12 * j])
                if nid != 1:
                    continue
                raw = data[off + str_off + so: off + str_off + so + ln]
                found.setdefault(plat, raw.decode("utf-16-be" if plat in (0, 3) else "latin-1", errors="ignore"))
            name = found.get(3) or found.get(0) or found.get(1)
            return name.strip() if name else None
    except (OSError, struct.error):
        return None
    return None


def caption_font() -> tuple[Path, str] | None:
    """Pricedown (ou o arquivo em `LEGENDA_FONTE`) se estiver em fonts/ ou instalada no Windows."""
    forced = os.environ.get("LEGENDA_FONTE", "").strip()
    candidates: list[Path] = [Path(forced)] if forced else []
    dirs = [PROJECT_FONTS, Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts",
            Path("C:/Windows/Fonts")]
    for d in dirs:
        if d.is_dir():
            candidates += sorted(f for f in d.iterdir() if f.suffix.lower() in (".otf", ".ttf")
                                 and any(h in f.name.lower() for h in CAPTION_FONT_HINTS))
    for f in candidates:
        fam = font_family(f) if f.is_file() else None
        if fam:
            return f, fam
    return None


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Caption:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    w: int
    h: int


def find_overlay(src: Path, face: Box, fw: int, fh: int, samples: int = 12) -> Box | None:
    """Moldura da facecam: bordas que ficam paradas (média das bordas de vários quadros) em volta do rosto."""
    try:
        import cv2  # type: ignore[import-not-found]
        import numpy as np
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(src))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    acc, k = None, 0
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (i + 0.5) / samples))
        ok, frame = cap.read()
        if not ok:
            continue
        e = cv2.Canny(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 60, 160).astype(np.float32) / 255
        acc = e if acc is None else acc + e
        k += 1
    cap.release()
    if acc is None:
        return None
    acc /= k
    fx, fy, w, h = face.x, face.y, face.w, face.h
    # Rosto pequeno (streamer longe da câmera, ex.: coringa 47 px numa câmera de 480 px): a moldura fica a até
    # ~10 rostos de distância. O alcance da busca cresce quando o rosto é pequeno na tela (22/11).
    reach = 4 if w >= fw * 0.06 else 10
    xs0, xs1 = max(0, fx - w), min(fw, fx + 2 * w)

    def best_row(lo: int, hi: int, near: int) -> int | None:
        rows = [(float(acc[y, xs0:xs1].mean()), y) for y in range(max(0, lo), min(fh, hi))]
        good = [r for r in rows if r[0] >= 0.35]
        if not good:
            return None
        top_v = max(good)[0]
        # várias bordas fortes (HUD do jogo, contador em cima da câmera): fica com a mais perto do rosto
        strong = [r for r in good if r[0] >= 0.8 * top_v]
        return min(strong, key=lambda r: abs(r[1] - near))[1]

    top = best_row(fy - reach * h // 2 - h, fy, fy)
    bottom = best_row(fy + h // 2, fy + (reach // 2 + 2) * h, fy + h)  # o queixo às vezes passa da moldura
    top = 0 if top is None and fy < 3 * h else top
    bottom = fh if bottom is None and fh - (fy + h) < 3 * h else bottom
    if top is None or bottom is None or bottom - top < 1.3 * h:
        return None

    def best_col(lo: int, hi: int, near: int) -> int | None:
        cols = [(float(acc[top + 3:bottom - 3, x].mean()), x) for x in range(max(0, lo), min(fw, hi))]
        good = [c for c in cols if c[0] >= 0.3]
        if not good:
            return None
        top_v = max(good)[0]
        strong = [c for c in good if c[0] >= 0.8 * top_v]
        return min(strong, key=lambda c: abs(c[1] - near))[1]

    left = best_col(fx - reach * w, fx, fx)
    right = best_col(fx + w, fx + (reach + 1) * w, fx + w)
    left = 0 if left is None and fx < reach * w else left
    right = fw if right is None and fw - (fx + w) < reach * w else right
    if left is None or right is None or right - left < 1.8 * w:
        return None
    pad = 3  # tira a própria linha da moldura
    box = Box(left + pad, top + pad, right - left - 2 * pad, bottom - top - 2 * pad)
    aspect = box.w / max(box.h, 1)
    if not 0.9 <= aspect <= 2.6:
        return None
    return Box(box.x // 2 * 2, box.y // 2 * 2, box.w // 2 * 2, box.h // 2 * 2)


def detect_face(src: Path, samples: int = 8) -> tuple[Box, int, int] | None:
    """Rosto mais estável do clipe (aparece em ≥ metade das amostras, no mesmo lugar).
    Retorna (rosto, largura, altura) em pixels do vídeo de origem, ou None."""
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError:
        return None
    from clipper.postprocess.reframe import make_detector

    cap = cv2.VideoCapture(str(src))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    fw, fh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if not fw or not fh:
        cap.release()
        return None
    scale = 640 / fw
    dh = int(round(fh * scale))
    detect = make_detector(640, dh)  # YuNet (models/) ou Haar
    if detect is None:
        cap.release()
        return None
    found: list[Box] = []
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (i + 0.5) / samples))
        ok, frame = cap.read()
        if not ok:
            continue
        for x, y, w, h, _conf in detect(cv2.resize(frame, (640, dh))):
            if h >= 18:
                found.append(Box(int(x / scale), int(y / scale), int(w / scale), int(h / scale)))
    cap.release()
    if not found:
        return None
    # agrupa por proximidade e fica com o grupo mais frequente (a facecam não se mexe)
    best: list[Box] = []
    for b in found:
        group = [o for o in found if abs((o.x + o.w / 2) - (b.x + b.w / 2)) < b.w * 0.6
                 and abs((o.y + o.h / 2) - (b.y + b.h / 2)) < b.h * 0.6]
        if len(group) > len(best):
            best = group
    if len(best) < max(3, samples // 2):
        return None
    k = len(best)
    face = Box(sum(b.x for b in best) // k, sum(b.y for b in best) // k,
               sum(b.w for b in best) // k, sum(b.h for b in best) // k)
    return face, fw, fh


def facecam_crop(face: Box, fw: int, fh: int, aspect: float = W / TOP_H) -> Box:
    """Retângulo da facecam em volta do rosto, na proporção da faixa de cima."""
    cx, cy = face.x + face.w / 2, face.y + face.h / 2 + face.h * 0.15
    w, h = face.w * 3.2, face.h * 2.4
    if w / h < aspect:
        w = h * aspect
    else:
        h = w / aspect
    w, h = min(w, fw), min(h, fh)
    x = min(max(0, cx - w / 2), fw - w)
    y = min(max(0, cy - h / 2), fh - h)
    return Box(int(x) // 2 * 2, int(y) // 2 * 2, int(w) // 2 * 2, int(h) // 2 * 2)


def choose_layout_full(src: Path) -> tuple[str, Box | None, Box | None]:
    """(layout, recorte da câmera, área da facecam na tela — para o jogo não mostrar a moldura)."""
    det = detect_face(src)
    if det is None:
        return "blur", None, None
    face, fw, fh = det
    if face.w > fw * 0.16:  # rosto grande: live de câmera (conversa, IRL)
        return "center", None, None
    area = find_overlay(src, face, fw, fh) or facecam_crop(face, fw, fh)
    cx, cy = face.x + face.w / 2, face.y + face.h * 0.6
    return "stack", fit_aspect(area, cx, cy, W / TOP_H), area


def choose_layout(src: Path) -> tuple[str, Box | None]:
    layout, cam, _ = choose_layout_full(src)
    return layout, cam


def top_height(cam: Box | None = None) -> int:
    """Câmera em cima ocupando ~43% da tela (estilo KaBuM, referência do operador em 18/11)."""
    return TOP_H


def fit_aspect(box: Box, focus_x: float, focus_y: float, aspect: float) -> Box:
    """Maior recorte dentro de `box` na proporção `aspect`, centrado no rosto (focus)."""
    if box.w / box.h > aspect:
        w, h = box.h * aspect, box.h
    else:
        w, h = box.w, box.w / aspect
    x = min(max(box.x, focus_x - w / 2), box.x + box.w - w)
    y = min(max(box.y, focus_y - h / 2), box.y + box.h - h)
    return Box(int(x) // 2 * 2, int(y) // 2 * 2, int(w) // 2 * 2, int(h) // 2 * 2)


def find_font() -> str | None:
    return next((f for f in FONT_CANDIDATES if Path(f).exists()), None)


def _ff_escape(path: str) -> str:
    """Caminho dentro de um filtro do ffmpeg: barras normais e ':' escapado (C\\:/Windows/...)."""
    return path.replace("\\", "/").replace(":", "\\:")


@lru_cache(maxsize=1)
def video_encoder() -> list[str]:
    """AMF na RX 7600 (PC de produção); x264 no notebook. Testa o AMF de verdade antes de usar."""
    if ffmpeg_has_encoder("h264_amf"):
        probe = subprocess.run([ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                                "-i", "color=black:s=256x256:d=0.2", "-c:v", "h264_amf", "-f", "null", "-"],
                               capture_output=True, timeout=30, creationflags=_NO_WINDOW)
        if probe.returncode == 0:
            return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "18", "-qp_p", "20"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-tune", "film"]


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def write_ass(captions: list[Caption], path: Path, font_name: str = "Impact", margin_v: int | None = None) -> Path:
    """Legenda amarela em maiúsculas, contorno preto e sombra, centralizada (estilo dos cortes)."""
    if margin_v is None:
        margin_v = H - (VIDEO_Y + VIDEO_H) - 170
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # cores ASS em &HAABBGGRR: amarelo #FFE600 = &H0000E6FF
        f"Style: Corte,{font_name},86,&H0000E6FF,&H0000E6FF,&H00000000,&H96000000,-1,0,0,0,100,100,1,0,1,"
        f"5,3,2,50,50,{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    for c in captions:
        text = c.text.replace("\n", " ").replace("{", "(").replace("}", ")").upper()
        lines.append(f"Dialogue: 0,{ass_time(c.start)},{ass_time(c.end)},Corte,,0,0,0,,{text}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def gameplay_x(src_w: int, gw: int, avoid: Box | None) -> int:
    """Início do recorte do jogo: centralizado, mas empurrado para longe da facecam se ela estiver na lateral."""
    gx = max(0, (src_w - gw) // 2)
    if avoid is None:
        return gx
    if avoid.x + avoid.w / 2 < src_w / 2 and avoid.x + avoid.w > gx:   # câmera à esquerda
        gx = min(avoid.x + avoid.w + 4, src_w - gw)
    elif avoid.x + avoid.w / 2 >= src_w / 2 and avoid.x < gx + gw:     # câmera à direita
        gx = max(0, avoid.x - 4 - gw)
    return gx // 2 * 2


DEFAULT_WATERMARK = "@gtheftclipsbr"
CREDIT_Y = H - 190      # @ do streamer (Art. III): legível, mas discreto
CREDIT_SIZE = 40
WATERMARK_Y = H - 138   # marca d'água do canal do operador, logo abaixo do crédito
WATERMARK_SIZE = 34


def watermark_text() -> str:
    """Marca d'água do canal do operador. `MARCA_DAGUA` no .env troca; vazio desliga."""
    return os.environ.get("MARCA_DAGUA", DEFAULT_WATERMARK).strip()


def _graph_layout(layout: str, cam: Box | None, src_w: int, src_h: int, avoid: Box | None,
                  pre: str = "", cam_cmd: str | None = None, cam_path: str = "x") -> str:
    """Parte do grafo que monta a tela 1080×1920 até `[v0]`.

    `pre`: filtros aplicados antes (fps, select das pausas). `cam_cmd`: arquivo sendcmd que move o recorte da
    câmera (`crop@cam`). No layout `follow` o vídeo inteiro é a câmera: 9:16 seguindo o rosto.
    """
    src = f"[0:v]{pre}" if pre else "[0:v]"
    send = f"sendcmd=f='{cam_cmd}'," if cam_cmd else ""
    if layout == "stack" and cam is not None:
        th = top_height(cam)
        bh = H - th
        want = W / th
        cw, ch = (cam.w, int(cam.w / want)) if cam.w / cam.h < want else (int(cam.h * want), cam.h)
        cw, ch = min(cw, cam.w) // 2 * 2, min(ch, cam.h) // 2 * 2
        # corta a base da câmera: é onde os streamers põem "último sub", metas e alertas (18/11, alanzoka)
        top0 = cam.y + (cam.h - ch) // 2
        ch2 = int(ch * (1 - CAM_TRIM_BOTTOM)) // 2 * 2
        cw2 = min(cw, int(ch2 * want)) // 2 * 2
        cx, cy = cam.x + (cam.w - cw2) // 2, top0
        cw, ch = cw2, ch2
        gw = min(src_w, int(src_h * W / bh) // 2 * 2)
        gx = gameplay_x(src_w, gw, avoid)
        return (f"{src}split=2[a][b];"
                f"[a]{send}crop@cam={cw}:{ch}:{cx}:{cy},scale={W}:{th}:flags=lanczos{cam_sharpen(ch, th)}[top];"
                f"[b]crop={gw}:{src_h}:{gx}:0,scale={W}:{bh}:flags=lanczos[bot];"
                f"[top][bot]vstack=inputs=2[v0]")
    if layout == "follow":
        sw = int(round(src_w * H / src_h)) // 2 * 2
        x0 = max(0, (sw - W) // 2)
        return f"{src}scale={sw}:{H},{send}crop@cam={W}:{H}:{x0}:0[v0]"
    if layout == "center":
        return f"{src}scale=-2:{H},crop={W}:{H}[v0]"
    return (f"{src}split=2[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=28,"
            f"eq=brightness=-0.05[bg];"
            f"[b]scale={W}:-2[fg];[bg][fg]overlay=0:{VIDEO_Y}[v0]")


def cam_sharpen(src_h: int, out_h: int) -> str:
    """Nitidez leve no rosto quando a câmera é ampliada (quanto mais ampliada, um pouco mais forte)."""
    k = out_h / max(1, src_h)
    if k < 1.3:
        return ""
    amount = 0.5 if k < 2 else (0.75 if k < 3.5 else 0.95)
    return f",unsharp=5:5:{amount}:5:5:0"


def watermark_y(layout: str) -> int:
    """Fundo desfocado: em cima do vídeo do jogo. Câmera em cima: na base da câmera. Demais: abaixo do crédito."""
    if layout == "blur":
        return VIDEO_Y + 22
    if layout == "stack":
        return 34          # topo da câmera: a divisa é do título
    return WATERMARK_Y


ZOOM_MIN_CAM_H = 300    # câmera menor que isso fica borrada no zoom de tela cheia
ZOOM_PUNCH_MIN_H = 160  # câmera pequena (coringa/allanstag ~250 px): zoom dentro da faixa de cima
ZOOM_PUNCH = 1.6        # quanto aproxima no punch-in
ZOOM_MAX = 3            # cortes para o rosto por vídeo
CAM_TRIM_BOTTOM = 0.14  # fração de baixo da câmera que fica de fora


BUNDLED_FONTS = Path(__file__).resolve().parents[3] / "assets" / "fonts"


def overlay_geometry(layout: str) -> tuple[int, tuple[int, int, int, int]]:
    """(centro do título, área do chat) para cada layout. O chat nunca cobre o crédito (Art. III)."""
    bottom = CREDIT_Y - 36
    if layout == "stack":
        return TOP_H + 160, (30, TOP_H + 40, 740, bottom - TOP_H - 40)
    if layout == "blur":
        top = VIDEO_Y + VIDEO_H + 24
        return VIDEO_Y - 150, (30, top, 740, bottom - top)
    return 430, (30, 1060, 740, bottom - 1060)


def _fonts_dir(workdir: Path, extra: str | None) -> str:
    """Uma pasta só com as fontes do projeto e a da legenda (o libass aceita uma pasta)."""
    import shutil as _sh

    d = workdir / "_fontes"
    d.mkdir(exist_ok=True)
    for src_dir in [BUNDLED_FONTS] + ([Path(extra)] if extra else []):
        if src_dir.is_dir():
            for f in src_dir.iterdir():
                if f.suffix.lower() in (".ttf", ".otf") and not (d / f.name).exists():
                    _sh.copy2(f, d / f.name)
    return str(d)


def _graph_text(credit_file: str, font: str | None, watermark_file: str | None, mark_y: int = WATERMARK_Y) -> str:
    fontopt = f":fontfile='{_ff_escape(font)}'" if font else ""
    chain = (f";[v0]drawtext=textfile='{credit_file}'{fontopt}:fontsize={CREDIT_SIZE}:fontcolor=white@0.9:"
             f"borderw=3:bordercolor=black@0.6:shadowx=2:shadowy=2:shadowcolor=black@0.5:"
             f"x=(w-tw)/2:y={CREDIT_Y}")
    if watermark_file:
        chain += (f",drawtext=textfile='{watermark_file}'{fontopt}:fontsize={WATERMARK_SIZE}:"
                  f"fontcolor=white@0.35:borderw=1:bordercolor=black@0.2:x=(w-tw)/2:y={mark_y}")
    return chain + "[v1]"


def _graph_subs(ass_file: str | None, fontsdir: str | None) -> str:
    if not ass_file:
        return ";[v1]null[v2]"
    fd = f":fontsdir='{_ff_escape(fontsdir)}'" if fontsdir else ""
    return f";[v1]subtitles='{ass_file}'{fd}[v2]"


def build_filter(layout: str, credit_file: str, font: str | None, ass_file: str | None,
                 cam: Box | None = None, src_w: int = 1280, src_h: int = 720, avoid: Box | None = None,
                 watermark_file: str | None = None, captions_fontsdir: str | None = None) -> str:
    """Grafo simples (sem emojis/pausas), mantido para os testes de geometria e o render antigo."""
    fdir = captions_fontsdir or (str(Path(font).parent) if font else None)
    return (_graph_layout(layout, cam, src_w, src_h, avoid) + _graph_text(credit_file, font, watermark_file)
            + _graph_subs(ass_file, fdir if ass_file else None) + ";[v2]null[v]")


def _probe_size(src: Path) -> tuple[int, int]:
    try:
        import cv2  # type: ignore[import-not-found]

        cap = cv2.VideoCapture(str(src))
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        if w and h:
            return w, h
    except ImportError:
        pass
    return 1280, 720


def probe_media(src: Path) -> tuple[float, bool]:
    """(duração em s, tem áudio) lendo o cabeçalho com o próprio ffmpeg (o imageio-ffmpeg não traz ffprobe)."""
    import re as _re

    r = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", str(src)], capture_output=True, text=True,
                       creationflags=_NO_WINDOW)
    m = _re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    return dur, "Audio:" in r.stderr


def loudnorm_filter(src: Path, start: float, dur: float) -> str:
    """Volume no padrão das redes (-14 LUFS) sem o som "respirar".

    O loudnorm numa passada só ajusta o ganho o tempo todo (sobe na fala baixa, desce no grito), e isso piorou o
    áudio dos cortes (18/11). Aqui medimos o trecho primeiro (só o áudio, rápido) e aplicamos um ganho fixo
    (`linear=true`), como numa edição manual. Se a medição falhar, cai no modo de uma passada.
    """
    import json as _json
    import re as _re

    base = "loudnorm=I=-14:TP=-1.5:LRA=11"
    try:
        r = subprocess.run([ffmpeg_path(), "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
                            "-i", str(src), "-vn", "-af", f"{base}:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=120, creationflags=_NO_WINDOW)
        m = _re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
        d = _json.loads(m.group(0)) if m else None
        if not d or not all(_re.fullmatch(r"-?[\d.]+", str(d.get(k, ""))) for k in
                            ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
            return base
        return (f"{base}:measured_I={d['input_i']}:measured_TP={d['input_tp']}:measured_LRA={d['input_lra']}:"
                f"measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true")
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return base


@dataclass
class RenderPlan:
    """Roteiro de um vertical (spec 002). Tempos de `words` são do arquivo de origem (o .mp4 gravado)."""
    credit: str
    words: list | None = None
    start: float = 0.0
    end: float | None = None
    hook: str | None = None
    layout: str = "auto"
    style: object | None = None      # postprocess.style.Style; None = config/marca.yaml
    emojis: bool | None = None       # None = o que diz a marca
    cut_pauses: bool | None = None
    track: bool | None = None
    captions: bool | None = None     # None = o que diz a marca (legenda: true/false)
    watermark: str | None = None
    subtitle: str | None = None      # linha menor (entre parênteses) embaixo do título
    chat: list | None = None         # [[segundos no arquivo, usuário, texto], ...]
    show_chat: bool | None = None    # None = o que diz a marca
    fps: int = 30


def _resolve_font(style) -> tuple[str, str | None, str]:  # type: ignore[no-untyped-def]
    """(nome da família para o ASS, pasta de fontes para o libass, descrição)."""
    if style.legenda_fonte and style.legenda_fonte != "auto":
        return style.legenda_fonte, str(PROJECT_FONTS) if PROJECT_FONTS.is_dir() else None, style.legenda_fonte
    cf = caption_font()
    if cf:
        return cf[1], str(cf[0].parent), f"{cf[1]} ({cf[0]})"
    f = find_font()
    return "Impact", (str(Path(f).parent) if f else None), "Impact"


def render_plan(src: Path, out: Path, plan: RenderPlan) -> dict:
    """Executa o roteiro. Lança RenderError sem crédito (Art. III) ou se o ffmpeg falhar.

    Devolve um resumo para o `.json` do corte (layout, duração final, se acompanhou o rosto, emojis, pausas).
    """
    from clipper.postprocess import cleanup, overlay, reframe
    from clipper.postprocess.captions import W_, plan_emojis
    from clipper.postprocess.captions import write_ass as write_karaoke
    from clipper.postprocess.style import load_style

    if not plan.credit or len(plan.credit.strip()) < 3:
        raise RenderError("crédito ao streamer é obrigatório (constituição, Art. III)")
    style = plan.style or load_style()
    emojis_on = style.emojis if plan.emojis is None else plan.emojis
    pauses_on = style.tirar_pausas if plan.cut_pauses is None else plan.cut_pauses
    track_on = style.acompanhar_rosto if plan.track is None else plan.track
    captions_on = style.legenda if plan.captions is None else plan.captions
    chat_on = style.chat if plan.show_chat is None else plan.show_chat
    workdir = out.parent
    workdir.mkdir(parents=True, exist_ok=True)
    src = src.resolve()
    src_dur, has_audio = probe_media(src)
    start = max(0.0, min(plan.start, max(0.0, src_dur - 1.0)))
    end = src_dur if plan.end is None else max(start + 1.0, min(plan.end, src_dur or plan.end))
    dur = end - start

    # textos fixos (crédito obrigatório + marca d'água)
    credit_file = out.with_suffix(".credito.txt")
    credit_file.write_text(plan.credit.strip().upper(), encoding="utf-8")
    mark = (style.watermark if plan.watermark is None else plan.watermark.strip())
    mark_name = None
    if mark:
        out.with_suffix(".marca.txt").write_text(mark, encoding="utf-8")
        mark_name = out.with_suffix(".marca.txt").name

    # layout
    cam = area = None
    layout = plan.layout
    if layout in ("auto", "stack", "follow"):
        found, cam, area = choose_layout_full(src)
        if layout == "auto":
            layout = "follow" if found == "center" else found
        elif layout == "stack" and found != "stack":
            layout = "blur"
    src_w, src_h = _probe_size(src)

    # palavras no tempo da janela, pausas
    words = [W_(w.start - start, w.end - start, w.text) for w in (plan.words or []) if start <= w.start < end]
    segs = cleanup.keep_segments(words, dur, style.pausa_max) if pauses_on else [(0.0, dur)]
    cutting = not cleanup.is_trivial(segs, dur)
    final_dur = cleanup.total(segs) if cutting else dur
    if cutting:
        words = cleanup.remap_words(words, segs)

    def remap(t: float) -> float | None:
        return cleanup.remap(t, segs) if cutting else t

    # enquadramento que segue o rosto
    cam_cmd = None
    tracked = False
    if track_on and layout in ("stack", "follow"):
        region = (area.x, area.y, area.w, area.h) if (layout == "stack" and area) else None
        tr = reframe.track_faces(src, start, end, region=region)
        if tr is not None and tr.found_ratio >= 0.3:
            if layout == "stack" and cam is not None and area is not None:
                th = top_height(cam)
                want = W / th
                cw = (cam.w if cam.w / cam.h < want else int(cam.h * want)) // 2 * 2
                ch = (int(cam.w / want) if cam.w / cam.h < want else cam.h) // 2 * 2
                px = reframe.crop_path(tr, "x", cw, area.x, area.x + area.w - cw)
                py = reframe.crop_path(tr, "y", ch, area.y, area.y + area.h - ch)
                cmds = ""
                if px and not reframe.is_static(px):
                    cmds += reframe.sendcmd_text(px, "crop@cam", "x", remap)
                if py and not reframe.is_static(py):
                    cmds += reframe.sendcmd_text(py, "crop@cam", "y", remap)
            else:
                sw = int(round(src_w * H / src_h)) // 2 * 2
                px = reframe.crop_path(tr, "x", W, 0, max(0, sw - W), scale=H / src_h)
                cmds = reframe.sendcmd_text(px, "crop@cam", "x", remap) if px else ""
            if cmds:
                f = out.with_suffix(".camera.cmd")
                f.write_text(cmds, encoding="utf-8")
                cam_cmd = f.name
                tracked = True

    # legenda + gancho
    font_name, fontsdir, font_desc = _resolve_font(style)
    caption_y = {"stack": TOP_H - 14, "follow": 1400, "center": 1400}.get(layout, VIDEO_Y + VIDEO_H + 250)
    headline_on = bool(plan.hook and style.gancho and style.gancho_estilo == "fixo")
    headline_file: Path | None = None
    headline_h = 0
    if headline_on:
        from PIL import Image

        from clipper.postprocess.headline import headline_png

        headline_file = headline_png(plan.hook or "", workdir / f"{out.stem}.titulo.png")
        headline_h = Image.open(headline_file).height
        if layout == "stack":
            # o título fixo fica centrado na divisa: a legenda (ancorada embaixo) desce para baixo dele
            caption_y = TOP_H + headline_h // 2 + 24 + int(style.legenda_tamanho * 2.4)
    ass_name = None
    shown = words if captions_on else []
    title_y, chat_area = overlay_geometry(layout)
    extra: list[str] = []
    boxed_hook = plan.hook if style.gancho_estilo == "caixa" else None
    if plan.hook and style.gancho and style.gancho_estilo == "titulo" and style.gancho_segundos > 0:
        extra += overlay.title_events(plan.hook, plan.subtitle or "", title_y, min(style.gancho_segundos, final_dur),
                                      style.gancho_tamanho)
    chat_msgs: list[tuple[float, str, str]] = []
    if chat_on and plan.chat:
        moved = []
        for c in plan.chat:
            t = remap(float(c[0]) - start)
            if t is not None and 0 <= t < final_dur:
                moved.append([t, c[1], c[2]])
        chat_msgs = overlay.clean_chat(moved)
        extra += overlay.chat_events(chat_msgs, chat_area, final_dur, style.chat_tamanho, style.chat_max)
    if shown or (boxed_hook and style.gancho) or extra:
        ass_name = write_karaoke(out.with_suffix(".ass"), shown, style, font_name, caption_y,
                                 hook=boxed_hook, duration=final_dur,
                                 extra_styles=overlay.styles(style.gancho_tamanho, style.gancho_cor_texto,
                                                             style.chat_tamanho),
                                 extra_events=extra).name
        fontsdir = _fonts_dir(workdir, fontsdir)
        out.with_suffix(".fonte.txt").write_text(font_desc, encoding="utf-8")

    # emojis (PNG por cima, no tempo final)
    cues = plan_emojis(words, style.emoji_intervalo_min) if emojis_on and words else []
    size = style.emoji_tamanho
    if layout == "stack" and headline_on:
        emoji_y = caption_y + 24                  # abaixo da legenda, que já está abaixo do título
    elif layout == "stack":
        emoji_y = TOP_H + 26                      # logo abaixo da divisão, sem cobrir o rosto
    elif layout == "blur":
        emoji_y = caption_y + 24                  # abaixo da legenda, na faixa desfocada
    else:
        emoji_y = caption_y - int(style.legenda_tamanho * 1.25) - size

    pre = f"fps={plan.fps}"
    if cutting:
        pre += f",select='{cleanup.select_expr(segs)}',setpts=N/{plan.fps}/TB"
    layout_graph = _graph_layout(layout, cam, src_w, src_h, area, pre=pre + ",", cam_cmd=cam_cmd)

    # Jogo de câmera: nos picos da reação corta para o rosto (o crédito continua por cima: vem depois, Art. III).
    # Câmera grande: rosto em tela cheia. Câmera pequena: "punch-in" de 1,6× na faixa de cima, que continua
    # nítido (antes só a câmera ≥ 300 px tinha zoom, e só a do Alanzoka chegava lá — 22/11).
    zoom = None
    zooms: list[tuple[float, float]] = []
    zoom_modo = None
    if (style.zoom_reacao and layout == "stack" and area is not None and cam is not None
            and area.h >= ZOOM_PUNCH_MIN_H and final_dur >= 8 and layout_graph.endswith("[v0]")):
        from clipper.postprocess.headline import loud_moments

        for peak in loud_moments(src, start, dur, ffmpeg_path(), max_n=ZOOM_MAX):
            tp = remap(peak)
            if tp is not None and 1.5 <= tp <= final_dur - 1.5:
                zooms.append((round(max(0.0, tp - 0.25), 2), round(min(final_dur, tp + 1.25), 2)))
        zooms.sort()
        if zooms:
            on = "+".join(f"between(t,{a},{b})" for a, b in zooms)
            fx, fy = cam.x + cam.w / 2, cam.y + cam.h / 2
            if area.h >= ZOOM_MIN_CAM_H:
                zoom_modo = "tela_cheia"
                zh = area.h // 2 * 2
                zw = int(zh * 9 / 16) // 2 * 2
                if zw > area.w:
                    zw = area.w // 2 * 2
                    zh = int(zw * 16 / 9) // 2 * 2
                zx = int(min(max(area.x, fx - zw / 2), area.x + area.w - zw))
                zy, ow, oh = area.y, W, H
            else:
                zoom_modo = "aproximar"
                th = top_height(cam)
                zh = int(min(cam.h, area.h) / ZOOM_PUNCH) // 2 * 2
                zw = min(int(zh * W / th), area.w) // 2 * 2
                zh = int(zw * th / W) // 2 * 2
                zx = int(min(max(area.x, fx - zw / 2), area.x + area.w - zw))
                zy = int(min(max(area.y, fy - zh / 2), area.y + area.h - zh))
                ow, oh = W, th
            layout_graph = (layout_graph[:-4] + "[v0a]"
                            + f";[0:v]{pre},crop={zw}:{zh}:{zx}:{zy},"
                              f"scale={ow}:{oh}:flags=lanczos{cam_sharpen(zh, oh)},setsar=1[zm]"
                            + f";[v0a][zm]overlay=0:0:enable='{on}'[v0]")
            zoom = zooms[0]
    graph = (layout_graph
             + _graph_text(credit_file.name, find_font(), mark_name, watermark_y(layout))
             + _graph_subs(ass_name, fontsdir))
    last = "v2"
    inputs: list[str] = []
    n_in = 0

    def add_png(path: Path, x: str, y: str, enable: str) -> None:
        nonlocal graph, last, n_in
        n_in += 1
        # o ffmpeg roda com cwd=workdir; um caminho relativo (data/clipes/...) não seria achado lá dentro
        inputs.extend(["-loop", "1", "-t", f"{final_dur:.3f}", "-i", str(path.resolve())])
        idx = len(cues) + n_in
        graph += f";[{idx}:v]format=rgba[p{n_in}];[{last}][p{n_in}]overlay=x={x}:y={y}:enable='{enable}'[q{n_in}]"
        last = f"q{n_in}"
    for k, c in enumerate(cues):
        idx = k + 1
        inputs += ["-i", str(Path(c.path).resolve())]
        a, b = c.start, min(c.end, final_dur)
        graph += (f";[{idx}:v]scale={size}:{size}:flags=lanczos,format=rgba[e{k}];"
                  f"[{last}][e{k}]overlay=x=(W-w)/2:y='{emoji_y}-36*max(0\\,1-(t-{a:.2f})*6)':"
                  f"enable='between(t,{a:.2f},{b:.2f})'[o{k}]")
        last = f"o{k}"
    if headline_on and headline_file is not None:
        png, ph = headline_file, headline_h
        hy = {"stack": TOP_H - ph // 2, "blur": VIDEO_Y - ph - 30}.get(layout, 300)
        # rosto em tela cheia cobre a tela: o título sai nesses instantes; no punch-in (só a faixa de cima) fica
        en = (f"not({'+'.join(f'between(t,{a},{b})' for a, b in zooms)})"
              if zooms and zoom_modo == "tela_cheia" else "1")
        add_png(png, "0", str(hy), en)
    if style.aviso_spoiler and final_dur > 4:
        from clipper.postprocess.headline import spoiler_png

        sp = workdir / "_fontes" / "aviso_spoiler.png"
        sp.parent.mkdir(exist_ok=True)
        if not sp.exists():
            spoiler_png(sp)
        add_png(sp, "0", "0", "lt(t,0.6)")
    graph += f";[{last}]format=yuv420p[v]"
    audio: list[str] = []
    if has_audio:
        af = f"aselect='{cleanup.select_expr(segs)}',asetpts=N/SR/TB," if cutting else ""
        if style.limpar_audio:
            af += "afftdn=nf=-25,"
        graph += f";[0:a]{af}{loudnorm_filter(src, start, dur)}[a]"
        audio = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd = [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
           "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(Path(src).resolve()), *inputs,
           "-filter_complex", graph, "-map", "[v]", *audio, "-r", str(plan.fps),
           *video_encoder(), "-movflags", "+faststart", out.name]
    r = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=900, creationflags=_NO_WINDOW)
    if r.returncode != 0 or not out.exists():
        raise RenderError(f"ffmpeg falhou no vertical: {r.stderr.strip()[-500:]}")
    out.with_suffix(".layout.txt").write_text(layout, encoding="utf-8")
    return {"layout": layout, "inicio_s": round(start, 2), "fim_s": round(end, 2), "duracao_s": round(final_dur, 2),
            "acompanhou_rosto": tracked, "emojis": [c.code for c in cues], "pausas_cortadas": len(segs) - 1,
            "legenda": bool(captions_on and words), "chat_mensagens": len(chat_msgs),
            "titulo_fixo": headline_on, "zoom_reacao": list(zoom) if zoom else None,
            "zooms": [list(z) for z in zooms], "zoom_modo": zoom_modo,
            "aviso_spoiler": bool(style.aviso_spoiler and final_dur > 4),
            "fonte_legenda": font_desc, "avisos_marca": list(style.avisos)}


def render_vertical(src: Path, out: Path, credit: str, captions: list[Caption] | None = None,
                    layout: str = "auto", fps: int = 30, watermark: str | None = None) -> Path:
    """Compatível com o MVP: blocos de legenda prontos, sem gancho. Usa a identidade de config/marca.yaml."""
    from clipper.postprocess.captions import words_from_lines

    words = None
    if captions:
        words = words_from_lines([[c.start, c.end, c.text] for c in captions], [c.text for c in captions])
    render_plan(src, out, RenderPlan(credit=credit, words=words, layout=layout, fps=fps, watermark=watermark,
                                     captions=True if captions else None))
    return out
