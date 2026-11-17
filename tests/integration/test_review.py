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
    assert "Aprovar clipes" in c.get("/").text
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
