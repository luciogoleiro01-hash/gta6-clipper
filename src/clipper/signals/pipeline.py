"""Sinais de uma live: chat (Twitch IRC ou YouTube via yt-dlp) + volume dos segmentos → Scorer (T041)."""

from __future__ import annotations

import asyncio
import threading
import time
from collections import deque
from pathlib import Path

from clipper.ingest.buffer import Segment
from clipper.signals.audio import segment_loudness
from clipper.signals.chat_kick import run_kick_chat
from clipper.signals.chat_twitch import run_twitch_chat
from clipper.signals.chat_youtube import YouTubeChatTail
from clipper.signals.lexicon import Lexicon
from clipper.signals.scorer import Candidate, Scorer

BOTS = {"nightbot", "streamelements", "moobot", "fossabot", "streamlabs", "wizebot", "botrixoficial"}

# Onda de cópia (sorteio "!sorteio", "allanstagkishow" repetido por centenas): não é reação ao jogo.
# 19/11: o chat do allanstag teve 231 mensagens em 20 s de um único texto e isso cortava vídeo à toa.
COPIA_JANELA_MS = 20_000
COPIA_MIN_USUARIOS = 4


def _norm_chat(text: str) -> str:
    """Texto comparável: minúsculo, sem acento/pontuação e com repetições curtas ("kkkkk" = "kk")."""
    import re
    import unicodedata

    t = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w ]+", " ", t)
    t = re.sub(r"(\w)\1{2,}", r"\1\1", t)
    return " ".join(t.split())


