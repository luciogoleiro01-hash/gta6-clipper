"""Corte de um trecho do buffer para um .mp4 (FR-009). Sem recodificar: rápido e sem perda."""

from __future__ import annotations

import subprocess
from pathlib import Path

from clipper.ingest.buffer import Segment
from clipper.tools import ffmpeg_path


class CutError(RuntimeError):
    pass


def cut(segments: list[Segment], start_ms: int, end_ms: int, out_path: Path) -> Path:
    """Junta os segmentos e corta [start_ms, end_ms]. Com cópia de stream o início encaixa no keyframe
    anterior mais próximo (até ~2 s antes), o que só adiciona contexto ao clipe."""
    if not segments:
        raise CutError("nenhum segmento no buffer para esse intervalo")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    concat = out_path.with_suffix(".concat.txt")
    concat.write_text("".join(f"file '{s.path.resolve().as_posix()}'\n" for s in segments), encoding="utf-8")
    offset = max(0, start_ms - segments[0].start_ms) / 1000
    duration = max(1, end_ms - max(start_ms, segments[0].start_ms)) / 1000
    cmd = [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "concat", "-safe", "0", "-i", str(concat),
           "-ss", f"{offset:.2f}", "-t", f"{duration:.2f}",
           "-c", "copy", "-movflags", "+faststart", str(out_path)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    concat.unlink(missing_ok=True)
    if r.returncode != 0 or not out_path.exists() or out_path.stat().st_size < 10_000:
        raise CutError(f"ffmpeg falhou ao cortar: {r.stderr.strip()[-300:]}")
    return out_path
