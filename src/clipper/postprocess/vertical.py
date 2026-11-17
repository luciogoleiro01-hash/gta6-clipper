"""Render vertical 1080×1920 para Shorts/Reels/TikTok (FR-011, research R8).

Layouts:
- `blur` (padrão): a live inteira (16:9) no centro, fundo com a mesma imagem ampliada e borrada.
  Nunca corta a facecam, funciona com qualquer layout de stream.
- `center`: recorte 9:16 do centro (tela cheia, mas perde laterais e, em geral, a facecam).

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
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
]


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Caption:
    start: float
    end: float
    text: str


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
            return ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "21", "-qp_p", "23"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21"]


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def write_ass(captions: list[Caption], path: Path, font_name: str = "Arial") -> Path:
    """Legenda grande, centralizada logo abaixo do vídeo, contorno preto (estilo cortes)."""
    margin_v = H - (VIDEO_Y + VIDEO_H) - 170
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Corte,{font_name},84,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
        f"6,2,2,60,60,{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    for c in captions:
        text = c.text.replace("\n", " ").replace("{", "(").replace("}", ")").upper()
        lines.append(f"Dialogue: 0,{ass_time(c.start)},{ass_time(c.end)},Corte,,0,0,0,,{text}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def build_filter(layout: str, credit_file: str, font: str | None, ass_file: str | None) -> str:
    fontopt = f":fontfile='{_ff_escape(font)}'" if font else ""
    credit_y = VIDEO_Y - 150 if layout == "blur" else 140
    if layout == "center":
        chain = f"[0:v]scale=-2:{H},crop={W}:{H}[v0]"
    else:
        chain = (f"[0:v]split=2[a][b];"
                 f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=28,"
                 f"eq=brightness=-0.12[bg];"
                 f"[b]scale={W}:-2[fg];[bg][fg]overlay=0:{VIDEO_Y}[v0]")
    chain += (f";[v0]drawtext=textfile='{credit_file}'{fontopt}:fontsize=50:fontcolor=white:"
              f"box=1:boxcolor=black@0.55:boxborderw=20:x=(w-tw)/2:y={credit_y}[v1]")
    if ass_file:
        chain += f";[v1]subtitles='{ass_file}'[v]"
    else:
        chain += ";[v1]null[v]"
    return chain


def render_vertical(src: Path, out: Path, credit: str, captions: list[Caption] | None = None,
                    layout: str = "blur", fps: int = 30) -> Path:
    """Gera o vertical. Lança RenderError se faltar crédito ou se o ffmpeg falhar."""
    if not credit or len(credit.strip()) < 3:
        raise RenderError("crédito ao streamer é obrigatório (constituição, Art. III)")
    workdir = out.parent
    workdir.mkdir(parents=True, exist_ok=True)
    credit_file = out.with_suffix(".credito.txt")
    credit_file.write_text(credit.strip(), encoding="utf-8")
    ass_name = None
    if captions:
        ass_name = write_ass(captions, out.with_suffix(".ass")).name
    vf = build_filter(layout, credit_file.name, find_font(), ass_name)
    cmd = [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src.resolve()),
           "-filter_complex", vf, "-map", "[v]", "-map", "0:a:0?", "-r", str(fps),
           *video_encoder(), "-pix_fmt", "yuv420p",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
           "-movflags", "+faststart", out.name]
    r = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=600, creationflags=_NO_WINDOW)
    if r.returncode != 0 or not out.exists():
        raise RenderError(f"ffmpeg falhou no vertical: {r.stderr.strip()[-400:]}")
    return out