class StreamSignals:
    def __init__(self, key: str, platform: str, url: str, work_dir: Path, lexicon: Lexicon,
                 threshold: float = 0.40, warmup_s: int = 120) -> None:
        self.key, self.platform, self.url = key, platform, url
        self.dir = work_dir
        self.lexicon = lexicon
        self.has_chat = platform in ("twitch", "youtube", "kick")
        # sem chat vale a MESMA nota escolhida no painel (antes era 0,55 fixo: "Corta em 0.55" com 0.50 escolhido)
        self.scorer = Scorer(threshold=threshold, audio_only_threshold=threshold, warmup_s=warmup_s,
                             has_chat=self.has_chat,
                             delay_s=20.0 if platform == "youtube" else 8.0)
        self.chat_total = 0
        self.chat_ignoradas = 0   # comandos e ondas de cópia (não contam na nota)
        self._copias: dict[str, deque[tuple[int, str]]] = {}
        self.chat_log: deque[tuple[int, str, str]] = deque(maxlen=8000)  # ~10 min de chat movimentado
        self._chat_times: list[int] = []
        self._last_by_user: dict[str, tuple[str, int]] = {}
        self._lock = threading.Lock()
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._yt: YouTubeChatTail | None = None
        self.started_ms = int(time.time() * 1000)
        self.notes: list[str] = []

    # ---------- ciclo de vida ----------
    def start(self) -> None:
        if self.platform == "twitch":
            channel = self.key.split(":", 1)[1]
            self._task = asyncio.get_running_loop().create_task(
                run_twitch_chat(channel, self.on_chat, self._stop))
        elif self.platform == "youtube":
            self._yt = YouTubeChatTail(self.url, self.dir / "chat")
            self._yt.start()
        elif self.platform == "kick":
            slug = self.key.split(":", 1)[1]
            self._task = asyncio.get_running_loop().create_task(
                run_kick_chat(slug, self.on_chat, self._stop, on_status=self._note))

    def _note(self, text: str) -> None:
        self.notes.append(text)

    def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
        if self._yt:
            self._yt.stop()

    # ---------- entradas ----------
    def _is_copy_wave(self, ts_ms: int, user: str, text: str, weight: float) -> bool:
        """Mesmo texto (sem palavra de reação) mandado por vários usuários em 20 s = sorteio/copypasta."""
        if weight > 0:
            return False          # "KKKK", "CARACA" repetido por todo mundo é reação de verdade
        key = _norm_chat(text)
        if not key:
            return False
        q = self._copias.setdefault(key, deque())
        while q and ts_ms - q[0][0] > COPIA_JANELA_MS:
            q.popleft()
        q.append((ts_ms, user))
        if len(self._copias) > 2000:      # não cresce sem limite numa live longa
            for k in [k for k, v in self._copias.items() if not v or ts_ms - v[-1][0] > COPIA_JANELA_MS]:
                del self._copias[k]
        return len({u for _, u in q}) >= COPIA_MIN_USUARIOS

    def on_chat(self, ts_ms: int, user: str, text: str) -> None:
        u = user.lower()
        if u in BOTS:
            return
        prev = self._last_by_user.get(u)
        if prev and prev[0] == text and ts_ms - prev[1] < 5000:
            return  # mesma mensagem repetida pelo mesmo usuário (spam)
        self._last_by_user[u] = (text, ts_ms)
        weight = self.lexicon.weight(text)
        if text.lstrip().startswith("!") or self._is_copy_wave(ts_ms, u, text, weight):
            with self._lock:
                self.chat_ignoradas += 1
                self.chat_log.append((ts_ms, user, text))   # aparece no vídeo, mas não vira nota
            return
        with self._lock:
            self.scorer.add_chat(ts_ms, weight)
            self.chat_total += 1
            self._chat_times.append(ts_ms)
            self.chat_log.append((ts_ms, user, text))

    def chat_between(self, start_ms: int, end_ms: int) -> list[list]:
        """Mensagens do chat no trecho de um corte: [[segundos desde start_ms, usuário, texto], ...]."""
        with self._lock:
            return [[round((ts - start_ms) / 1000, 2), u, t] for ts, u, t in self.chat_log if start_ms <= ts <= end_ms]

    def add_segments(self, segs: list[Segment], now_ms: int | None = None) -> None:
        """Mede o volume dos segmentos novos (chamar fora do loop principal: usa ffmpeg).

        Só os recentes: um atraso grande (fila velha, disco lento) não pode travar as outras lives.
        """
        now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        fresh = [s for s in segs if now_ms - s.end_ms <= 90_000][-15:]
        for s in fresh:
            db = segment_loudness(s.path)
            if db is not None:
                with self._lock:
                    self.scorer.add_audio(s.end_ms, db)

    # ---------- relógio ----------
    def tick(self, now_ms: int) -> Candidate | None:
        if self._yt:
            for ts, user, text in self._yt.poll():
                self.on_chat(ts, user, text)
        # chat que nunca chegou (Kick bloqueada, YouTube sem chat): passa a valer só o volume, com o limite próprio
        if self.has_chat and self.chat_total == 0 and now_ms - self.started_ms > 180_000:
            self.has_chat = False
            with self._lock:
                self.scorer.has_chat = False
                self.scorer.threshold = self.scorer.audio_only_threshold  # = a nota escolhida no painel
        with self._lock:
            cand = self.scorer.tick(now_ms)
            z = dict(self.scorer.last_z)
            score = self.scorer.last_score
        self._log(now_ms, score, z, cand)
        return cand

    def _log(self, now_ms: int, score: float, z: dict[str, float], cand: Candidate | None) -> None:
        """Uma linha por segundo em sinais.csv, para calibrar o limiar com lives reais."""
        try:
            path = self.dir / "sinais.csv"
            new = not path.exists()
            self.dir.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                if new:
                    f.write("ts_ms,nota,z_chat,z_reacoes,z_volume,chat_min,candidato\n")
                f.write(f"{now_ms},{score:.3f},{z.get('chat_velocity', 0):.2f},{z.get('chat_reaction', 0):.2f},"
                        f"{z.get('audio_peak', 0):.2f},{self.chat_per_min(now_ms)},{1 if cand else 0}\n")
        except OSError:
            pass

    def chat_per_min(self, now_ms: int) -> int:
        with self._lock:
            self._chat_times = [t for t in self._chat_times if now_ms - t <= 60_000]
            return len(self._chat_times)

    def summary(self, now_ms: int) -> str:
        warm = now_ms - self.started_ms >= self.scorer.warmup_ms
        chat = f"chat {self.chat_per_min(now_ms)}/min · " if self.has_chat else "sem chat · "
        nota = f"nota {self.scorer.last_score:.2f}" if warm else (
            f"aquecendo {max(0, (self.scorer.warmup_ms - (now_ms - self.started_ms)) // 1000)} s")
        return chat + nota
