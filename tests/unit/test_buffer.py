"""Leitura do list.csv enquanto o ffmpeg escreve (bug de 18/11: nome com \\x00 derrubou o modo ao vivo)."""

from __future__ import annotations

from pathlib import Path

from clipper.ingest.buffer import SegmentBuffer


def test_partial_and_null_lines_wait_for_next_poll(tmp_path: Path) -> None:
    lst = tmp_path / "list.csv"
    lst.write_bytes(b"seg_000000.ts,0.000000,2.000000\nseg_000001.ts,2.000000,4.0\x00\x00\x00\x00\n")
    buf = SegmentBuffer(tmp_path)
    got = buf.poll(now_ms=10_000)
    assert [s.path.name for s in got] == ["seg_000000.ts"]           # linha com \x00 fica para depois
    lst.write_bytes(b"seg_000000.ts,0.000000,2.000000\nseg_000001.ts,2.000000,4.000000\nseg_0000")
    got = buf.poll(now_ms=12_000)
    assert [s.path.name for s in got] == ["seg_000001.ts"]           # a metade da 3ª linha também espera
    lst.write_bytes(b"seg_000000.ts,0.000000,2.000000\nseg_000001.ts,2.000000,4.000000\n"
                    b"seg_000002.ts,4.000000,6.000000\r\nlixo,,\n")
    got = buf.poll(now_ms=14_000)
    assert [s.path.name for s in got] == ["seg_000002.ts"]
    assert all("\x00" not in str(s.path) for s in buf.segments())
