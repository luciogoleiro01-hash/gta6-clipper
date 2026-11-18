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


# ---------- Windows: janela do modo ao vivo (18/11) ----------
_JOB_HANDLE = None  # precisa ficar vivo enquanto o programa roda


def disable_console_quick_edit() -> bool:
    """Desliga o modo "Selecionar" da janela do cmd.

    Com ele ligado, um clique na janela congela a escrita na tela e, com ela, o programa inteiro (visto em 18/11:
    o modo ao vivo ficou parado das 09:56 às 10:41 enquanto o ffmpeg seguia gravando). Sem efeito fora do Windows.
    """
    if os.name != "nt":
        return False
    try:
        import ctypes

        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        h = k32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if not k32.GetConsoleMode(h, ctypes.byref(mode)):
            return False
        new = (mode.value & ~0x0040) | 0x0080  # tira ENABLE_QUICK_EDIT_MODE, põe ENABLE_EXTENDED_FLAGS
        return bool(k32.SetConsoleMode(h, new))
    except Exception:  # noqa: BLE001
        return False


def kill_children_on_exit() -> bool:
    """Coloca este processo num Job do Windows que encerra os filhos (ffmpeg, streamlink, yt-dlp) quando ele morre.

    Antes, fechar a janela ou um erro deixava gravações "fantasma" rodando (18/11: a do Paulinho desde as 08:28).
    """
    global _JOB_HANDLE
    if os.name != "nt" or _JOB_HANDLE is not None:
        return _JOB_HANDLE is not None
    try:
        import ctypes
        from ctypes import wintypes

        class IOCounters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class BasicLimit(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class ExtendedLimit(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BasicLimit), ("IoInfo", IOCounters),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return False
        info = ExtendedLimit()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
            return False
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        if not k32.AssignProcessToJobObject(wintypes.HANDLE(job), k32.GetCurrentProcess()):
            return False
        _JOB_HANDLE = job
        return True
    except Exception:  # noqa: BLE001
        return False
