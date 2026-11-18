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


def test_shorter_read_never_duplicates_segments(tmp_path: Path) -> None:
    """18/11: uma leitura "curta" (trecho não escrito no meio) fazia reler linhas → corte repetia cada 2 s."""
    lst = tmp_path / "list.csv"
    full = b"".join(f"seg_{i:06d}.ts,{2 * i}.0,{2 * i + 2}.0\n".encode() for i in range(10))
    lst.write_bytes(full)
    buf = SegmentBuffer(tmp_path)
    assert len(buf.poll(now_ms=100_000)) == 10
    lines = full.split(b"\n")
    lst.write_bytes(b"\n".join(lines[:4]) + b"\n" + b"\x00" * 40 + b"\n" + b"\n".join(lines[5:]))
    assert buf.poll(now_ms=101_000) == []          # leitura curta: nada novo, nada relido
    lst.write_bytes(full + b"seg_000010.ts,20.0,22.0\n")
    got = buf.poll(now_ms=102_000)
    assert [s.path.name for s in got] == ["seg_000010.ts"]
    names = [s.path.name for s in buf.segments()]
    assert len(names) == len(set(names)) == 11
