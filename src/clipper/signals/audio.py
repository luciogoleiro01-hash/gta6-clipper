"""Volume de cada segmento de 2 s (sinal `audio_peak`, research R6)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from clipper.tools import ffmpeg_path

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_MEAN = re.compile(r"mean_volume:\s*(-?[\d.]+|-inf)\s*dB")


def segment_loudness(path: Path) -> float | None:
    """Volume médio do segmento em dB (ex.: -28.4). None se o segmento não tiver áudio."""
    try:
        r = subprocess.run([ffmpeg_path(), "-hide_banner", "-nostats", "-i", str(path), "-vn",
                            "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=20, creationflags=_NO_WINDOW)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None
    m = _MEAN.search(r.stderr)
    if not m or m.group(1) == "-inf":
        return None
    return float(m.group(1))
