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
    ass = (tmp_path / "corte_vertical.ass").read_text(encoding="utf-8")
    assert "NÃO" in ass and "ACREDITO" in ass
    assert (tmp_path / "corte_vertical.marca.txt").read_text(encoding="utf-8") == "@gtheftclipsbr"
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
    assert "#gta6" in meta["hashtags"] and "#cross" in meta["hashtags"]
    assert "https://www.youtube.com/watch?v=abc" in meta["descricao"]
    assert read_meta(src)["estado"] == "pronto"
    assert 1 <= meta["nota_viral"] <= 99 and meta["curadoria"]["motivos"]
    assert meta["plano"]["inicio"] == 0.0 and meta["plano"]["fim"] == pytest.approx(4.0, abs=0.1)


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
    cam = fit_aspect(moldura, 111, 434, 1080 / 830)  # recorte da câmera (43% da tela) centrado no rosto
    assert abs(cam.w / cam.h - 1080 / 830) < 0.05
    assert moldura.x <= cam.x and cam.x + cam.w <= moldura.x + moldura.w
    assert cam.x <= 111 <= cam.x + cam.w  # o rosto fica dentro do recorte
    th = top_height(cam)
    assert th == 830   # estilo KaBuM (18/11)
    vf = build_filter("stack", "c.txt", None, "l.ass", cam, 1280, 720)
    assert "vstack=inputs=2" in vf and "scale=1080:830" in vf
    assert "subtitles='l.ass'" in vf and "drawtext=textfile='c.txt'" in vf and "y=1730" in vf
    assert "fontsize=40" in vf and "marca" not in vf  # sem marca d'água quando não pedida
    vf2 = build_filter("stack", "c.txt", None, None, cam, 1280, 720, watermark_file="m.txt")
    assert "drawtext=textfile='m.txt'" in vf2 and "white@0.35" in vf2 and "y=1782" in vf2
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


def test_watermark_configurable_and_can_be_disabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clipper.postprocess.vertical import watermark_text

    monkeypatch.setenv("MARCA_DAGUA", "@outrocanal")
    assert watermark_text() == "@outrocanal"
    src = _clip(tmp_path / "w.mp4", 2)
    render_vertical(src, tmp_path / "w_vertical.mp4", "@Fulano · Twitch", layout="blur", watermark="")
    assert not (tmp_path / "w_vertical.marca.txt").exists()


def test_caption_edit_keeps_times_and_rerenders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clipper.postprocess.job import apply_caption_edits, apply_edits, read_meta, write_meta

    marca = tmp_path / "marca.yaml"
    marca.write_text("legenda: true\ncapa: false\n", encoding="utf-8")  # o padrão agora é sem legenda
    monkeypatch.setenv("MARCA_ARQUIVO", str(marca))

    src = _clip(tmp_path / "e.mp4", 4)
    write_meta(src, {"estado": "pronto", "streamer": "Cross", "plataforma": "youtube", "origem": "https://y/x",
                     "credito": "@Cross · YouTube", "duracao_original_s": 4.0,
                     "palavras": [[0.5, 1.0, "olha"], [1.0, 1.5, "iso"], [1.6, 2.2, "nao"], [2.2, 2.8, "credito"]],
                     "plano": {"inicio": 0.0, "fim": 4.0, "gancho": "", "layout": "blur", "emojis": False,
                               "pausas": False}})
    m = apply_caption_edits(src, ["olha isso", "não acredito"])
    assert m["estado"] == "pronto" and m["legenda_editada"]
    assert read_meta(src)["transcricao"] == "olha isso não acredito"
    assert [p[2] for p in m["palavras"]] == ["olha", "isso", "não", "acredito"]
    assert m["palavras"][0][0] == 0.5 and abs(m["palavras"][-1][1] - 2.8) < 1e-6  # mesmos tempos dos blocos
    ass = (tmp_path / "e_vertical.ass").read_text(encoding="utf-8")
    assert "ACREDITO" in ass and "NÃO" in ass
    m2 = apply_edits(src, {"inicio": 1.0, "fim": 3.5, "gancho": "olha o que ele fez", "layout": "center"})
    assert m2["plano"]["inicio"] == 1.0 and m2["render"]["layout"] == "center"
    assert 2.3 <= float(_probe(Path(m2["vertical"]))["format"]["duration"]) <= 2.7
    assert m2["render"]["titulo_fixo"] is True and m2["plano"]["gancho"] == "olha o que ele fez"
    assert (tmp_path / "e_vertical.titulo.png").exists()   # estilo KaBuM: título branco em PNG
    with pytest.raises(ValueError):
        apply_edits(src, {"inicio": 3.0, "fim": 3.2})


