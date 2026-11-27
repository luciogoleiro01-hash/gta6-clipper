"""Spec 003 — painel único: rotas do painel, validação e o script da página."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.postprocess.job import write_meta
from clipper.review.app import PANEL, create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def cfg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copy(ROOT / "config" / "vigia.yaml", tmp_path / "vigia.yaml")
    shutil.copy(ROOT / "config" / "marca.yaml", tmp_path / "marca.yaml")
    monkeypatch.setenv("VIGIA_ARQUIVO", str(tmp_path / "vigia.yaml"))
    monkeypatch.setenv("MARCA_ARQUIVO", str(tmp_path / "marca.yaml"))
    return tmp_path


def test_root_serves_panel_and_simple_review_still_exists(tmp_path: Path, cfg: Path) -> None:
    c = TestClient(create_app(tmp_path))
    assert 'id="nav"' in c.get("/").text
    assert c.get("/revisao-simples").status_code == 200


def test_status_counts_clips_and_is_off_by_default(tmp_path: Path, cfg: Path) -> None:
    import time

    d = tmp_path / "clipes" / "2026-11-18"
    d.mkdir(parents=True)
    for name, extra in (("a", {"estado": "pronto"}), ("b", {"estado": "renderizando"}),
                        ("c", {"estado": "pronto", "decisao": "aprovado", "decidido_ms": int(time.time() * 1000)})):
        mp4 = d / f"{name}.mp4"
        mp4.write_bytes(b"x")
        write_meta(mp4, {"arquivo": str(mp4), "streamer": "X", **extra})
    st = TestClient(create_app(tmp_path)).get("/api/painel/status").json()
    assert st["ligado"] is False
    assert st["clipes"] == {"prontos": 1, "gerando": 1, "aprovados_hoje": 1, "para_postar": 1, "total": 3}


def test_live_start_validates_input(tmp_path: Path, cfg: Path) -> None:
    c = TestClient(create_app(tmp_path))
    assert c.post("/api/painel/ao-vivo/ligar", json={"modo": "outro"}).status_code == 422
    assert c.post("/api/painel/ao-vivo/ligar", json={"modo": "links", "links": ["  "]}).status_code == 422
    assert c.post("/api/painel/ao-vivo/ligar", json={"modo": "vigia", "limiar": 2}).status_code == 422
    assert c.post("/api/painel/ao-vivo/desligar").status_code == 409
    assert c.post("/api/painel/ao-vivo/cortar", json={"indice": 1}).status_code == 409
    assert c.post("/api/painel/ao-vivo/limiar", json={"limiar": 0.6}).status_code == 409   # desligado
    assert c.post("/api/painel/ao-vivo/limiar", json={"limiar": 3}).status_code == 422


def test_vigia_roundtrip_and_validation(tmp_path: Path, cfg: Path) -> None:
    c = TestClient(create_app(tmp_path))
    lista = c.get("/api/painel/vigia").json()
    assert any(s["nome"] == "Paulinho o LOKO" for s in lista)
    nova = lista + [{"nome": "Teste", "twitch": ["teste_br"]}]
    assert c.put("/api/painel/vigia", json=nova).status_code == 200
    assert c.get("/api/painel/vigia").json()[-1]["nome"] == "Teste"
    assert "Lista de vigia" in (cfg / "vigia.yaml").read_text(encoding="utf-8")
    ruim = lista + [{"nome": "Sem canal"}]
    assert c.put("/api/painel/vigia", json=ruim).status_code == 422
    yt_ruim = lista + [{"nome": "YT", "youtube": ["@handle"]}]
    assert "UC" in c.put("/api/painel/vigia", json=yt_ruim).json()["detail"]
    dup = lista + [dict(lista[0])]
    assert c.put("/api/painel/vigia", json=dup).status_code == 422
    assert len(c.get("/api/painel/vigia").json()) == len(lista) + 1  # nada gravado nos erros


def test_marca_update_keeps_comments_and_rejects_bad_values(tmp_path: Path, cfg: Path) -> None:
    c = TestClient(create_app(tmp_path))
    before = (cfg / "marca.yaml").read_text(encoding="utf-8")
    comments = [ln for ln in before.splitlines() if ln.lstrip().startswith("#")]
    r = c.put("/api/painel/marca", json={"duracao_max": 50, "legenda": False, "marca_dagua": "@outro_teste"})
    assert r.status_code == 200
    v = c.get("/api/painel/marca").json()["valores"]
    assert v["duracao_max"] == 50 and v["legenda"] is False and v["marca_dagua"] == "@outro_teste"
    after = (cfg / "marca.yaml").read_text(encoding="utf-8")
    assert [ln for ln in after.splitlines() if ln.lstrip().startswith("#")] == comments
    assert c.put("/api/painel/marca", json={"versoes": "todas"}).status_code == 422


def test_sistema_never_returns_secret_values(tmp_path: Path, cfg: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("YOUTUBE_API_KEY", "segredo-nao-mostrar")
    r = TestClient(create_app(tmp_path)).get("/api/painel/sistema")
    assert r.status_code == 200
    assert r.json()["chaves"]["YOUTUBE_API_KEY"] is True
    assert "segredo-nao-mostrar" not in r.text


def test_panel_never_offers_publishing() -> None:
    """Art. II: o painel aprova e baixa; não posta em rede social."""
    low = PANEL.lower()
    assert "/publicar" not in low and "upload-post" not in low


def _js() -> str:
    return re.search(r"<script>(.*)</script>", PANEL, re.S).group(1)  # type: ignore[union-attr]


def test_panel_script_is_valid_javascript(tmp_path: Path) -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    js = tmp_path / "panel.js"
    js.write_text(_js(), encoding="utf-8")
    r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_choose_streamers_validation(tmp_path: Path, cfg: Path) -> None:
    c = TestClient(create_app(tmp_path))
    assert c.post("/api/painel/ao-vivo/escolher", json={"nomes": ["Ninguém"]}).status_code == 422
    assert c.post("/api/painel/ao-vivo/escolher", json={"nomes": ["Paulinho o LOKO"]}).status_code == 409  # desligado
    r = c.post("/api/painel/ao-vivo/ligar", json={"modo": "vigia", "escolhidos": ["Fulano Inventado"]})
    assert r.status_code == 422
    assert c.post("/api/painel/ao-vivo/ligar", json={"modo": "vigia", "max_lives": 9}).status_code == 422


def test_session_choice_filters_targets(tmp_path: Path) -> None:
    from clipper.discovery.watchlist import ChannelStatus, WatchEntry
    from clipper.live import LiveSession

    entries = [WatchEntry(nome=n, twitch=[n.lower()]) for n in ("A", "B", "C")]
    s = LiveSession(tmp_path, 2, entries=entries, render=False, auto=False, echo=lambda *_: None)
    for ch, v in (("a", 900), ("b", 500), ("c", 100)):
        s._status[("twitch", ch)] = ChannelStatus("twitch", ch, "live", True, viewers=v, url=f"https://twitch.tv/{ch}")
    started: list[str] = []
    s._start = lambda t: started.append(t.key)  # type: ignore[assignment]
    s._apply_wanted()
    assert started[:2] == ["twitch:a", "twitch:b"]          # automático: os mais assistidos
    started.clear()
    s.chosen = {"C"}
    s._apply_wanted(immediate=True)
    assert started == ["twitch:c"]                          # escolha do operador
    snap = s.snapshot()
    assert {x["nome"] for x in snap["na_lista"]} == {"A", "B", "C"} and snap["escolha"] == ["C"]
    assert snap["fora_do_ar"] == []


def test_snapshot_lists_who_is_off(tmp_path: Path) -> None:
    from clipper.discovery.watchlist import ChannelStatus, WatchEntry
    from clipper.live import LiveSession

    entries = [WatchEntry(nome=n, twitch=[n.lower()]) for n in ("A", "B", "C", "D")]
    s = LiveSession(tmp_path, 3, entries=entries, render=False, auto=False, echo=lambda *_: None)
    s._status[("twitch", "a")] = ChannelStatus("twitch", "a", "live", True, viewers=9, url="https://twitch.tv/a")
    s._status[("twitch", "b")] = ChannelStatus("twitch", "b", "live", False, viewers=9, url="https://twitch.tv/b")
    s._status[("twitch", "c")] = ChannelStatus("twitch", "c", "offline", False)
    fora = {f["nome"]: f["motivo"] for f in s.snapshot()["fora_do_ar"]}
    assert fora == {"B": "ao vivo, mas fora de GTA VI", "C": "fora do ar", "D": "ainda não conferido"}


def test_panel_has_recursos_legend_and_clip_tools() -> None:
    """Spec 016/T1604: aba Recursos (Opus × Clipper) e busca/filtros/favoritos na grade de Clipes."""
    from clipper.review.app import PANEL

    assert 'data-p="recursos"' in PANEL and "const RECURSOS=" in PANEL
    for k in ("busca-cl", "favoritar(", "irClipe(", "data-tema", "trocarTema()"):
        assert k in PANEL
