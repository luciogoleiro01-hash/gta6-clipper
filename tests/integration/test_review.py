"""US4/US5 — página de aprovação: só aprova clipe pronto, uma vez, e nunca fora da pasta de clipes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from clipper.postprocess.job import read_meta, write_meta
from clipper.review.app import create_app


def _make(data: Path, name: str, estado: str = "pronto") -> Path:
    d = data / "clipes" / "2026-11-18"
    d.mkdir(parents=True, exist_ok=True)
    mp4 = d / f"{name}.mp4"
    mp4.write_bytes(b"original")
    vert = d / f"{name}_vertical.mp4"
    vert.write_bytes(b"vertical")
    write_meta(mp4, {"arquivo": str(mp4), "estado": estado, "vertical": str(vert), "streamer": "Cross (YouTube)",
                     "gatilho": "auto", "nota": 0.8, "inicio_ms": 1, "titulos": ["T1", "T2", "T3"],
                     "descricao": "Créditos: Cross — live completa: https://y/x\n#GTA6"})
    return mp4


def test_list_approve_once_and_files(tmp_path: Path) -> None:
    mp4 = _make(tmp_path, "Cross_YouTube_063000_auto")
    c = TestClient(create_app(tmp_path))
    assert "GTA6 <span>Clipper</span>" in c.get("/").text
    clips = c.get("/api/clips").json()
    assert [x["id"] for x in clips] == ["2026-11-18/Cross_YouTube_063000_auto"]
    assert c.get(f"/media/{clips[0]['id']}?tipo=vertical").content == b"vertical"

    r = c.post(f"/api/clips/{clips[0]['id']}/aprovar", json={"titulo": "Cross surtou no GTA 6"})
    assert r.status_code == 200
    out = Path(r.json()["arquivo"])
    assert out.read_bytes() == b"vertical"
    postar = out.with_suffix(".postar.txt").read_text(encoding="utf-8")
    assert postar.startswith("Cross surtou no GTA 6") and "https://y/x" in postar
    assert read_meta(mp4)["decisao"] == "aprovado"
    assert c.post(f"/api/clips/{clips[0]['id']}/aprovar", json={"titulo": "de novo"}).status_code == 409
    assert c.get("/api/clips").json() == []  # some da lista de pendentes


def test_cannot_approve_before_render_and_can_reject(tmp_path: Path) -> None:
    _make(tmp_path, "a", estado="renderizando")
    c = TestClient(create_app(tmp_path))
    assert c.post("/api/clips/2026-11-18/a/aprovar", json={"titulo": "x"}).status_code == 409
    assert c.post("/api/clips/2026-11-18/a/descartar").status_code == 200
    assert not (tmp_path / "aprovados").exists()


def test_path_traversal_blocked(tmp_path: Path) -> None:
    _make(tmp_path, "a")
    (tmp_path / "segredo.mp4").write_bytes(b"x")
    c = TestClient(create_app(tmp_path))
    assert c.get("/media/../segredo").status_code == 404
    assert c.post("/api/clips/../segredo/descartar").status_code == 404


def test_caption_edit_endpoint(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import clipper.review.app as review

    called = {}
    monkeypatch.setattr(review, "apply_caption_edits", lambda mp4, linhas: called.update(mp4=mp4, linhas=linhas))
    mp4 = _make(tmp_path, "a")
    c = TestClient(create_app(tmp_path))
    r = c.post("/api/clips/2026-11-18/a/legenda", json={"linhas": ["olha isso", "", " não acredito "]})
    assert r.status_code == 202 and r.json()["linhas"] == 2
    import time
    for _ in range(50):
        if called:
            break
        time.sleep(0.02)
    assert called["linhas"] == ["olha isso", "não acredito"] and called["mp4"] == mp4
    assert read_meta(mp4)["estado"] == "renderizando"
    # enquanto refaz, não dá para editar de novo nem aprovar
    assert c.post("/api/clips/2026-11-18/a/legenda", json={"linhas": ["x"]}).status_code == 409
    assert c.post("/api/clips/2026-11-18/a/aprovar", json={"titulo": "x"}).status_code == 409


def test_page_script_is_valid_javascript(tmp_path: Path) -> None:
    """Regressão: um '\\n' mal escapado quebrou o script e a página ficou vazia."""
    import re
    import shutil
    import subprocess

    import pytest

    from clipper.review.app import PAGE

    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    js = tmp_path / "page.js"
    js.write_text(re.search(r"<script>(.*)</script>", PAGE, re.S).group(1), encoding="utf-8")  # type: ignore[union-attr]
    r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_edit_endpoint_validates_and_runs_in_background(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import time

    import clipper.review.app as review

    called: dict = {}
    monkeypatch.setattr(review, "apply_edits", lambda mp4, edits: called.update(mp4=mp4, edits=edits))
    mp4 = _make(tmp_path, "a")
    m = read_meta(mp4)
    m.update({"plano": {"inicio": 2.0, "fim": 30.0, "gancho": "X", "layout": "auto"}, "duracao_original_s": 35.0})
    write_meta(mp4, m)
    c = TestClient(create_app(tmp_path))
    url = "/api/clips/2026-11-18/a/editar"
    assert c.post(url, json={}).status_code == 422
    assert c.post(url, json={"layout": "diagonal"}).status_code == 422
    assert c.post(url, json={"inicio": 29.5}).status_code == 422          # fim 30 - início 29,5 < 1 s
    r = c.post(url, json={"inicio": 5, "gancho": "  ELE SURTOU  ", "linhas": ["a", "", "b"], "emojis": False})
    assert r.status_code == 202 and r.json()["mudou"] == ["emojis", "gancho", "inicio", "linhas"]
    for _ in range(50):
        if called:
            break
        time.sleep(0.02)
    assert called["edits"] == {"inicio": 5.0, "gancho": "ELE SURTOU", "linhas": ["a", "b"], "emojis": False}
    assert c.post(url, json={"gancho": "y"}).status_code == 409             # já está refazendo


def test_failed_edit_does_not_leave_card_stuck(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import clipper.review.app as review

    def boom(mp4, edits):  # type: ignore[no-untyped-def]
        raise RuntimeError("ffmpeg sumiu")

    monkeypatch.setattr(review, "apply_edits", boom)
    mp4 = _make(tmp_path, "a")
    review._run_edit(mp4, {"gancho": "x"})
    m = read_meta(mp4)
    assert m["estado"] == "erro" and "ffmpeg sumiu" in m["erro"]


def test_pending_sorted_by_viral_score(tmp_path: Path) -> None:
    for name, nota in (("baixa", 30), ("alta", 90), ("media", 60)):
        mp4 = _make(tmp_path, name)
        m = read_meta(mp4)
        m["nota_viral"] = nota
        write_meta(mp4, m)
    _make(tmp_path, "fazendo", estado="renderizando")
    ids = [c["id"].split("/")[-1] for c in TestClient(create_app(tmp_path)).get("/api/clips").json()]
    assert ids == ["alta", "media", "baixa", "fazendo"]


def test_approve_chosen_version_or_both(tmp_path: Path) -> None:
    from clipper.postprocess.job import variant_path

    mp4 = _make(tmp_path, "v")
    variant_path(mp4, "blur").write_bytes(b"desfocado")
    m = read_meta(mp4)
    m["versoes"] = [{"nome": "principal", "layout": "stack", "rotulo": "Câmera em cima", "arquivo": m["vertical"]},
                    {"nome": "blur", "layout": "blur", "rotulo": "Fundo desfocado", "arquivo": "x"}]
    write_meta(mp4, m)
    c = TestClient(create_app(tmp_path))
    assert c.get("/media/2026-11-18/v?tipo=blur").content == b"desfocado"
    assert c.post("/api/clips/2026-11-18/v/aprovar", json={"titulo": "t", "versao": "diagonal"}).status_code == 409
    r = c.post("/api/clips/2026-11-18/v/aprovar", json={"titulo": "Gaules surtou", "versao": "ambas"})
    assert r.status_code == 200
    files = sorted(p.name for p in (tmp_path / "aprovados").rglob("*.mp4"))
    assert files == ["v - Gaules surtou desfocado.mp4", "v - Gaules surtou.mp4"]
    assert len(read_meta(mp4)["aprovados"]) == 2


def test_old_clip_without_versions_still_approves_main(tmp_path: Path) -> None:
    _make(tmp_path, "old")
    c = TestClient(create_app(tmp_path))
    assert c.post("/api/clips/2026-11-18/old/aprovar", json={"titulo": "x", "versao": "blur"}).status_code == 409
    assert c.post("/api/clips/2026-11-18/old/aprovar", json={"titulo": "x"}).status_code == 200


def test_edit_endpoint_timed_blocks_validation(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import time

    import clipper.review.app as review

    called: dict = {}
    monkeypatch.setattr(review, "apply_edits", lambda mp4, edits: called.update(edits=edits))
    mp4 = _make(tmp_path, "b")
    m = read_meta(mp4)
    m["plano"] = {"inicio": 0.0, "fim": 30.0}
    write_meta(mp4, m)
    c = TestClient(create_app(tmp_path))
    url = "/api/clips/2026-11-18/b/editar"
    assert c.post(url, json={"blocos": [[5, 4, "ao contrário"]]}).status_code == 422
    assert c.post(url, json={"blocos": [[1, 2, "oi"], [3, 4, "  "]]}).status_code == 202
    for _ in range(50):
        if called:
            break
        time.sleep(0.02)
    assert called["edits"] == {"blocos": [[1.0, 2.0, "oi"]]}


def test_reject_deletes_videos_but_keeps_the_note(tmp_path: Path) -> None:
    """Spec 011/T1107: descartar libera o disco; só o .json fica (serve para calibrar o detector)."""
    mp4 = _make(tmp_path, "a")
    d = mp4.parent
    extras = ["a.thumb.jpg", "a_vertical.mp4", "a_vertical.ass", "a_vertical.capa_vertical.jpg",
              "a_vertical.titulo.png", "a_camera.mp4"]
    for n in extras:
        (d / n).write_bytes(b"x" * 1000)
    vizinho = _make(tmp_path, "ab")          # outro corte com nome parecido não pode sumir
    c = TestClient(create_app(tmp_path))
    r = c.post("/api/clips/2026-11-18/a/descartar")
    assert r.status_code == 200 and r.json()["liberado_mb"] >= 0
    assert not mp4.exists() and not any((d / n).exists() for n in extras)
    m = read_meta(mp4)
    assert m["decisao"] == "descartado" and m["arquivos_apagados"] is True
    assert vizinho.exists()
    assert [x["id"] for x in c.get("/api/clips").json()] == ["2026-11-18/ab"]
    assert c.post("/api/clips/2026-11-18/a/descartar").status_code == 404   # já foi


def test_free_space_purges_old_rejections(tmp_path: Path) -> None:
    old = _make(tmp_path, "velho")
    m = read_meta(old)
    m.update({"decisao": "descartado"})
    write_meta(old, m)
    (old.parent / "velho_vertical.mp4").write_bytes(b"x" * 300_000)
    keep = _make(tmp_path, "novo")
    c = TestClient(create_app(tmp_path))
    st = c.get("/api/painel/espaco").json()
    assert st["descartados"] == 1 and st["descartados_mb"] > 0
    r = c.post("/api/painel/espaco/liberar").json()
    assert r["apagados"] == 1
    assert not old.exists() and keep.exists()
    assert c.get("/api/painel/espaco").json()["descartados"] == 0


def test_remove_from_post_queue_deletes_everything(tmp_path: Path) -> None:
    """Spec 014/T1405: o operador desiste de postar um aprovado; some de Postar e libera o disco."""
    mp4 = _make(tmp_path, "a")
    c = TestClient(create_app(tmp_path))
    r = c.post("/api/clips/2026-11-18/a/aprovar", json={"titulo": "Titulo"})
    assert r.status_code == 200
    video = Path(r.json()["arquivo"])
    assert video.exists() and [x["id"] for x in c.get("/api/aprovados").json()] == ["2026-11-18/a"]
    assert c.post("/api/clips/2026-11-18/b/remover").status_code == 404
    r = c.post("/api/clips/2026-11-18/a/remover")
    assert r.status_code == 200
    assert not video.exists() and not video.with_name(video.stem + ".postar.txt").exists() and not mp4.exists()
    assert c.get("/api/aprovados").json() == []
    m = read_meta(mp4)
    assert m["decisao"] == "descartado" and m["removido_de_postar"] is True
