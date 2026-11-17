"""T112 — vertical 1080×1920 com crédito e legenda (contrato T021 do plano original)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clipper.postprocess.job import process_clip, read_meta
from clipper.postprocess.titles import credit_text, streamer_name, suggest
from clipper.postprocess.transcriber import Word, chunk_captions
from clipper.postprocess.vertical import Caption, RenderError, render_vertical

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa de ffmpeg")


def _clip(path: Path, seconds: int = 6) -> Path:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=60:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(path)], check=True)
    return path


def _probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,width,height:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True).stdout
    return json.loads(out)


def test_vertical_has_size_audio_and_requires_credit(tmp_path: Path) -> None:
    src = _clip(tmp_path / "corte.mp4")
    out = render_vertical(src, tmp_path / "corte_vertical.mp4", "@Cross · YouTube",
                          [Caption(0.5, 1.5, "olha isso"), Caption(1.5, 2.8, "NÃO ACREDITO")])
    info = _probe(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert 5.0 <= float(info["format"]["duration"]) <= 7.0
    assert (tmp_path / "corte_vertical.credito.txt").read_text(encoding="utf-8") == "@CROSS · YOUTUBE"
    assert "NÃO ACREDITO" in (tmp_path / "corte_vertical.ass").read_text(encoding="utf-8")
    with pytest.raises(RenderError):
        render_vertical(src, tmp_path / "sem_credito.mp4", "")


def test_center_layout(tmp_path: Path) -> None:
    src = _clip(tmp_path / "c.mp4", 3)
    out = render_vertical(src, tmp_path / "c_vertical.mp4", "@Fulano · Twitch", layout="center")
    v = next(s for s in _probe(out)["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)


def test_process_clip_writes_meta_without_whisper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clipper.postprocess import transcriber

    monkeypatch.setattr(transcriber, "available", lambda: False)
    src = _clip(tmp_path / "Cross_YouTube_120000_auto.mp4", 4)
    meta = process_clip(src, "Cross (YouTube)", "youtube", "https://www.youtube.com/watch?v=abc")
    assert meta["estado"] == "pronto"
    assert Path(meta["vertical"]).exists()
    assert meta["credito"] == "@Cross · YouTube"
    assert "#GTA6" in meta["hashtags"] and "#Cross" in meta["hashtags"]
    assert "https://www.youtube.com/watch?v=abc" in meta["descricao"]
    assert read_meta(src)["estado"] == "pronto"


def test_chunk_captions_short_blocks_no_overlap() -> None:
    words = [Word(0.0, 0.3, "olha"), Word(0.3, 0.5, "isso"), Word(0.5, 0.8, "mano"), Word(0.8, 1.0, "que"),
             Word(1.0, 1.3, "loucura!"), Word(3.0, 3.4, "caramba")]
    caps = chunk_captions(words)
    assert [c.text for c in caps] == ["olha isso mano", "que loucura!", "caramba"]
    assert all(caps[i].end <= caps[i + 1].start for i in range(len(caps) - 1))


def test_titles_and_credit() -> None:
    assert streamer_name("Davy Jones (Kick)") == "Davy Jones"
    assert credit_text("Davy Jones (Kick)", "kick") == "@Davy Jones · Kick"
    s = suggest("Davy Jones (Kick)", "kick", "https://kick.com/davyjones", "Não acredito nisso. Mano!")
    assert len(s["titulos"]) == 3 and "#DavyJones" in s["hashtags"]  # type: ignore[operator]


def test_stack_layout_geometry() -> None:
    from clipper.postprocess.vertical import Box, build_filter, facecam_crop, fit_aspect, top_height

    moldura = Box(2, 318, 246, 136)  # moldura real da facecam do Gaules (720p)
    cam = fit_aspect(moldura, 111, 434, 1080 / 960)  # recorte meio a meio centrado no rosto
    assert abs(cam.w / cam.h - 1080 / 960) < 0.05
    assert moldura.x <= cam.x and cam.x + cam.w <= moldura.x + moldura.w
    assert cam.x <= 111 <= cam.x + cam.w  # o rosto fica dentro do recorte
    th = top_height(cam)
    assert th == 960
    vf = build_filter("stack", "c.txt", None, "l.ass", cam, 1280, 720)
    assert "vstack=inputs=2" in vf and "scale=1080:960" in vf
    assert "subtitles='l.ass'" in vf and "drawtext=textfile='c.txt'" in vf and "y=1750" in vf
    from clipper.postprocess.vertical import gameplay_x

    gx = gameplay_x(1280, 810, moldura)  # câmera à esquerda: o jogo começa depois da moldura
    assert gx >= moldura.x + moldura.w and gx + 810 <= 1280
    assert gameplay_x(1280, 810, Box(1100, 400, 170, 120)) + 810 <= 1100  # câmera à direita
    est = facecam_crop(Box(68, 382, 86, 86), 1280, 720)
    assert est.x >= 0 and est.y >= 0 and est.x + est.w <= 1280 and est.y + est.h <= 720


def test_no_face_falls_back_to_blur(tmp_path: Path) -> None:
    from clipper.postprocess.vertical import choose_layout

    assert choose_layout(_clip(tmp_path / "semrosto.mp4", 3)) == ("blur", None)


def test_load_audio_without_pyav(tmp_path: Path) -> None:
    from clipper.postprocess.transcriber import load_audio

    audio = load_audio(_clip(tmp_path / "a.mp4", 2))
    assert 30_000 <= len(audio) <= 34_000  # ~2 s a 16 kHz
