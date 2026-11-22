"""Spec 012 — cortes aprovados no MEGA pelo rclone (T1201–T1203). Sem internet: um rclone de mentira."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from clipper.cloud import PASTA, REMOTE, Cloud
from clipper.postprocess.job import read_meta, write_meta


class FakeRclone:
    def __init__(self, fail_copy: bool = False, wrong_password: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.inputs: list[str] = []
        self.fail_copy = fail_copy
        self.wrong_password = wrong_password

    def __call__(self, args: list[str], **kw: object) -> subprocess.CompletedProcess:
        self.calls.append([str(a) for a in args])
        if kw.get("input"):
            self.inputs.append(str(kw["input"]))
        cmd = args[1]
        if cmd == "obscure":
            return subprocess.CompletedProcess(args, 0, "OBSCURA\n", "")
        if cmd == "config":
            conf = Path(args[args.index("--config") + 1])
            conf.parent.mkdir(parents=True, exist_ok=True)
            user = next(a for a in args if a.startswith("user="))[5:]
            conf.write_text(f"[{REMOTE}]\ntype = mega\nuser = {user}\npass = OBSCURA\n")
            return subprocess.CompletedProcess(args, 0, "", "")
        if cmd == "copyto":
            erro = "sem internet" if self.fail_copy else ""
            return subprocess.CompletedProcess(args, 1 if self.fail_copy else 0, "", erro)
        if cmd == "about":
            if self.wrong_password:
                erro = "couldn't login: Object (typically, node or user) not found"
                return subprocess.CompletedProcess(args, 1, "", erro)
            return subprocess.CompletedProcess(args, 0, json.dumps({"total": 20e9, "used": 3e9, "free": 17e9}), "")
        return subprocess.CompletedProcess(args, 0, "", "")


def _approved(data: Path, name: str = "a") -> Path:
    d = data / "clipes" / "2026-11-22"
    d.mkdir(parents=True, exist_ok=True)
    mp4 = d / f"{name}.mp4"
    mp4.write_bytes(b"orig")
    (d / f"{name}_vertical.mp4").write_bytes(b"vert")
    ap = data / "aprovados" / "2026-11-22"
    ap.mkdir(parents=True, exist_ok=True)
    video = ap / f"{name} - Titulo.mp4"
    video.write_bytes(b"aprovado")
    (ap / f"{name} - Titulo.postar.txt").write_text("Titulo\n", encoding="utf-8")
    write_meta(mp4, {"arquivo": str(mp4), "estado": "pronto", "decisao": "aprovado",
                     "aprovado_em": video.as_posix(), "aprovados": [video.as_posix()]})
    return mp4


def _cloud(tmp_path: Path, rc: FakeRclone) -> Cloud:
    exe = tmp_path / "rclone.exe"
    exe.write_bytes(b"")
    return Cloud(tmp_path, run=rc, exe=exe)


def test_connect_never_puts_the_password_on_the_command_line(tmp_path: Path) -> None:
    rc = FakeRclone()
    c = _cloud(tmp_path, rc)
    assert not c.connected() and c.status()["estado"] == "desconectado"
    c.connect("eu@exemplo.com", "minha senha secreta")
    assert c.connected() and c.status()["estado"] == "conectado"
    assert all("minha senha secreta" not in " ".join(x) for x in rc.calls)
    assert rc.inputs == ["minha senha secreta"]                      # só pelo stdin do `rclone obscure`
    cfg = next(x for x in rc.calls if x[1] == "config")
    assert cfg[2:5] == ["create", REMOTE, "mega"] and "user=eu@exemplo.com" in cfg and "pass=OBSCURA" in cfg
    assert Path(cfg[cfg.index("--config") + 1]).parent == tmp_path / "nuvem"   # fora do git
    st = c.status()
    assert st["usado_gb"] == 3.0 and st["total_gb"] == 20.0 and st["conta"] == "eu@exemplo.com"
    c.disconnect()
    assert not c.connected()


def test_wrong_password_saves_nothing(tmp_path: Path) -> None:
    c = _cloud(tmp_path, FakeRclone(wrong_password=True))
    c.connect("eu@exemplo.com", "errada")
    st = c.status()
    assert st["estado"] == "erro" and "senha" in st["msg"].lower()
    assert not c.connected() and not (tmp_path / "nuvem" / "rclone.conf").exists()


def test_send_uploads_video_and_text_and_marks_meta(tmp_path: Path) -> None:
    rc = FakeRclone()
    c = _cloud(tmp_path, rc)
    c.connect("eu@exemplo.com", "x")
    mp4 = _approved(tmp_path)
    assert c.send(mp4) is True
    copias = [x for x in rc.calls if x[1] == "copyto"]
    assert len(copias) == 2
    assert all(x[3].startswith(f"{REMOTE}:{PASTA}/2026-11-22/") for x in copias)
    m = read_meta(mp4)
    assert m["nuvem"]["estado"] == "enviado" and len(m["nuvem"]["arquivos"]) == 2
    assert Path(m["aprovado_em"]).exists() and mp4.exists()   # "apagar do PC" começa desligado


def test_send_can_free_the_pc_after_upload(tmp_path: Path) -> None:
    rc = FakeRclone()
    c = _cloud(tmp_path, rc)
    c.connect("eu@exemplo.com", "x")
    c.set_options(apagar=True)
    mp4 = _approved(tmp_path)
    video = Path(read_meta(mp4)["aprovado_em"])
    assert c.send(mp4)
    assert not video.exists() and not video.with_name(video.stem + ".postar.txt").exists()
    assert not mp4.exists() and not (mp4.parent / "a_vertical.mp4").exists()
    m = read_meta(mp4)
    assert m["nuvem"]["estado"] == "enviado" and m["nuvem"]["apagado_do_pc"] is True


def test_send_failure_keeps_files_and_records_error(tmp_path: Path) -> None:
    rc = FakeRclone(fail_copy=True)
    c = _cloud(tmp_path, rc)
    c.connect("eu@exemplo.com", "x")
    c.set_options(apagar=True)
    mp4 = _approved(tmp_path)
    assert c.send(mp4) is False
    m = read_meta(mp4)
    assert m["nuvem"]["estado"] == "erro" and "sem internet" in m["nuvem"]["erro"]
    assert Path(m["aprovado_em"]).exists() and mp4.exists()


def test_only_approved_clips_go_up(tmp_path: Path) -> None:
    rc = FakeRclone()
    c = _cloud(tmp_path, rc)
    c.connect("eu@exemplo.com", "x")
    mp4 = _approved(tmp_path)
    m = read_meta(mp4)
    m["decisao"] = "descartado"
    write_meta(mp4, m)
    assert c.send(mp4) is False
    assert not [x for x in rc.calls if x[1] == "copyto"]


def test_not_connected_does_nothing(tmp_path: Path) -> None:
    rc = FakeRclone()
    c = _cloud(tmp_path, rc)
    mp4 = _approved(tmp_path)
    assert c.send(mp4) is False and rc.calls == []
    assert "nuvem" not in read_meta(mp4)


def test_approve_route_queues_upload(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    from clipper.review.app import create_app

    d = tmp_path / "clipes" / "2026-11-22"
    d.mkdir(parents=True)
    mp4 = d / "b.mp4"
    mp4.write_bytes(b"x")
    vert = d / "b_vertical.mp4"
    vert.write_bytes(b"v")
    write_meta(mp4, {"arquivo": str(mp4), "estado": "pronto", "vertical": str(vert), "streamer": "X (Kick)"})
    app = create_app(tmp_path)
    fila: list[Path] = []
    monkeypatch.setattr(app.state.cloud, "enqueue", lambda p: fila.append(p))
    monkeypatch.setattr(app.state.cloud, "connected", lambda: True)
    c = TestClient(app)
    assert c.post("/api/clips/2026-11-22/b/aprovar", json={"titulo": "Oi"}).status_code == 200
    assert fila == [mp4]
    st = c.get("/api/painel/nuvem").json()
    assert "estado" in st and "auto" in st
    assert c.post("/api/painel/nuvem/conectar", json={"email": "x", "senha": ""}).status_code == 422
    assert c.post("/api/clips/2026-11-22/b/nuvem").status_code == 202
    assert c.put("/api/painel/nuvem/opcoes", json={"apagar": True}).json()["apagar"] is True
