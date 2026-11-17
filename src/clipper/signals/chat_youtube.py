"""Chat do YouTube ao vivo via yt-dlp (legenda `live_chat`), sem cota da API.

Exceção registrada no plan.md §9 (decisão do operador em 17/11/2026). O yt-dlp acompanha o chat da live e
escreve uma linha JSON por lote de mensagens; aqui lemos o arquivo conforme ele cresce.
"""

from __future__ import annotations

import json
import os
import subprocess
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
    """Roda o yt-dlp em segundo plano e devolve mensagens novas a cada `poll()`."""

    def __init__(self, url: str, out_dir: Path) -> None:
        self.url = url
        self.dir = out_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._proc: subprocess.Popen | None = None
        self._pos = 0
        self._path: Path | None = None
        self._buf = ""

    def start(self) -> None:
        log = (self.dir / "chat-ytdlp.log").open("w", encoding="utf-8")
        self._proc = subprocess.Popen(
            [*py_module("yt_dlp"), "--skip-download", "--write-subs", "--sub-langs", "live_chat",
             "--no-warnings", "-o", str(self.dir / "chat.%(ext)s"), self.url],
            stdout=log, stderr=log, creationflags=_NO_WINDOW)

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
        cands = sorted(self.dir.glob("chat*.live_chat.json*"), key=lambda p: p.stat().st_mtime, reverse=True)
        self._path = cands[0] if cands else None
        self._pos = 0
        return self._path

    def poll(self) -> list[tuple[int, str, str]]:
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
