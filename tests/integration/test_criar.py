"""Spec 011 — tela Criar: estilos de legenda, receitas e prévias reais (T1101–T1104)."""

from __future__ import annotations

import shutil
from dataclasses import fields, replace
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from clipper import panel as pn
from clipper.postprocess.captions import W_, caption_events
from clipper.postprocess.job import write_meta
from clipper.postprocess.style import GANCHO_ESTILOS, LEGENDA_ESTILOS, Style, load_style, parse_style
from clipper.review import previews
from clipper.review.app import PANEL, create_app

ROOT = Path(__file__).resolve().parents[2]
WORDS = [W_(0.0, 0.3, "olha"), W_(0.3, 0.6, "a"), W_(0.6, 1.0, "polícia!")]


@pytest.fixture()
def cfg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copy(ROOT / "config" / "vigia.yaml", tmp_path / "vigia.yaml")
    shutil.copy(ROOT / "config" / "marca.yaml", tmp_path / "marca.yaml")
    monkeypatch.setenv("VIGIA_ARQUIVO", str(tmp_path / "vigia.yaml"))
    monkeypatch.setenv("MARCA_ARQUIVO", str(tmp_path / "marca.yaml"))
    monkeypatch.setenv("RECEITAS_ARQUIVO", str(tmp_path / "receitas.yaml"))
    return tmp_path


# ---------- T1101: estilos de legenda ----------
def test_every_caption_preset_is_a_valid_style() -> None:
    known = {f.name for f in fields(Style)}
    for eid, info in LEGENDA_ESTILOS.items():
        assert info["nome"] and info["desc"], eid
        assert set(info["valores"]) <= known, eid
        st = parse_style({**info["valores"], "legenda_estilo": eid})
        assert not st.avisos, (eid, st.avisos)
    assert {"fixo", "titulo", "caixa"} <= set(GANCHO_ESTILOS)


def test_lowercase_style_keeps_case_and_default_is_upper() -> None:
    up = " ".join(e.text for e in caption_events(WORDS, Style()))
    assert "POLÍCIA" in up
    low = " ".join(e.text for e in caption_events(WORDS, replace(Style(), legenda_maiusculas=False)))
    assert "polícia" in low and "POLÍCIA" not in low


def test_marker_paints_only_the_spoken_word() -> None:
    plain = caption_events(WORDS, Style())
    assert all("\\3c" not in e.text for e in plain)
    st = replace(Style(), legenda_marcador=True, legenda_cor_marcador="#7C3AED")
    ev = caption_events(WORDS, st)
    assert ev and all(e.text.count("\\3c") == 1 for e in ev)   # uma palavra ativa por evento


def test_marca_has_the_new_caption_keys() -> None:
    st = load_style(ROOT / "config" / "marca.yaml")
    assert st.legenda_estilo in LEGENDA_ESTILOS
    assert not st.avisos


# ---------- T1102: receitas ----------
def test_recipes_apply_save_and_delete(cfg: Path) -> None:
    nomes = [r["nome"] for r in pn.read_receitas()]
    assert "Legenda grande" in nomes and all(r["pronta"] for r in pn.read_receitas())

    pn.apply_receita("Legenda grande")
    st = load_style(cfg / "marca.yaml")
    assert st.legenda_estilo == "palavra" and st.legenda_palavras_por_bloco == 1 and st.gancho_estilo == "titulo"
    assert not st.avisos

    with pytest.raises(ValueError):
        pn.save_receita("Legenda grande")          # nome de pronta
    with pytest.raises(ValueError):
        pn.save_receita("   ")
    with pytest.raises(ValueError):
        pn.apply_receita("não existe")

    lista = pn.save_receita("Minha", "teste")
    minha = next(r for r in lista if r["nome"] == "Minha")
    assert minha["pronta"] is False and minha["valores"]["legenda_estilo"] == "palavra"
    salvo = yaml.safe_load((cfg / "receitas.yaml").read_text(encoding="utf-8"))
    assert [r["nome"] for r in salvo["receitas"]] == ["Minha"] and "pronta" not in salvo["receitas"][0]

    assert "Minha" not in [r["nome"] for r in pn.delete_receita("Minha")]
    assert "Legenda grande" in [r["nome"] for r in pn.delete_receita("Legenda grande")]   # pronta não some


