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
            no_speech_threshold=0.6, compression_ratio_threshold=2.4,
            hallucination_silence_threshold=2.0, repetition_penalty=1.1)
        words = [Word(w.start, w.end, w.word.strip()) for seg in segments if _trustworthy(seg)
                 for w in (seg.words or []) if w.word.strip()]
    return collapse_repeats(words)


def _trustworthy(seg: object) -> bool:
    """Descarta trechos que o próprio Whisper marca como suspeitos (texto repetitivo ou fala incerta)."""
    ratio = getattr(seg, "compression_ratio", 0.0) or 0.0
    no_speech = getattr(seg, "no_speech_prob", 0.0) or 0.0
    logprob = getattr(seg, "avg_logprob", 0.0) or 0.0
    return ratio <= 2.4 and not (no_speech > 0.6 and logprob < -1.0)


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def collapse_repeats(words: list[Word], max_run: int = 3, max_phrase: int = 4) -> list[Word]:
    """Corta o "loop" típico do Whisper ("relaxa, relaxa, relaxa…" 70 vezes).

    Mantém no máximo `max_run` repetições seguidas da mesma palavra ou da mesma frase curta
    (até `max_phrase` palavras): "relaxa relaxa relaxa" fica, a 4ª em diante sai.
    """
    out: list[Word] = []
    for w in words:
        out.append(w)
        for n in range(1, max_phrase + 1):
            if len(out) < n * (max_run + 1):
                break
            tail = [_norm(x.text) for x in out[-n:]]
            if not all(tail):
                continue
            reps = all([_norm(x.text) for x in out[-n * (k + 1): len(out) - n * k]] == tail
                       for k in range(1, max_run + 1))
            if reps:
                del out[-n:]
                break
    return out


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
    # sem sobreposição: legendas sobrepostas viram duas linhas empilhadas na tela.
    # Cada bloco dura pelo menos 0.2 s e o seguinte começa só quando ele termina.
    out: list[Caption] = []
    for i, c in enumerate(caps):
        start = max(c.start, out[-1].end) if out else c.start
        end = max(c.end, start + 0.2)
        if i + 1 < len(caps):
            end = max(min(end, caps[i + 1].start), start + 0.2)
        out.append(Caption(start, end, c.text))
    return out