def test_full_plan_window_hook_emojis_pauses(tmp_path: Path) -> None:
    from clipper.postprocess.captions import W_
    from clipper.postprocess.style import Style
    from clipper.postprocess.vertical import RenderPlan, render_plan

    src = _clip(tmp_path / "p.mp4", 10)
    words = [W_(1.0, 1.4, "olha"), W_(1.4, 1.8, "a"), W_(1.8, 2.3, "polícia!"), W_(6.0, 6.4, "kkkkk"),
             W_(6.4, 6.9, "caraca")]
    info = render_plan(src, tmp_path / "p_vertical.mp4", RenderPlan(
        credit="@Fulano · Twitch", words=words, start=0.5, end=8.0, hook="olha a polícia", layout="blur",
        style=Style(gancho_estilo="titulo", aviso_spoiler=False), emojis=True, cut_pauses=True))
    assert info["inicio_s"] == 0.5 and info["fim_s"] == 8.0
    assert info["pausas_cortadas"] == 1 and info["duracao_s"] < 6.0          # pausa de 1,8–6,0 s cortada
    assert info["emojis"] == ["1f6a8"]  # 👀 de "olha" cede para 🚨; "kkkkk" cai a menos de 4 s
    d = float(_probe(tmp_path / "p_vertical.mp4")["format"]["duration"])
    assert abs(d - info["duracao_s"]) < 0.35
    ass = (tmp_path / "p_vertical.ass").read_text(encoding="utf-8")
    assert "Titulo,,0,0,0,," in ass and "OLHA A POLÍCIA" in ass   # estilo "titulo" (padrão desde 18/11)


def test_caption_font_found_in_project_fonts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    from clipper.postprocess import vertical

    dejavu = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    if not dejavu.exists():
        pytest.skip("sem fonte de teste")
    assert vertical.font_family(dejavu) == "DejaVu Sans"
    fonts = tmp_path / "fonts"
    fonts.mkdir()
    shutil.copy(dejavu, fonts / "pricedown bl.ttf")  # simula a Pricedown baixada pelo operador
    monkeypatch.setattr(vertical, "PROJECT_FONTS", fonts)
    monkeypatch.delenv("LEGENDA_FONTE", raising=False)
    assert vertical.caption_font() == (fonts / "pricedown bl.ttf", "DejaVu Sans")
    src = _clip(tmp_path / "f.mp4", 2)
    render_vertical(src, tmp_path / "f_vertical.mp4", "@Fulano · Twitch", [Caption(0, 1.5, "vai ter um cara")],
                    layout="blur")
    assert "Style: Corte,DejaVu Sans," in (tmp_path / "f_vertical.ass").read_text(encoding="utf-8")


