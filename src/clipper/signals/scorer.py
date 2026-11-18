"""Pontuação por segundo e detecção de momentos (research R6, ADR 0003).

score = Σ peso × clamp(z, 0, 5) / 5, normalizado pelos pesos dos sinais disponíveis.
z de cada sinal é calculado contra a própria live (média e desvio dos últimos `baseline_s` segundos).
Histerese: abre acima de `threshold`, fecha abaixo de `release`; o momento é o instante de score máximo.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

DEFAULT_WEIGHTS = {"chat_velocity": 0.35, "chat_reaction": 0.35, "audio_peak": 0.20}


@dataclass
class Candidate:
    peak_ms: int
    start_ms: int
    end_ms: int
    score: float
    signals: dict[str, dict[str, float]] = field(default_factory=dict)


class _Baseline:
    def __init__(self, maxlen: int, floor: float, rel_floor: float = 0.0) -> None:
        self.v: deque[float] = deque(maxlen=maxlen)
        self.floor, self.rel_floor = floor, rel_floor

    def z(self, x: float) -> float:
        if len(self.v) < 10:
            return 0.0
        n = len(self.v)
        mean = sum(self.v) / n
        sd = math.sqrt(sum((a - mean) ** 2 for a in self.v) / n)
        sd = max(sd, self.floor, abs(mean) * self.rel_floor)
        return (x - mean) / sd

    def add(self, x: float) -> None:
        self.v.append(x)


class Scorer:
    def __init__(self, weights: dict[str, float] | None = None, threshold: float = 0.55, release: float = 0.35,
                 audio_only_threshold: float = 0.55, warmup_s: int = 120, baseline_s: int = 300,
                 min_gap_s: int = 45, max_open_s: int = 40, window_s: int = 5, has_chat: bool = True,
                 delay_s: float = 0.0) -> None:
        self.weights = dict(weights or DEFAULT_WEIGHTS)
        self.audio_only_threshold = audio_only_threshold
        self.threshold = threshold if has_chat else audio_only_threshold
        self.release = release
        # Atraso de avaliação: o chat do YouTube chega em lotes de ~10–20 s e o volume de cada pedaço só é medido
        # alguns segundos depois de gravado. Avaliar "agora − atraso" faz chat e volume do mesmo instante chegarem
        # juntos (18/11: sem isso o volume ficou zerado em 93% dos segundos no notebook).
        self.delay_ms = int(delay_s * 1000)
        self.warmup_ms = warmup_s * 1000
        self.min_gap_ms, self.max_open_ms = min_gap_s * 1000, max_open_s * 1000
        self.window = window_s
        self.has_chat = has_chat
        self._count: dict[int, int] = {}
        self._react: dict[int, float] = {}
        self._audio: deque[tuple[int, float]] = deque(maxlen=400)
        self._last_audio_ts = -1
        self._b_vel = _Baseline(baseline_s, floor=0.5, rel_floor=0.2)
        self._b_react = _Baseline(baseline_s, floor=0.05)
        self._b_audio = _Baseline(baseline_s // 2, floor=2.0)
        self._first_ms: int | None = None
        self._open: Candidate | None = None
        self._last_peak_ms = -10**15
        self.last_score = 0.0
        self.last_z: dict[str, float] = {}

    # ---------- entradas ----------
    def add_chat(self, ts_ms: int, reaction_weight: float) -> None:
        s = ts_ms // 1000
        self._count[s] = self._count.get(s, 0) + 1
        self._react[s] = self._react.get(s, 0.0) + reaction_weight
        self._first_ms = ts_ms if self._first_ms is None else min(self._first_ms, ts_ms)

    def add_audio(self, ts_ms: int, loudness_db: float) -> None:
        if math.isfinite(loudness_db):
            self._audio.append((ts_ms, loudness_db))
            self._first_ms = ts_ms if self._first_ms is None else min(self._first_ms, ts_ms)

    # ---------- relógio ----------
    def tick(self, now_ms: int) -> Candidate | None:
        """Chamar 1x por segundo. Retorna um candidato quando um momento termina."""
        now_ms -= self.delay_ms
        sec = now_ms // 1000 - 1  # último segundo completo
        zs: dict[str, float] = {}
        if self.has_chat:
            secs = range(sec - self.window + 1, sec + 1)
            total = sum(self._count.get(s, 0) for s in secs)
            vel = total / self.window
            react = sum(self._react.get(s, 0.0) for s in secs) / max(total, 1)
            zs["chat_velocity"] = self._b_vel.z(vel)
            zs["chat_reaction"] = self._b_react.z(react) if total >= 3 else 0.0
            self._b_vel.add(vel)
            self._b_react.add(react if total >= 3 else 0.0)
            for s in [k for k in self._count if k < sec - 600]:
                self._count.pop(s, None)
                self._react.pop(s, None)
        recent = [db for t, db in self._audio if now_ms - 4000 <= t <= now_ms]
        if recent:
            zs["audio_peak"] = self._b_audio.z(max(recent))
        elif any(t <= now_ms for t, _ in self._audio):
            zs["audio_peak"] = 0.0
        # alimenta a linha de base com todas as amostras que chegaram até agora, em ordem
        for t, db in self._audio:
            if self._last_audio_ts < t <= now_ms:
                self._b_audio.add(db)
                self._last_audio_ts = t

        active = {k: w for k, w in self.weights.items() if k in zs and w > 0}
        wsum = sum(active.values()) or 1.0
        contrib = {k: w * max(0.0, min(zs[k], 5.0)) / 5.0 / wsum for k, w in active.items()}
        score = sum(contrib.values())
        self.last_score, self.last_z = score, zs

        warm = self._first_ms is not None and now_ms - self._first_ms >= self.warmup_ms
        t = sec * 1000
        if self._open is None:
            if warm and score >= self.threshold and t - self._last_peak_ms >= self.min_gap_ms:
                self._open = Candidate(t, t, t, score, self._breakdown(zs, active, contrib))
            return None
        c = self._open
        c.end_ms = t
        if score > c.score:
            c.peak_ms, c.score, c.signals = t, score, self._breakdown(zs, active, contrib)
        if score < self.release or t - c.start_ms >= self.max_open_ms:
            self._open = None
            self._last_peak_ms = c.peak_ms
            return c
        return None

    @staticmethod
    def _breakdown(zs: dict[str, float], active: dict[str, float],
                   contrib: dict[str, float]) -> dict[str, dict[str, float]]:
        return {k: {"z": round(zs[k], 2), "w": round(active[k], 2), "contrib": round(contrib[k], 3)}
                for k in active}
