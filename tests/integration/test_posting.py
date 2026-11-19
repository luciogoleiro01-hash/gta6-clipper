"""Postagem assistida: só corte aprovado, textos válidos por rede, nada publicado pelo clipador (Art. II)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import posting
from clipper.postprocess.job import read_meta, write_meta
from clipper.review.app import create_app

DESC = ("Cross jogando GTA 6 ao vivo.\nCréditos: Cross (YouTube) — live completa: https://y/x\n"
        "#GTA6 #GTAVI #Cross #shorts")


def _clip(data: Path, aprovado: bool = True) -> str:
    d = data / "clipes" / "2026-11-18"
    d.mkdir(parents=True, exist_ok=True)
    mp4 = d / "Cross_YouTube_063000_auto.mp4"
    mp4.write_bytes(b"x")
    final = data / "aprovados" / "2026-11-18" / "Cross - T1.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(b"v")
    m = {"arquivo": str(mp4), "estado": "pronto", "streamer": "Cross (YouTube)", "titulos": ["T1"], "descricao": DESC}
    if aprovado:
        m.update({"decisao": "aprovado", "titulo": "Cross NÃO ACREDITOU <no> GTA 6", "aprovados": [str(final)],
                  "decidido_ms": 1})
    write_meta(mp4, m)
    return "2026-11-18/Cross_YouTube_063000_auto"


def test_default_texts_keep_credit_and_fit_limits() -> None:
    t = posting.default_texts({"titulo": "x" * 150, "descricao": DESC})
    assert len(t["youtube"]["titulo"]) == 100
    assert "Créditos: Cross" in t["youtube"]["descricao"]
    tk = t["tiktok"]["legenda"]
    assert "Créditos: Cross" in tk and "#GTA6" in tk and "#shorts" not in tk.lower()
    sem_shorts = posting.default_texts({"titulo": "A", "descricao": "Créditos: X\n#GTA6"})
    assert sem_shorts["youtube"]["descricao"].endswith("#Shorts")


def test_validation_of_texts_and_links() -> None:
    with pytest.raises(ValueError):
        posting.validate_texts("youtube", {"titulo": "a" * 101})
    with pytest.raises(ValueError):
        posting.validate_texts("youtube", {"titulo": "a <b>"})
    with pytest.raises(ValueError):
        posting.validate_texts("tiktok", {"legenda": " "})
    with pytest.raises(ValueError):
        posting.validate_texts("instagram", {})
    assert posting.validate_link("youtube", "https://youtube.com/shorts/abc") == "https://youtube.com/shorts/abc"
    assert posting.validate_link("tiktok", "https://vm.tiktok.com/ZM1/")
    with pytest.raises(ValueError):
        posting.validate_link("tiktok", "https://evil.example/tiktok.com")
    assert posting.validate_link("youtube", "") == ""


def test_only_approved_clips_can_be_prepared(tmp_path: Path) -> None:
    cid = _clip(tmp_path, aprovado=False)
    c = TestClient(create_app(tmp_path))
    assert c.post(f"/api/clips/{cid}/preparar-postagem", json={"rede": "youtube"}).status_code == 409
    assert c.post(f"/api/clips/{cid}/postado", json={"rede": "youtube"}).status_code == 409
    assert c.get("/api/aprovados").json() == []


def test_prepare_saves_edits_and_returns_official_upload_page(tmp_path: Path) -> None:
    cid = _clip(tmp_path)
    c = TestClient(create_app(tmp_path))
    lista = c.get("/api/aprovados").json()
    assert len(lista) == 1 and lista[0]["arquivo_existe"]
    assert "<" not in lista[0]["textos"]["youtube"]["titulo"]
    r = c.post(f"/api/clips/{cid}/preparar-postagem",
               json={"rede": "tiktok", "textos": {"legenda": "Minha legenda #GTA6"}, "mostrar_arquivo": False})
    assert r.status_code == 200
    assert r.json()["url"].startswith("https://www.tiktok.com/")
    assert c.get("/api/aprovados").json()[0]["textos"]["tiktok"]["legenda"] == "Minha legenda #GTA6"
    bad = c.post(f"/api/clips/{cid}/preparar-postagem", json={"rede": "youtube", "textos": {"titulo": ""}})
    assert bad.status_code == 422
    assert c.post(f"/api/clips/{cid}/preparar-postagem", json={"rede": "kwai"}).status_code == 422


def test_mark_posted_and_undo(tmp_path: Path) -> None:
    cid = _clip(tmp_path)
    c = TestClient(create_app(tmp_path))
    assert c.post(f"/api/clips/{cid}/postado", json={"rede": "youtube", "link": "https://x.com/a"}).status_code == 422
    r = c.post(f"/api/clips/{cid}/postado", json={"rede": "youtube", "link": "https://youtube.com/shorts/abc"})
    assert r.status_code == 200
    assert c.get("/api/painel/status").json()["clipes"]["para_postar"] == 1
    c.post(f"/api/clips/{cid}/postado", json={"rede": "tiktok"})
    assert c.get("/api/painel/status").json()["clipes"]["para_postar"] == 0
    assert c.get("/api/aprovados").json()[0]["postagens"]["youtube"]["link"].endswith("/abc")
    c.post(f"/api/clips/{cid}/postado", json={"rede": "tiktok", "desfazer": True})
    meta = read_meta(tmp_path / "clipes" / f"{cid}.mp4")
    assert set(meta["postagens"]) == {"youtube"}


def test_posting_module_never_calls_network_apis() -> None:
    """Art. II: a postagem assistida não envia nada para as redes; só abre a página oficial."""
    src = Path(posting.__file__).read_text(encoding="utf-8")
    for proibido in ("requests", "httpx", "urllib.request", "upload-post", "googleapiclient"):
        assert proibido not in src


def test_postar_page_survives_cover_time_in_meta(tmp_path: Path) -> None:
    """make_covers grava "tempo_s" (número) junto das capas; a página Postar dava erro 500."""
    cid = _clip(tmp_path)
    mp4 = tmp_path / "clipes" / f"{cid}.mp4"
    capa = mp4.with_name("capa.jpg")
    capa.write_bytes(b"j")
    m = read_meta(mp4)
    m["capas"] = {"youtube": str(capa), "tiktok": str(capa), "tempo_s": 18.21}
    write_meta(mp4, m)
    c = TestClient(create_app(tmp_path))
    r = c.get("/api/aprovados")
    assert r.status_code == 200 and r.json()[0]["capas"] == {"youtube": True, "tiktok": True}
