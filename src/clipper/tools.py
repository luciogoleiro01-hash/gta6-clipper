"""Localização de binários externos e perfil da máquina (plan.md §9b)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache


@lru_cache(maxsize=1)
def ffmpeg_path() -> str:
    """ffmpeg do PATH (instalado pelo winget no Windows) ou o do pacote imageio-ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore[import-untyped]

        return str(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("ffmpeg não encontrado. Rode o instalar-windows.bat de novo.") from e


def py_module(module: str) -> list[str]:
    """Comando para rodar um módulo Python do próprio ambiente (streamlink, yt_dlp)."""
    return [sys.executable, "-m", module]


@lru_cache(maxsize=4)
def ffmpeg_has_encoder(name: str) -> bool:
    try:
        out = subprocess.run([ffmpeg_path(), "-hide_banner", "-encoders"], capture_output=True, text=True,
                             timeout=20).stdout
    except Exception:  # noqa: BLE001
        return False
    return f" {name} " in out


@dataclass(frozen=True)
class MachineProfile:
    threads: int
    max_lives: int
    whisper_model: str
    render_workers: int


def machine_profile() -> MachineProfile:
    """Notebook i7-7500U (4 threads) → 2 lives, legenda `small`; Xeon X99 (20 threads) → 6 lives, `medium`.

    `WHISPER_MODELO` no .env (tiny/base/small/medium/large-v3) troca o modelo da legenda.
    """
    threads = os.cpu_count() or 4
    forced = os.environ.get("WHISPER_MODELO", "").strip()
    if threads <= 4:
        prof = MachineProfile(threads, 2, "small", 1)
    elif threads <= 8:
        prof = MachineProfile(threads, 3, "small", 1)
    else:
        prof = MachineProfile(threads, min(8, threads // 3), "medium", 2)
    if forced:
        prof = MachineProfile(prof.threads, prof.max_lives, forced, prof.render_workers)
    return prof
