"""T202 — enquadramento: escolha do rosto, suavização sem tremer, sendcmd e remapeamento."""

from __future__ import annotations

import subprocess
from pathlib import Path

from clipper.postprocess.reframe import (
    FaceTrack,
    crop_path,
    fill_gaps,
    is_static,
    median_filter,
    pick,
    resample,
    sendcmd_text,
    smooth,
    track_faces,
)


def test_pick_keeps_same_person_and_respects_region() -> None:
    a = (100.0, 100.0, 40.0, 40.0, 0.9)   # centro (120, 120)
    b = (400.0, 100.0, 60.0, 60.0, 0.95)  # maior, mas longe
    assert pick([a, b], None, None, 10) == b                    # sem histórico: o maior
    assert pick([a, b], (118.0, 122.0), None, 10) == a          # com histórico: o mesmo rosto
    assert pick([a, b], None, (0, 0, 300, 300), 10) == a        # só dentro da facecam
    assert pick([a], None, None, 50) is None                    # pequeno demais


def test_smoothing_ignores_jitter_and_follows_real_moves() -> None:
    jitter = [500 + (3 if i % 2 else -3) for i in range(30)]
    assert max(smooth(median_filter(jitter), deadzone=20)) - min(smooth(median_filter(jitter), deadzone=20)) < 4
    move = [500.0] * 10 + [800.0] * 30
    out = smooth(move, deadzone=20)
    assert out[9] == 500 and abs(out[-1] - 800) < 5
    assert all(b - a <= 0.25 * 300 + 1e-6 for a, b in zip(out, out[1:], strict=False))  # anda aos poucos
    assert fill_gaps([None, None, 3.0, None, 5.0]) == [3.0, 3.0, 3.0, 3.0, 5.0]
    assert fill_gaps([None, None]) is None


def test_crop_path_clamps_and_sendcmd_only_emits_changes() -> None:
    tr = FaceTrack(times=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0], cx=[100.0, 100.0, None, 1200.0, 1200.0, 1200.0],
                   cy=[300.0] * 6, size=[80.0] * 6, width=1280, height=720)
    path = crop_path(tr, "x", crop_size=400, lo=0, hi=880)
    assert path is not None and path[0][1] == 0 and all(0 <= v <= 880 and v % 2 == 0 for _, v in path)
    assert path[-1][1] > path[0][1]
    txt = sendcmd_text(path, target="crop@cam", param="x")
    lines = txt.strip().splitlines()
    assert lines[0].startswith("0.00 crop@cam x ")
    assert len(lines) == len({ln.split()[-1] for ln in lines})  # sem repetir o mesmo valor seguido
    cut = sendcmd_text(path, remap=lambda t: None if 0.3 < t < 0.5 else t)
    assert all(not (0.3 < float(ln.split()[0]) < 0.5) for ln in cut.strip().splitlines())
    assert resample([(0.0, 0), (1.0, 100)], 0.5) == [(0.0, 0), (0.5, 50), (1.0, 100)]
    assert is_static([(0, 10), (1, 14)]) and not is_static([(0, 10), (1, 40)])


def test_track_without_faces(tmp_path: Path) -> None:
    src = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=2:r=30",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    tr = track_faces(src, fps=5)
    assert tr is not None and tr.width == 640 and len(tr.times) >= 9
    assert tr.found_ratio == 0.0
