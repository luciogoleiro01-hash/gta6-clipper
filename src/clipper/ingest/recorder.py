"""Gravador de uma live: fonte (streamlink/yt-dlp) → ffmpeg → segmentos .ts de 2 s (FR-003, FR-004).

Roda em uma thread própria com processos externos ligados por pipe, o que funciona igual no Windows e
no Linux. Cada reconexão grava numa subpasta nova (`run_N`), para não misturar linhas do tempo.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from clipper.ingest.buffer import Segment, SegmentBuffer
from clipper.tools import ffmpeg_path, py_module

# 1080p (a "fonte" da live): só copia os segmentos, sem recompactar, então quase não pesa no processador.
# Internet fraca: QUALIDADE_GRAVACAO=720p60,720p,best no .env
QUALITY = os.environ.get("QUALIDADE_GRAVACAO", "1080p60,1080p,936p60,900p60,720p60,720p,best")
MAX_HEIGHT = 720 if QUALITY.startswith("720") else 1080
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def default_tool(platform: str) -> str:
    return "yt-dlp" if platform == "kick" else "streamlink"


def next_tool(platform: str, current: str, failed_fast: bool) -> str:
    """No YouTube, se uma ferramenta cai logo de cara, a próxima tentativa usa a outra (22/11: o streamlink dava
    "We're experiencing technical difficulties / No playable streams" onde o yt-dlp ainda consegue)."""
    if platform != "youtube" or not failed_fast:
        return current
    return "yt-dlp" if current == "streamlink" else "streamlink"


def source_command(platform: str, url: str, tool: str | None = None) -> list[str]:
    """Comando que escreve o vídeo da live (MPEG-TS) na saída padrão."""
    if (tool or default_tool(platform)) == "yt-dlp":
        return [*py_module("yt_dlp"), "--quiet", "--no-warnings", "--no-part", "--hls-use-mpegts",
                "--ffmpeg-location", ffmpeg_path(), "-f", f"best[height<={MAX_HEIGHT}]/best", "-o", "-", url]
    return [*py_module("streamlink"), "--stdout", "--loglevel", "error", "--hls-live-edge", "3", url, QUALITY]


def segmenter_command(out_dir: Path, segment_seconds: int = 2) -> list[str]:
    return [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-fflags", "+genpts",
            "-i", "pipe:0", "-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy",
            "-f", "segment", "-segment_time", str(segment_seconds), "-segment_format", "mpegts",
            "-segment_list", str(out_dir / "list.csv"), "-segment_list_type", "csv",
            "-segment_list_flags", "+live", str(out_dir / "seg_%06d.ts")]


class Recorder:
    def __init__(self, key: str, label: str, platform: str, url: str, base_dir: Path,
                 buffer_minutes: float = 10.0, max_reconnects: int = 10,
                 source_cmd: list[str] | None = None) -> None:
        self.key, self.label, self.platform, self.url = key, label, platform, url
        self.base_dir = base_dir
        self.buffer_minutes = buffer_minutes
        self.max_reconnects = max_reconnects
        self._source_cmd = source_cmd
        self.state = "parado"
        self.reconnects = 0
        self.last_error = ""
        self.started_at = time.time()
        self._session = time.strftime("%Y%m%d_%H%M%S")
        self._runs: list[SegmentBuffer] = []
        self._stop = threading.Event()
        self._procs: list[subprocess.Popen] = []
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, name=f"rec-{key}", daemon=True)

    # ---------- ciclo de vida ----------
    def start(self) -> None:
        self.state = "iniciando"
        self.clear_stale()
        self._thread.start()

    def clear_stale(self) -> int:
        """Apaga vídeo e listas de sessões anteriores desta live (18/11: a sessão nova reaproveitava `run_1`,
        relia 5 h de segmentos velhos e ignorava os novos, que tinham os mesmos nomes; nada era cortado)."""
        removed = 0
        if not self.base_dir.exists():
            return 0
        for old in self.base_dir.glob("run_*"):
            if not old.is_dir():
                continue
            for f in list(old.glob("seg_*.ts")) + list(old.glob("list.csv")):
                try:
                    f.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed

    def stop(self, cleanup: bool = True) -> None:
        self._stop.set()
        self._kill()
        self.state = "parado"
        if cleanup:  # apaga os segmentos de vídeo (os clipes já foram cortados); mantém logs e sinais
            for seg in self.base_dir.rglob("seg_*.ts"):
                seg.unlink(missing_ok=True)

    def alive(self) -> bool:
        return self._thread.is_alive()

    def _kill(self) -> None:
        for p in self._procs:
            if p.poll() is None:
                p.terminate()
        for p in self._procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        self._procs = []

    def _loop(self) -> None:
        attempt = 0
        tool = default_tool(self.platform)
        while not self._stop.is_set():
            # nome único por sessão: nunca mistura com gravações antigas que sobraram no disco
            run_dir = self.base_dir / f"run_{self._session}_{len(self._runs) + 1}"
            run_dir.mkdir(parents=True, exist_ok=True)
            for f in list(run_dir.glob("seg_*.ts")) + list(run_dir.glob("list.csv")):
                f.unlink(missing_ok=True)
            with self._lock:
                self._runs.append(SegmentBuffer(run_dir, self.buffer_minutes))
            src_cmd = self._source_cmd or source_command(self.platform, self.url, tool)
            started = time.time()
            err = ""
            try:
                with (run_dir / "fonte.log").open("w", encoding="utf-8") as src_log, \
                        (run_dir / "ffmpeg.log").open("w", encoding="utf-8") as ff_log:
                    src = subprocess.Popen(src_cmd, stdout=subprocess.PIPE, stderr=src_log,
                                           creationflags=_NO_WINDOW)
                    seg = subprocess.Popen(segmenter_command(run_dir), stdin=src.stdout,
                                           stdout=subprocess.DEVNULL, stderr=ff_log, creationflags=_NO_WINDOW)
                    if src.stdout:
                        src.stdout.close()  # o ffmpeg é o único leitor do pipe
                    self._procs = [src, seg]
                    self.state = "gravando"
                    seg.wait()
                    if src.poll() is None:
                        src.terminate()
            except Exception as e:  # noqa: BLE001
                err = str(e)
            finally:
                self._kill()
            if self._stop.is_set():
                break
            # o erro desta tentativa (antes ficava o da primeira para sempre, mesmo depois de voltar a gravar)
            self.last_error = err or _tail(run_dir / "fonte.log") or _tail(run_dir / "ffmpeg.log")
            failed_fast = time.time() - started <= 120
            new_tool = next_tool(self.platform, tool, failed_fast)
            if new_tool != tool:
                self.last_error = f"{self.last_error} (tentando de novo com o {new_tool})".strip()
                tool = new_tool
            if not failed_fast:
                attempt = 0  # gravou por um tempo: conta como queda nova, não como falha seguida
            attempt += 1
            self.reconnects += 1
            if attempt > self.max_reconnects:
                self.state = "falhou"
                return
            self.state = "reconectando"
            self._stop.wait(min(60, 2 ** attempt))
        self.state = "parado"

    # ---------- buffer ----------
    def poll(self) -> list[Segment]:
        """Lê segmentos novos e apaga os antigos. Chamar ~1x por segundo."""
        with self._lock:
            runs = list(self._runs)
        new: list[Segment] = []
        for b in runs:
            new += b.poll()
            b.prune()
        return new

    def select(self, start_ms: int, end_ms: int) -> list[Segment]:
        with self._lock:
            runs = list(self._runs)
        out: list[Segment] = []
        for b in runs:
            out += b.select(start_ms, end_ms)
        return sorted(out, key=lambda s: s.start_ms)

    def latest_ms(self) -> int | None:
        with self._lock:
            vals = [b.latest_ms() for b in self._runs]
        vals = [v for v in vals if v]
        return max(vals) if vals else None

    def buffered_seconds(self) -> int:
        with self._lock:
            segs = [s for b in self._runs for s in b.segments()]
        return int(sum(s.end_ms - s.start_ms for s in segs) / 1000)


def _tail(path: Path, n: int = 300) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()[-n:]
    except OSError:
        return ""
