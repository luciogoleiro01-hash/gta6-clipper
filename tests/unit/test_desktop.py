"""Spec 013 — aplicativo de PC (T1301–T1303)."""

from __future__ import annotations

import socket
import time
from pathlib import Path

from fastapi.testclient import TestClient

from clipper import desktop


def test_finds_edge_before_chrome(tmp_path: Path) -> None:
    edge = tmp_path / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    chrome = tmp_path / "Google" / "Chrome" / "Application" / "chrome.exe"
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b"")
    assert desktop.find_browser([edge, chrome]) == chrome
    edge.parent.mkdir(parents=True)
    edge.write_bytes(b"")
    assert desktop.find_browser([edge, chrome]) == edge
    assert desktop.find_browser([tmp_path / "nada.exe"]) is None


def test_candidates_come_from_windows_folders(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path / "x86"))
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path / "pf"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    cands = [str(p) for p in desktop.browser_candidates()]
    assert cands[0].endswith("msedge.exe") and str(tmp_path / "x86") in cands[0]
    assert any(c.endswith("chrome.exe") and "local" in c for c in cands)


def test_window_is_an_app_with_its_own_profile(tmp_path: Path) -> None:
    cmd = desktop.window_cmd(Path("msedge.exe"), "http://127.0.0.1:8787", tmp_path / "janela")
    assert cmd[0] == "msedge.exe"
    assert "--app=http://127.0.0.1:8787" in cmd
    assert f"--user-data-dir={tmp_path / 'janela'}" in cmd
    assert "--disable-background-timer-throttling" in cmd   # o sinal da página não pode parar minimizado


def test_port_open() -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert desktop.port_open(port)
    assert not desktop.port_open(port)


def test_env_puts_venv_tools_first(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    monkeypatch.setenv("PATH", "C:/Windows")
    monkeypatch.setattr(desktop.sys, "prefix", str(tmp_path / ".venv"))
    desktop.prepare_env(tmp_path / "log.txt")
    first = desktop.os.environ["PATH"].split(desktop.os.pathsep)[0]
    assert first.endswith("Scripts") or first.endswith("bin")


def test_should_close_when_page_stops_pinging() -> None:
    now = time.time()
    assert not desktop.page_gone(None, now)                    # ainda não abriu
    assert not desktop.page_gone(now - 30, now)
    assert desktop.page_gone(now - desktop.PING_TIMEOUT_S - 1, now)


def test_ping_and_quit_routes(tmp_path: Path) -> None:
    from clipper.review.app import create_app

    app = create_app(tmp_path)
    c = TestClient(app)
    assert c.post("/api/painel/ping").status_code == 200
    assert app.state.ultimo_ping > 0
    assert c.post("/api/painel/sair").status_code == 409        # sem o aplicativo, não há o que fechar

    class FakeServer:
        should_exit = False

    app.state.server = FakeServer()
    assert c.post("/api/painel/sair").status_code == 200
    assert app.state.server.should_exit is True
    assert c.get("/favicon.ico").status_code == 200


def test_startup_failure_is_logged_and_shown(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    shown: list[str] = []

    def boom(**kw: object) -> None:
        raise RuntimeError("porta ocupada por outro programa")

    monkeypatch.setattr(desktop, "run", boom)
    monkeypatch.setattr(desktop, "show_error", shown.append)
    desktop.main(data_dir=str(tmp_path))
    assert shown and "aplicativo.log" in shown[0]
    assert "porta ocupada" in (tmp_path / "logs" / "aplicativo.log").read_text(encoding="utf-8")


def test_shortcut_script_points_to_the_launcher(tmp_path: Path) -> None:
    root = Path("D:/Downloads/gta6-clipper-main")
    sc = desktop.shortcut_script(root / ".venv/Scripts/pythonw.exe", root,
                                 ["([Environment]::GetFolderPath('Desktop'))", f"'{root}'"])
    assert sc.count("CreateShortcut") == 2 and "GetFolderPath('Desktop')" in sc
    assert "-m clipper.launch" in sc and "pythonw.exe" in sc and "app.ico" in sc


def test_launcher_logs_import_errors(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    from clipper import launch

    monkeypatch.chdir(tmp_path)                 # start() muda de pasta: volta no fim do teste
    monkeypatch.setattr(launch, "ROOT", tmp_path)
    warned: list[str] = []
    monkeypatch.setattr(launch, "_log_and_warn", lambda m: warned.append(m) or tmp_path)
    monkeypatch.setitem(__import__("sys").modules, "clipper.desktop", None)   # simula biblioteca quebrada
    launch.start()
    assert warned and ("ImportError" in warned[0] or "ModuleNotFoundError" in warned[0])


def test_app_reads_the_keys_from_dotenv(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    monkeypatch.delenv("TWITCH_CLIENT_ID", raising=False)
    (tmp_path / ".env").write_text("TWITCH_CLIENT_ID=abc\n", encoding="utf-8")
    desktop.load_settings(tmp_path)
    assert desktop.os.environ["TWITCH_CLIENT_ID"] == "abc"
    monkeypatch.delenv("TWITCH_CLIENT_ID")


def test_child_processes_never_open_a_console() -> None:
    class FakePopen:
        def __init__(self, *args, **kw) -> None:  # noqa: ANN002, ANN003
            self.kw = kw

    desktop.hide_consoles(FakePopen, force=True)
    desktop.hide_consoles(FakePopen, force=True)               # chamar duas vezes não embrulha de novo
    assert FakePopen(["ffmpeg"]).kw["creationflags"] == desktop.CREATE_NO_WINDOW
    assert FakePopen(["x"], creationflags=0x200).kw["creationflags"] == 0x200 | desktop.CREATE_NO_WINDOW
    assert FakePopen(["x"], creationflags=desktop.CREATE_NEW_CONSOLE).kw["creationflags"] == desktop.CREATE_NEW_CONSOLE
