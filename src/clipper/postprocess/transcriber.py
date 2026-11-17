"""Transcrição local com faster-whisper na CPU (research R7, plan §9b: GPU AMD não tem CUDA).

Modelo `small` no notebook, `medium` no PC de produção (ver tools.machine_profile; `WHISPER_MODELO`
no .env força outro). O modelo é baixado uma vez (`clipper preparar`). Se o faster-whisper não estiver
instalado, o clipe sai sem legenda.

Fidelidade: busca em feixe (beam 5), um vocabulário de GTA/live como contexto inicial e sem herdar o
texto do trecho anterior (evita repetição/alucinação). Mesmo assim nenhuma transcrição é perfeita: o
operador corrige o texto na página de aprovação e o vertical é refeito (job.apply_caption_edits).
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from pathlib import Path

from clipper.postprocess.vertical import Caption

# Avisos do Hugging Face que só assustam no Windows (symlink, requisição sem token): o download funciona igual.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")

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


def model_cached(size: str) -> bool:
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    snaps = hub / f"models--Systran--faster-whisper-{size}" / "snapshots"
    return any(snaps.glob("*/model.bin")) if snaps.is_dir() else False


def _model(size: str) -> object:
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    with _lock:
        if size not in _models:
            if not model_cached(size):
                print(f"Baixando o modelo de legenda '{size}' (só na primeira vez, pode levar alguns minutos)...",
                      flush=True)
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


# Contexto inicial: o Whisper tende a escrever as palavras que já "viu" no prompt.
PROMPTS = {
    "pt": ("Live de GTA 6 em português do Brasil. Rockstar, Vice City, Leonida, Lucia, Jason, polícia, "
           "procurado, estrelas, carro, moto, tiro, assalto, missão, chat, mano, cara, véi, tá ligado, "
           "caraca, nossa, meu Deus, que isso, ai que susto, kkkk, gameplay, streamer."),
    "en": ("GTA 6 live stream. Rockstar, Vice City, Leonida, Lucia, Jason, cops, wanted level, stars, "
           "car, bike, heist, mission, chat, bro, dude, oh my god, what the hell, no way, lets go."),
}


def transcribe(path: Path, model_size: str = "small", language: str | None = "pt") -> list[Word]:
    model = _model(model_size)
    audio = load_audio(path)
    prompt = PROMPTS.get(language or "")
    with _lock:  # um modelo, uma transcrição por vez (CPU)
        segments, _info = model.transcribe(  # type: ignore[attr-defined]
            audio, language=language, word_timestamps=True, beam_size=5, best_of=5,
            initial_prompt=prompt, condition_on_previous_text=False, temperature=(0.0, 0.2, 0.4),
            vad_filter=True, vad_parameters={"min_silence_duration_ms": 300},
            no_speech_threshold=0.6, compression_ratio_threshold=2.4)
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