def test_recipe_routes(tmp_path: Path, cfg: Path) -> None:
    c = TestClient(create_app(tmp_path))
    assert any(r["nome"] == "Estilo KaBuM" for r in c.get("/api/painel/receitas").json())
    assert c.post("/api/painel/receitas/aplicar", json={"nome": "Estilo KaBuM"}).status_code == 200
    assert load_style(cfg / "marca.yaml").legenda is False
    assert c.post("/api/painel/receitas/aplicar", json={"nome": "nada"}).status_code == 422
    r = c.post("/api/painel/receitas", json={"nome": "Sem legenda"})
    assert r.status_code == 200 and any(x["nome"] == "Sem legenda" for x in r.json())
    assert c.post("/api/painel/receitas", json={"nome": ""}).status_code == 422
    assert all(x["nome"] != "Sem legenda" for x in c.delete("/api/painel/receitas/Sem legenda").json())


# ---------- T1103: prévias ----------
def _clip_with_words(tmp_path: Path) -> Path:
    d = tmp_path / "clipes" / "2026-11-22"
    d.mkdir(parents=True)
    mp4 = d / "x.mp4"
    mp4.write_bytes(b"x")
    words = [[i * 0.4, i * 0.4 + 0.3, f"p{i}"] for i in range(20)]
    write_meta(mp4, {"arquivo": str(mp4), "streamer": "X", "palavras": words})
    return mp4


def test_previews_without_clip_explain_why(tmp_path: Path, cfg: Path) -> None:
    st = previews.status(tmp_path)
    assert "corte" in st["motivo"]
    assert [e["id"] for e in st["legenda"]] == list(LEGENDA_ESTILOS)
    assert all(e["pronta"] is False for e in st["legenda"] + st["gancho"])
    c = TestClient(create_app(tmp_path))
    assert c.get("/api/painel/previas/legenda/amarelo").status_code == 404
    assert c.get("/api/painel/previas/legenda/nada").status_code == 404


def test_preview_key_follows_style_and_brand(tmp_path: Path, cfg: Path) -> None:
    mp4 = _clip_with_words(tmp_path)
    amostra = previews.sample_clip(tmp_path)
    assert amostra and amostra[0] == mp4
    a, why = previews.preview_path(tmp_path, "legenda", "amarelo")
    b, _ = previews.preview_path(tmp_path, "legenda", "marcador")
    assert not why and a != b and a.parent == tmp_path / "previas"
    pn.update_marca({"legenda_fonte": "Arial"})   # fora do estilo
    a2, _ = previews.preview_path(tmp_path, "legenda", "amarelo")
    assert a2 != a                                   # mudou a marca → prévia nova


def test_preview_style_is_short_and_safe() -> None:
    st = previews._style_for("legenda", "marcador", Style())
    assert st.legenda and st.legenda_marcador and not st.gancho
    assert not (st.aviso_spoiler or st.zoom_reacao or st.emojis or st.chat)
    g = previews._style_for("gancho", "caixa", Style())
    assert g.gancho and g.gancho_estilo == "caixa" and not g.legenda


def test_preview_route_425_while_generating(tmp_path: Path, cfg: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clip_with_words(tmp_path)
    monkeypatch.setattr(previews, "generate_all_background", lambda d: None)
    c = TestClient(create_app(tmp_path))
    st = c.get("/api/painel/previas").json()
    assert st["motivo"] == "" and len(st["gancho"]) == len(GANCHO_ESTILOS)
    assert c.get("/api/painel/previas/gancho/caixa").status_code == 425
    p, _ = previews.preview_path(tmp_path, "gancho", "caixa")
    p.parent.mkdir(parents=True)
    p.write_bytes(b"mp4")
    assert c.get("/api/painel/previas/gancho/caixa").status_code == 200


# ---------- T1104: tela Criar ----------
def test_panel_has_criar_page() -> None:
    html = PANEL
    assert 'data-p="criar"' in html
    for rota in ("/api/painel/receitas", "/api/painel/previas"):
        assert rota in html
