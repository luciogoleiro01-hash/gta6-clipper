"""T040 — grava uma 'live' sintética (ffmpeg testsrc em tempo real), corta os últimos segundos.

Usa ffmpeg de verdade (Art. VI.2): nada de mock do pipeline de vídeo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from clipper.clipping.cutter import cut
from clipper.ingest.recorder import Recorder

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa de ffmpeg")


def fake_live_cmd(seconds: int = 30) -> list[str]:
    """'Live' falsa: vídeo e áudio de teste em tempo real (-re), saída MPEG-TS no stdout."""
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-re",
            "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={seconds}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:v", "libx264", "-preset", "ultrafast", "-g", "60", "-keyint_min", "60",
            "-c:a", "aac", "-f", "mpegts", "-"]


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True).stdout
    return float(json.loads(out)["format"]["duration"])


def test_record_buffer_and_cut_last_seconds(tmp_path: Path) -> None:
    rec = Recorder("test:fake", "Fake", "twitch", "fake://", tmp_path / "rec", buffer_minutes=0.25,
                   max_reconnects=0, source_cmd=fake_live_cmd(20))
    rec.start()
    deadline = time.time() + 30
    while time.time() < deadline and rec.buffered_seconds() < 12:
        rec.poll()
        time.sleep(0.5)
    assert rec.state == "gravando", rec.last_error
    assert rec.buffered_seconds() >= 10

    end = rec.latest_ms()
    assert end is not None and abs(end - time.time() * 1000) < 5_000  # horário real, não relativo
    segs = rec.select(end - 8_000, end)
    out = cut(segs, end - 8_000, end, tmp_path / "clip.mp4")
    rec.stop()
    assert 6.0 <= _duration(out) <= 11.0


def test_buffer_prunes_old_segments(tmp_path: Path) -> None:
    rec = Recorder("test:prune", "Fake", "twitch", "fake://", tmp_path / "rec", buffer_minutes=0.1,  # 6 s
                   max_reconnects=0, source_cmd=fake_live_cmd(16))
    rec.start()
    t0 = time.time()
    while time.time() - t0 < 15:
        rec.poll()
        time.sleep(0.5)
    rec.stop()
    files = list((tmp_path / "rec").rglob("seg_*.ts"))
    assert rec.buffered_seconds() <= 10
    assert len(files) <= 6  # ~8 segmentos foram gravados, os antigos foram apagados
