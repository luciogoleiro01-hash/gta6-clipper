"""Transcrição local com faster-whisper na CPU (research R7, plan §9b: GPU AMD não tem CUDA).

Modelo `base` no notebook, `small` no PC de produção (ver tools.machine_profile). O modelo é baixado
uma vez na primeira execução. Se o faster-whisper não estiver instalado, o clipe sai sem legenda.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from clipper.postprocess.vertical import Caption

_models: dict[str, object] = {}
_lock = threading.Lock()


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str


def available() -> bool:
    try:
        import faster_whisper  # type: ignore[import-not-found]  # noqa: F401
    except ImportError:
        return False
    return True


def _model(size: str) -> object:
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    with _lock:
        if size not in _models:
            _models[size] = WhisperModel(size, device="cpu", compute_type="int8")
        return _models[size]


def load_audio(path: Path) -> object:
    """Áudio mono 16 kHz em float32 via ffmpeg (evita depender do PyAV, que mudou a API)."""
    import os
    import subprocess

    import numpy as np

    from clipper.tools import ffmpeg_path

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    r = subprocess.run([ffmpeg_path(), "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(path),
                        "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                       capture_output=True, timeout=120, creationflags=flags)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg não extraiu o áudio: {r.stderr.decode(errors='replace')[-200:]}")
    return np.frombuffer(r.stdout, dtype=np.float32)


def transcribe(path: Path, model_size: str = "base", language: str | None = "pt") -> list[Word]:
    model = _model(model_size)
    audio = load_audio(path)
    with _lock:  # um modelo, uma transcrição por vez (CPU)
        segments, _info = model.transcribe(audio, language=language, word_timestamps=True,  # type: ignore[attr-defined]
                                           vad_filter=True, beam_size=1)
        words = [Word(w.start, w.end, w.word.strip()) for seg in segments for w in (seg.words or [])
                 if w.word.strip()]
    return words


def chunk_captions(words: list[Word], max_words: int = 3, max_chars: int = 20, max_gap: float = 0.7,
                   min_dur: float = 0.35) -> list[Caption]:
    """Agrupa palavras em blocos curtos (2–3 palavras), estilo legenda de corte."""
    caps: list[Caption] = []
    cur: list[Word] = []

    def flush() -> None:
        if cur:
            text = " ".join(w.text for w in cur)
            caps.append(Caption(cur[0].start, max(cur[-1].end, cur[0].start + min_dur), text))
            cur.clear()

    for w in words:
        if cur and (len(cur) >= max_words or w.start - cur[-1].end > max_gap
                    or len(" ".join(x.text for x in cur)) + 1 + len(w.text) > max_chars):
            flush()
        cur.append(w)
        if w.text.endswith((".", "!", "?")):
            flush()
    flush()
    # sem sobreposição: cada bloco termina quando o próximo começa
    out = []
    for i, c in enumerate(caps):
        end = min(c.end, caps[i + 1].start) if i + 1 < len(caps) else c.end
        out.append(Caption(c.start, max(end, c.start + 0.2), c.text))
    return out