def test_both_versions_rendered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clipper.postprocess.job import apply_edits, variant_path, write_meta

    marca = tmp_path / "marca.yaml"
    marca.write_text("versoes: ambas\n", encoding="utf-8")   # o padrão agora é só o fundo desfocado
    monkeypatch.setenv("MARCA_ARQUIVO", str(marca))

    src = _clip(tmp_path / "b.mp4", 3)
    write_meta(src, {"estado": "pronto", "streamer": "Cross", "plataforma": "youtube", "credito": "@Cross · YouTube",
                     "duracao_original_s": 3.0, "palavras": [[0.5, 1.0, "olha"]],
                     "plano": {"inicio": 0.0, "fim": 3.0, "gancho": "", "layout": "center", "emojis": False,
                               "pausas": False}})
    m = apply_edits(src, {"gancho": "teste"})
    assert [v["nome"] for v in m["versoes"]] == ["principal", "blur"]
    assert variant_path(src, "blur").exists() and variant_path(src, "principal").exists()
    v = next(s for s in _probe(variant_path(src, "blur"))["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)


def test_caption_can_be_turned_off_keeping_hook(tmp_path: Path) -> None:
    from clipper.postprocess.captions import W_
    from clipper.postprocess.job import apply_edits, read_meta, write_meta
    from clipper.postprocess.style import Style
    from clipper.postprocess.vertical import RenderPlan, render_plan

    src = _clip(tmp_path / "n.mp4", 3)
    words = [W_(0.5, 1.0, "olha"), W_(1.0, 1.6, "isso")]
    info = render_plan(src, tmp_path / "n_vertical.mp4", RenderPlan(
        credit="@Fulano · Twitch", words=words, hook="sem legenda", layout="blur", style=Style(gancho_estilo="titulo"),
        captions=False))
    ass = (tmp_path / "n_vertical.ass").read_text(encoding="utf-8")
    assert info["legenda"] is False and "SEM LEGENDA" in ass and ",Corte,," not in ass
    write_meta(src, {"estado": "pronto", "streamer": "Cross", "plataforma": "youtube", "credito": "@Cross · YouTube",
                     "duracao_original_s": 3.0, "palavras": [[0.5, 1.0, "olha"]],
                     "plano": {"inicio": 0.0, "fim": 3.0, "gancho": "", "layout": "blur", "emojis": False,
                               "pausas": False}})
    m = apply_edits(src, {"legenda": False})
    assert m["plano"]["legenda"] is False and read_meta(src)["render"]["legenda"] is False
    m = apply_edits(src, {"legenda": True})
    assert m["render"]["legenda"] is True


def test_timed_caption_blocks_from_editor(tmp_path: Path) -> None:
    """Editor com tempo (18/11): cada linha tem início/fim; o texto aparece exatamente ali."""
    from clipper.postprocess.job import apply_edits, write_meta

    src = _clip(tmp_path / "t.mp4", 4)
    write_meta(src, {"estado": "pronto", "streamer": "Cross", "plataforma": "youtube", "credito": "@Cross · YouTube",
                     "duracao_original_s": 4.0, "palavras": [[0.5, 1.0, "olha"], [1.0, 1.5, "iso"]],
                     "plano": {"inicio": 0.0, "fim": 4.0, "gancho": "", "layout": "blur", "emojis": False,
                               "pausas": False}})
    m = apply_edits(src, {"blocos": [[2.0, 3.0, "não acredito"], [0.5, 1.5, "olha isso"], [3.5, 9.0, "fim"]]})
    ws = m["palavras"]
    assert [w[2] for w in ws] == ["olha", "isso", "não", "acredito", "fim"]   # ordenado pelo tempo
    assert ws[0][0] == 0.5 and abs(ws[3][1] - 3.0) < 1e-6 and ws[4][1] <= 4.0  # fim limitado ao trecho
    assert [b[2] for b in m["legenda_blocos"]][0].startswith("olha")


def test_blur_watermark_on_video_and_two_pass_loudness(tmp_path: Path) -> None:
    """18/11: no fundo desfocado a marca fica em cima do vídeo do jogo; volume com ganho fixo (sem "respirar")."""
    from clipper.postprocess.vertical import VIDEO_Y, WATERMARK_Y, loudnorm_filter, watermark_y

    assert watermark_y("blur") == VIDEO_Y + 22 and watermark_y("center") == WATERMARK_Y
    assert watermark_y("stack") == 34   # estilo KaBuM: topo da câmera (a divisa é do título)
    src = _clip(tmp_path / "l.mp4", 3)
    f = loudnorm_filter(src, 0.0, 3.0)
    assert f.startswith("loudnorm=I=-14") and ("linear=true" in f or f == "loudnorm=I=-14:TP=-1.5:LRA=11")
    assert loudnorm_filter(tmp_path / "nao_existe.mp4", 0, 3) == "loudnorm=I=-14:TP=-1.5:LRA=11"


def test_live_style_title_and_chat_in_video(tmp_path: Path) -> None:
    """Estilo de live (18/11): título amarelo com subtítulo e chat da live; o chat nunca cobre o crédito."""
    import re

    from clipper.postprocess.style import Style
    from clipper.postprocess.vertical import CREDIT_Y, RenderPlan, render_plan

    src = _clip(tmp_path / "c.mp4", 6)
    chat = [[1.0, "ana", "KKKKKK"], [2.0, "nightbot", "siga"], [3.0, "bob", "que isso"], [9.0, "fora", "depois"]]
    info = render_plan(src, tmp_path / "c_vertical.mp4", RenderPlan(
        credit="@Fulano · Twitch", start=0.5, end=5.5, hook="olha isso", subtitle="caiu no bait", layout="blur",
        style=Style(gancho_estilo="titulo", chat=True), chat=chat, captions=False))
    assert info["chat_mensagens"] == 2   # sem o bot e sem a mensagem fora do trecho
    ass = (tmp_path / "c_vertical.ass").read_text(encoding="utf-8")
    assert "OLHA ISSO" in ass and "(CAIU NO BAIT)" in ass and "KKKKKK" in ass and "siga" not in ass
    ys = [int(m) for m in re.findall(r"ChatMsg,,0,0,0,,\{\\an7\\pos\(\d+,(\d+)\)", ass)]
    assert ys and max(ys) < CREDIT_Y - 30


def test_signals_keep_chat_for_the_cut(tmp_path: Path) -> None:
    from clipper.signals.pipeline import StreamSignals

    sig = StreamSignals.__new__(StreamSignals)  # sem abrir conexão de chat
    import threading
    from collections import deque

    sig._lock = threading.Lock()
    sig.chat_log = deque([(1_000, "a", "oi"), (5_000, "b", "KKKK"), (9_000, "c", "fim")])
    assert sig.chat_between(4_000, 9_000) == [[1.0, "b", "KKKK"], [5.0, "c", "fim"]]


def test_relative_output_dir_with_fixed_headline_and_spoiler(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """O app grava em data/clipes/<dia>/ (caminho relativo) e roda o ffmpeg dentro dessa pasta:
    o PNG do título fixo e o do aviso de spoiler precisam ser achados mesmo assim."""
    from clipper.postprocess.style import Style
    from clipper.postprocess.vertical import RenderPlan, render_plan

    monkeypatch.chdir(tmp_path)
    day = Path("data") / "clipes" / "2026-11-18"
    day.mkdir(parents=True)
    src = _clip(day / "r.mp4", 6)
    info = render_plan(src, day / "r_vertical.mp4", RenderPlan(
        credit="@Fulano · YouTube", hook="ele precisa de dinheiro", layout="blur",
        style=Style(gancho_estilo="fixo", aviso_spoiler=True)))
    assert info["titulo_fixo"] is True and info["aviso_spoiler"] is True
    assert (day / "r_vertical.mp4").exists() and (day / "r_vertical.titulo.png").exists()


def test_stack_caption_goes_below_fixed_title(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Título fixo fica na divisa da câmera com o jogo: a legenda não pode ficar por cima dele."""
    import re

    from PIL import Image

    from clipper.postprocess import vertical
    from clipper.postprocess.captions import W_
    from clipper.postprocess.style import Style
    from clipper.postprocess.vertical import TOP_H, Box, RenderPlan, render_plan

    moldura = Box(2, 318, 246, 136)   # facecam do Gaules (720p), como no teste de geometria
    monkeypatch.setattr(vertical, "choose_layout_full",
                        lambda src: ("stack", vertical.fit_aspect(moldura, 111, 434, 1080 / 830), moldura))
    monkeypatch.setattr(vertical, "detect_face", lambda *a, **k: None)   # sem acompanhar rosto no teste

    src = _clip(tmp_path / "s.mp4", 6)
    words = [W_(0.5, 0.9, "caraca"), W_(0.9, 1.4, "mano"), W_(1.4, 2.0, "olha")]
    info = render_plan(src, tmp_path / "s_vertical.mp4", RenderPlan(
        credit="@Fulano · YouTube", words=words, hook="ele precisa de dinheiro", layout="stack",
        style=Style(gancho_estilo="fixo", aviso_spoiler=False, legenda=True), captions=True))
    assert info["layout"] == "stack" and info["titulo_fixo"] is True
    title_bottom = TOP_H + Image.open(tmp_path / "s_vertical.titulo.png").height // 2
    ass = (tmp_path / "s_vertical.ass").read_text(encoding="utf-8")
    ys = [int(y) for y in re.findall(r"\\pos\(\d+,(\d+)\)", ass)]
    caption_top = min(ys) - int(Style().legenda_tamanho * 2.4)   # legenda ancorada embaixo
    assert ys and caption_top >= title_bottom


@pytest.mark.parametrize("cam_h,modo", [(248, "aproximar"), (360, "tela_cheia")])
def test_reaction_zoom_for_small_and_big_cams(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                              cam_h: int, modo: str) -> None:
    """22/11: só a câmera ≥ 300 px tinha zoom (só o Alanzoka). Agora câmera pequena aproxima na faixa de cima
    e o corte tem até 3 zooms, um em cada pico."""
    from clipper.postprocess import headline, vertical
    from clipper.postprocess.style import Style
    from clipper.postprocess.vertical import Box, RenderPlan, render_plan

    area = Box(0, 100, int(cam_h * 16 / 9) // 2 * 2, cam_h)
    monkeypatch.setattr(vertical, "choose_layout_full",
                        lambda src: ("stack", vertical.fit_aspect(area, area.w / 2, 100 + cam_h / 2, 1080 / 830), area))
    monkeypatch.setattr(vertical, "detect_face", lambda *a, **k: None)
    monkeypatch.setattr(headline, "loud_moments", lambda *a, **k: [3.0, 7.0, 10.0])
    src = _clip(tmp_path / "z.mp4", 12)
    info = render_plan(src, tmp_path / "z_vertical.mp4", RenderPlan(
        credit="@Fulano · Kick", hook="CORINGA NO GTA 6", layout="stack",
        style=Style(gancho_estilo="fixo", aviso_spoiler=False, zoom_reacao=True)))
    assert info["zoom_modo"] == modo and len(info["zooms"]) == 3
    assert (tmp_path / "z_vertical.mp4").exists()


def test_facecam_frame_found_for_small_face(tmp_path: Path) -> None:
    """Streamer longe da câmera (rosto 47 px numa câmera de 480 px, coringa 19/11): acha a moldura inteira."""
    cv2 = pytest.importorskip("cv2")
    import numpy as np

    from clipper.postprocess.vertical import Box, find_overlay

    p = tmp_path / "f.mp4"
    vw = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 5, (1920, 1080))
    rng = np.random.default_rng(1)
    for _ in range(15):
        f = (rng.random((1080, 1920, 3)) * 60).astype(np.uint8)        # jogo mudando a cada quadro
        cv2.rectangle(f, (0, 405), (480, 675), (230, 230, 230), 3)     # moldura parada da câmera
        cv2.rectangle(f, (286, 512), (333, 570), (180, 150, 140), -1)  # "rosto"
        vw.write(f)
    vw.release()
    box = find_overlay(p, Box(286, 512, 47, 58), 1920, 1080)
    assert box is not None and box.w >= 440 and box.h >= 240 and box.x <= 10 and 400 <= box.y <= 415
