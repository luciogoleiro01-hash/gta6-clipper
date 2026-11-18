"""Chat do YouTube ao vivo via yt-dlp (legenda `live_chat`), sem cota da API.

Exceção registrada no plan.md §9 (decisão do operador em 17/11/2026). O yt-dlp acompanha o chat da live e
escreve uma linha JSON por lote de mensagens; aqui lemos o arquivo conforme ele cresce.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import time
from collections import deque
from pathlib import Path
from typing import Any

from clipper.tools import py_module

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _renderers(obj: Any) -> list[dict]:
    out: list[dict] = []
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            r = o.get("liveChatTextMessageRenderer") or o.get("liveChatPaidMessageRenderer")
            if isinstance(r, dict):
                out.append(r)
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    return out


def parse_youtube_chat_line(line: str) -> list[tuple[int, str, str]]:
    """Uma linha do arquivo .live_chat.json → [(ts_ms, autor, texto)]."""
    try:
        data = json.loads(line)
    except (json.JSONDecodeError, ValueError):
        return []
    msgs = []
    for r in reversed(_renderers(data)):
        runs = (r.get("message") or {}).get("runs") or []
        parts = []
        for run in runs:
            if "text" in run:
                parts.append(run["text"])
            elif "emoji" in run:
                sc = run["emoji"].get("shortcuts") or []
                parts.append(sc[0] if sc else "")
        try:
            ts = int(r.get("timestampUsec", "0")) // 1000
        except ValueError:
            continue
        author = (r.get("authorName") or {}).get("simpleText", "")
        msgs.append((ts, author, "".join(parts).strip()))
    return msgs


class YouTubeChatTail:
    """Roda o yt-dlp em segundo plano e devolve mensagens novas a cada `poll()`.

    Em lives, o yt-dlp às vezes baixa só o lote inicial do chat e termina (visto em 18/11 com o Gameplayrj:
    "chat 0/min" depois do primeiro minuto). Por isso, quando o processo termina, ele é reiniciado a cada
    `restart_s` segundos num arquivo novo, e as mensagens repetidas entre um arquivo e outro são descartadas.
    """

    def __init__(self, url: str, out_dir: Path, restart_s: float = 8.0) -> None:
        self.url = url
        self.dir = out_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.restart_s = restart_s
        self._proc: subprocess.Popen | None = None
        self._run = 0
        self._started = 0.0
        self._pos = 0
        self._path: Path | None = None
        self._buf = ""
        self._seen: set[tuple[int, str, str]] = set()
        self._seen_order: deque[tuple[int, str, str]] = deque()
        self.restarts = 0

    def start(self) -> None:
        self._run += 1
        self._path, self._pos, self._buf = None, 0, ""
        for old in self.dir.glob("chat_*.live_chat.json*"):  # arquivos de rodadas anteriores
            if not old.name.startswith(f"chat_{self._run}."):
                with contextlib.suppress(OSError):
                    old.unlink()
        log = (self.dir / "chat-ytdlp.log").open("w", encoding="utf-8")
        self._proc = subprocess.Popen(
            [*py_module("yt_dlp"), "--skip-download", "--write-subs", "--sub-langs", "live_chat",
             "--no-warnings", "-o", str(self.dir / f"chat_{self._run}.%(ext)s"), self.url],
            stdout=log, stderr=log, creationflags=_NO_WINDOW)
        self._started = time.monotonic()

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _find(self) -> Path | None:
        if self._path and self._path.exists():
            return self._path
        cands = sorted(self.dir.glob(f"chat_{self._run}.live_chat.json*"), key=lambda p: p.stat().st_mtime,
                       reverse=True)
        if cands and cands[0] != self._path:
            self._path, self._pos, self._buf = cands[0], 0, ""
        return self._path

    def _new(self, msgs: list[tuple[int, str, str]]) -> list[tuple[int, str, str]]:
        out = []
        for m in msgs:
            if m in self._seen:
                continue
            self._seen.add(m)
            self._seen_order.append(m)
            out.append(m)
        while len(self._seen_order) > 20000:
            self._seen.discard(self._seen_order.popleft())
        return out

    def _read(self) -> list[tuple[int, str, str]]:
        path = self._find()
        if not path:
            return []
        try:
            with path.open("r", encoding="utf-8", errors="replace") as f:
                f.seek(self._pos)
                chunk = f.read()
                self._pos = f.tell()
        except OSError:
            return []
        self._buf += chunk
        *lines, self._buf = self._buf.split("\n")
        out: list[tuple[int, str, str]] = []
        for line in lines:
            out += parse_youtube_chat_line(line)
        return out

    def poll(self) -> list[tuple[int, str, str]]:
        msgs = self._read()
        if self._proc is not None and self._proc.poll() is not None:
            if self._buf.strip():  # última linha sem \n
                msgs += parse_youtube_chat_line(self._buf)
                self._buf = ""
            if time.monotonic() - self._started >= self.restart_s:
                self.restarts += 1
                self.start()
        return self._new(msgs)
