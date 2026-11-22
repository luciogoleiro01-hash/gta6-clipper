"""Spec 014 — modo "Mais assistidos do Brasil" (T1401–T1402)."""

from __future__ import annotations

from pathlib import Path

import yaml

from clipper import panel as pn


def _s(platform: str, cid: str, login: str, nome: str, viewers: int) -> dict:
    return {"platform": platform, "channel_id": cid, "login": login, "display_name": nome, "title": "GTA 6",
            "viewers": viewers, "url": f"https://{platform}.example/{login}"}


RANKING = [
    _s("youtube", "UCaaaaaaaaaaaaaaaaaaaaaa", "loudcoringa", "LOUD Coringa", 97783),
    _s("kick", "1", "paulinholokobr", "paulinholokobr", 46390),
    _s("kick", "2", "coringa", "coringa", 39055),          # mesma pessoa do 1º: não ocupa outra vaga
    _s("twitch", "3", "cellbit", "Cellbit", 16332),
    _s("kick", "4", "gabe-peixe", "gabepeixe", 15236),      # login com hífen não passa na validação: pula
    _s("youtube", "UCbbbbbbbbbbbbbbbbbbbbbb", "x", "Bloqueado", 15000),
    _s("kick", "5", "yoda", "yoda", 7868),
]


def _vigia(tmp: Path) -> Path:
    p = tmp / "vigia.yaml"
    pn.write_vigia([
        {"nome": "Paulinho o LOKO", "twitch": ["paulinholokobr"], "permissao_clipar": "verificar"},
        {"nome": "Bloqueado", "youtube": ["UCbbbbbbbbbbbbbbbbbbbbbb"], "permissao_clipar": "nao"},
        {"nome": "Skorpion Gamer", "youtube": ["UCHDV3JN5aqxAy9hwTTVHJow"]},
    ], p)
    return p


def test_top_lives_join_the_list_and_are_chosen(tmp_path: Path) -> None:
    p = _vigia(tmp_path)
    nomes, novos = pn.register_from_ranking(RANKING, 3, p)
    assert nomes == ["LOUD Coringa", "Paulinho o LOKO", "Cellbit"]
    assert novos == ["LOUD Coringa", "Cellbit"]
    lista = {e["nome"]: e for e in pn.read_vigia(p)}
    assert lista["Paulinho o LOKO"]["kick"] == ["paulinholokobr"]          # conta da Kick no cadastro dele
    assert lista["Paulinho o LOKO"]["twitch"] == ["paulinholokobr"]
    assert lista["LOUD Coringa"]["youtube"] == ["UCaaaaaaaaaaaaaaaaaaaaaa"]
    assert lista["LOUD Coringa"]["kick"] == ["coringa"]                    # mesma pessoa, outra plataforma
    assert lista["Cellbit"]["permissao_clipar"] == "verificar" and "mais assistidos" in lista["Cellbit"]["nota"]
    assert "Skorpion Gamer" in lista                                        # ninguém sai da lista


def test_blocked_streamers_are_never_picked(tmp_path: Path) -> None:
    p = _vigia(tmp_path)
    nomes, _ = pn.register_from_ranking(RANKING, 10, p)
    assert "Bloqueado" not in nomes and "gabepeixe" not in nomes
    assert nomes[-1] == "yoda"


def test_running_twice_changes_nothing(tmp_path: Path) -> None:
    p = _vigia(tmp_path)
    pn.register_from_ranking(RANKING, 3, p)
    antes = p.read_text(encoding="utf-8")
    nomes, novos = pn.register_from_ranking(RANKING, 3, p)
    assert novos == [] and p.read_text(encoding="utf-8") == antes
    assert len(yaml.safe_load(antes)["streamers"]) == 5


def test_route_accepts_brasil_mode(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    import shutil

    from fastapi.testclient import TestClient

    from clipper.review.app import create_app

    root = Path(__file__).resolve().parents[2]
    shutil.copy(root / "config" / "marca.yaml", tmp_path / "marca.yaml")
    monkeypatch.setenv("MARCA_ARQUIVO", str(tmp_path / "marca.yaml"))
    monkeypatch.setenv("VIGIA_ARQUIVO", str(_vigia(tmp_path)))
    app = create_app(tmp_path)
    chamado: list[tuple] = []
    monkeypatch.setattr(app.state.controller, "start", lambda *a, **k: chamado.append(a))
    c = TestClient(app)
    assert c.post("/api/painel/ao-vivo/ligar", json={"modo": "brasil", "max_lives": 2}).status_code == 200
    assert chamado and chamado[0][0] == "brasil"


def test_foreign_live_gets_translated_captions(tmp_path: Path) -> None:
    p = _vigia(tmp_path)
    s = {**_s("twitch", "9", "illojuan", "IlloJuan", 103529), "language": "es"}
    nomes, novos = pn.register_from_ranking([s], 1, p)
    assert nomes == ["IlloJuan"]
    assert {e["nome"]: e for e in pn.read_vigia(p)}["IlloJuan"]["idioma"] == "es"


def test_panel_sends_mundo_or_brasil_not_the_ranking_data() -> None:
    """20h10: `S.ranking` já guardava a lista de Lives em alta; o painel mandava a lista no lugar de "mundo"."""
    from clipper.review.app import PANEL

    assert "ranking:S.onde||'mundo'" in PANEL and "ranking:S.ranking" not in PANEL
