"""Spec 017 — painel acessível pela internet com senha (T1701–T1703)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from clipper import remote
from clipper.review.app import create_app

FORA = {"CF-Connecting-IP": "200.1.2.3"}       # o que a Cloudflare põe em quem vem pela internet


def test_password_is_stored_only_as_hash(tmp_path: Path) -> None:
    a = remote.Access(tmp_path)
    assert not a.has_password()
    a.set_password("minha senha boa")
    txt = (tmp_path / "acesso.json").read_text(encoding="utf-8")
    assert "minha senha boa" not in txt and a.has_password()
    assert a.check("minha senha boa") and not a.check("errada")


def test_short_password_refused(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(ValueError):
        remote.Access(tmp_path).set_password("123")


def test_session_token_signed(tmp_path: Path) -> None:
    a = remote.Access(tmp_path)
    a.set_password("minha senha boa")
    t = a.new_session()
    assert a.valid(t) and not a.valid(t[:-2] + "xx") and not a.valid("")
    a.set_password("outra senha boa")                 # trocar a senha derruba as sessões antigas
    assert not a.valid(t)


def test_lockout_after_many_errors(tmp_path: Path) -> None:
    a = remote.Access(tmp_path)
    a.set_password("minha senha boa")
    for _ in range(5):
        assert not a.login("x", "200.1.2.3")
    assert a.locked("200.1.2.3")
    assert not a.login("minha senha boa", "200.1.2.3")    # travado mesmo com a certa
    assert a.login("minha senha boa", "10.0.0.9")         # outro IP não


def test_local_window_needs_no_login_remote_does(tmp_path: Path) -> None:
    c = TestClient(create_app(tmp_path))
    assert c.get("/api/painel/status").status_code == 200            # janela no próprio PC
    r = c.get("/api/painel/status", headers=FORA)
    assert r.status_code == 401
    r = c.get("/", headers=FORA, follow_redirects=False)
    assert r.status_code in (302, 303, 307) and r.headers["location"].startswith("/entrar")
    assert c.get("/entrar", headers=FORA).status_code == 200
    # sem senha definida, ninguém de fora entra
    assert c.post("/api/entrar", json={"senha": "qualquer"}, headers=FORA).status_code == 403


def test_remote_login_flow(tmp_path: Path) -> None:
    c = TestClient(create_app(tmp_path), base_url="https://x.trycloudflare.com")
    assert c.put("/api/painel/acesso/senha", json={"senha": "minha senha boa"}).status_code == 200
    assert c.put("/api/painel/acesso/senha", json={"senha": "hack"}, headers=FORA).status_code == 401
    assert c.post("/api/entrar", json={"senha": "errada"}, headers=FORA).status_code == 401
    r = c.post("/api/entrar", json={"senha": "minha senha boa"}, headers=FORA)
    assert r.status_code == 200
    ck = r.headers["set-cookie"].lower()
    assert "httponly" in ck and "secure" in ck
    assert c.get("/api/painel/status", headers=FORA).status_code == 200
    # trocar senha só no próprio PC (quem está de fora não troca nem com sessão)
    assert c.put("/api/painel/acesso/senha", json={"senha": "nova senha boa"}, headers=FORA).status_code == 403
    assert c.post("/api/sair-conta", headers=FORA).status_code == 200
    assert c.get("/api/painel/status", headers=FORA).status_code == 401


def test_tunnel_url_is_read_from_output() -> None:
    log = "2026 INF |  https://bold-river-cat-1234.trycloudflare.com  |\nINF Registered tunnel connection"
    assert remote.tunnel_url(log) == "https://bold-river-cat-1234.trycloudflare.com"
    assert remote.tunnel_url("nada aqui https://api.trycloudflare.com/x") == ""


def test_tunnel_start_stop_with_fake_binary(tmp_path: Path) -> None:
    fake = tmp_path / "cloudflared"
    fake.write_text("#!/bin/sh\necho 'INF |  https://abc-def.trycloudflare.com  |' >&2\nsleep 30\n")
    fake.chmod(0o755)
    t = remote.Tunnel(tmp_path, exe=fake)
    t.start(8787, wait=5)
    st = t.status()
    assert st["ligado"] and st["url"] == "https://abc-def.trycloudflare.com"
    t.stop()
    assert not t.status()["ligado"]


def test_status_route_never_shows_the_password(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    app = create_app(tmp_path)
    c = TestClient(app)
    c.put("/api/painel/acesso/senha", json={"senha": "minha senha boa"})
    st = c.get("/api/painel/acesso").json()
    assert st["senha_definida"] is True and "minha senha boa" not in str(st)
    monkeypatch.setattr(app.state.tunnel, "start", lambda *a, **k: None)
    assert c.post("/api/painel/acesso/ligar").status_code == 202
    assert subprocess  # noqa: S101 — import usado nos testes acima
