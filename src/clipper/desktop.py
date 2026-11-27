"""Aplicativo de PC (spec 013): o painel numa janela própria, sem janela preta e sem .bat.

O atalho roda `pythonw -m clipper.cli app`. O painel sobe numa thread e a janela é o Edge (ou o Chrome) em modo
aplicativo, com perfil separado em `data/janela/`: assim o processo da janela é só nosso e dá para saber quando ela
fecha. Fechou a janela (ou a página parou de dar sinal), o programa desliga tudo, como fechar a janela preta fazia.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

PORTA = 8787
PING_TIMEOUT_S = 150      # a página dá sinal a cada 5 s; o navegador pode segurar timers de janela minimizada


def browser_candidates() -> list[Path]:
    out = []
    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            out.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            out.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    return out


def find_browser(cands: list[Path] | None = None) -> Path | None:
    for p in cands if cands is not None else browser_candidates():
        if p.is_file():
            return p
    return None


def window_cmd(browser: Path, url: str, profile: Path) -> list[str]:
    return [str(browser), f"--app={url}", f"--user-data-dir={profile}", "--window-size=1440,920",
            "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
            "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
            "--disable-features=Translate,msEdgeStartupBoost"]


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def page_gone(last_ping: float | None, now: float) -> bool:
    return last_ping is not None and now - last_ping > PING_TIMEOUT_S


def prepare_env(log: Path) -> None:
    """Sem janela preta não há console: a saída vai para um arquivo, e as ferramentas do venv vêm primeiro no PATH."""
    log.parent.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:
        f = log.open("a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f
    venv_bin = Path(sys.prefix) / ("Scripts" if os.name == "nt" else "bin")
    home = Path.home()
    extra = [str(venv_bin), str(home / ".local" / "bin"), str(home / ".cargo" / "bin")]
    os.environ["PATH"] = os.pathsep.join([*extra, os.environ.get("PATH", "")])
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def open_window(browser: Path | None, url: str, profile: Path) -> subprocess.Popen | None:
    if browser is None:
        webbrowser.open(url)
        return None
    profile.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(window_cmd(browser, url, profile))  # noqa: S603 — caminho do Edge/Chrome do Windows


CREATE_NEW_CONSOLE = 0x00000010
DETACHED_PROCESS = 0x00000008
CREATE_NO_WINDOW = 0x08000000


def hide_consoles(popen: type = subprocess.Popen, force: bool = False) -> None:
    """Sem janela preta: no Windows, cada ffmpeg/streamlink/yt-dlp chamado pelo aplicativo abriria um cmd próprio
    (22/11 22h13). Todo processo filho passa a nascer com CREATE_NO_WINDOW. Vale também para o asyncio, cujo Popen
    do Windows herda de subprocess.Popen."""
    if (os.name != "nt" and not force) or getattr(popen, "_sem_janela", False):
        return
    original = popen.__init__

    def init(self, *args, **kw):  # noqa: ANN001, ANN002, ANN003
        flags = kw.get("creationflags") or 0
        if not flags & (CREATE_NEW_CONSOLE | DETACHED_PROCESS):
            kw["creationflags"] = flags | CREATE_NO_WINDOW
        original(self, *args, **kw)

    popen.__init__ = init
    popen._sem_janela = True


def load_settings(root: Path) -> None:
    """Chaves da Twitch, Kick e YouTube do `.env` (o `.bat` antigo passava pelo cli, que já carregava; 22/11 20h15
    o aplicativo abria sem elas e o ranking voltava vazio)."""
    from clipper.env import load_dotenv

    load_dotenv(root / ".env")


def run(porta: int = PORTA, data_dir: str = "data") -> None:
    import uvicorn

    load_settings(Path(__file__).resolve().parents[2])
    hide_consoles()
    data = Path(data_dir).resolve()
    prepare_env(data / "logs" / "aplicativo.log")
    url = f"http://127.0.0.1:{porta}"
    profile = data / "janela"
    browser = find_browser()
    if port_open(porta):                   # já está aberto: só mostra a janela
        open_window(browser, url, profile)
        return

    from clipper.review.app import create_app
    from clipper.tools import kill_children_on_exit

    kill_children_on_exit()
    app = create_app(data, panel=True)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
    app.state.server = server
    t = threading.Thread(target=server.run, name="painel", daemon=True)
    t.start()
    for _ in range(120):
        if port_open(porta) or not t.is_alive():
            break
        time.sleep(0.25)

    if app.state.access.options()["auto"] and app.state.access.has_password():
        app.state.tunnel.start_background(porta)      # spec 017: o site volta a ficar no ar junto com o programa
    win = open_window(browser, url, profile)
    while t.is_alive() and not server.should_exit:
        if win is not None and win.poll() is not None:
            break                          # fechou a janela
        if page_gone(getattr(app.state, "ultimo_ping", None), time.time()):
            break                          # a página sumiu sem fechar o processo (ex.: navegador em segundo plano)
        time.sleep(1)
    server.should_exit = True
    t.join(timeout=20)
    if win is not None and win.poll() is None:
        win.terminate()


def show_error(msg: str) -> None:
    """Sem janela preta, um erro ao abrir precisa aparecer numa caixa do Windows."""
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, msg, "GTA6 Clipper", 0x10)  # type: ignore[attr-defined]
    else:
        print(msg, file=sys.stderr)


def main(porta: int = PORTA, data_dir: str = "data") -> None:
    try:
        run(porta=porta, data_dir=data_dir)
    except Exception:  # noqa: BLE001 — qualquer falha vira aviso legível + log
        import traceback

        log = Path(data_dir).resolve() / "logs" / "aplicativo.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
        show_error("O GTA6 Clipper não conseguiu abrir.\n\nO erro ficou anotado em data\\logs\\aplicativo.log. "
                   "Mande esse arquivo para quem cuida do programa.")


def shortcut_script(target: Path, root: Path, places: list[str]) -> str:
    """PowerShell que cria o atalho pelo próprio Windows (o .lnk sai certo, com o ícone)."""
    q = lambda p: str(p).replace("'", "''")  # noqa: E731
    linhas = ["$s = New-Object -ComObject WScript.Shell"]
    for place in places:
        linhas.append(
            f"$l = $s.CreateShortcut((Join-Path {place} 'GTA6 Clipper.lnk')); "
            f"$l.TargetPath = '{q(target)}'; $l.Arguments = '-m clipper.launch'; "
            f"$l.WorkingDirectory = '{q(root)}'; $l.IconLocation = '{q(root / 'assets' / 'app.ico')},0'; "
            "$l.Description = 'GTA6 Clipper'; $l.Save()")
    return "; ".join(linhas)


def make_shortcuts(force: bool = False) -> bool:
    """Na primeira vez que abre, cria o atalho na área de trabalho e na pasta do programa. True se criou."""
    if os.name != "nt":
        return False
    root = Path(__file__).resolve().parents[2]
    marca = root / "data" / "janela" / ".atalho-v1"
    if marca.exists() and not force:
        return False
    target = Path(sys.prefix) / "Scripts" / "pythonw.exe"
    script = shortcut_script(target, root, ["([Environment]::GetFolderPath('Desktop'))", f"'{root}'"])
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],  # noqa: S607
                       capture_output=True, text=True, timeout=60, creationflags=0x08000000)
    if r.returncode == 0:
        marca.parent.mkdir(parents=True, exist_ok=True)
        marca.write_text("ok", encoding="utf-8")
    return r.returncode == 0
