"""O painel como site (spec 017, ADR 0005): senha para quem vem de fora e túnel da Cloudflare.

Quem acessa pela internet chega pelo cloudflared, que põe o cabeçalho `CF-Connecting-IP`; esses pedidos precisam de
sessão. A janela do aplicativo no próprio PC não passa pelo túnel e não pede senha.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools" / "cloudflared"
COOKIE = "gta6_sessao"
SESSAO_S = 30 * 24 * 3600
ERROS_MAX = 5
TRAVA_S = 300
_URLS = {
    "Windows": "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
    "Linux": "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
    "Darwin": "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz",
}
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_URL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")


def is_remote(headers: dict) -> bool:
    """Pedido que veio pela internet (túnel da Cloudflare)."""
    return any(h.lower() in ("cf-connecting-ip", "cf-ray") for h in headers)


class Access:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "acesso.json"
        self._erros: dict[str, list[float]] = {}

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(d), encoding="utf-8")

    @staticmethod
    def _hash(senha: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(salt), 200_000).hex()

    def has_password(self) -> bool:
        return bool(self._load().get("hash"))

    def set_password(self, senha: str) -> None:
        if len(senha or "") < 8:
            raise ValueError("a senha precisa ter pelo menos 8 caracteres")
        d = self._load()
        salt = secrets.token_hex(16)
        d.update({"salt": salt, "hash": self._hash(senha, salt), "segredo": secrets.token_hex(32)})  # novo segredo
        self._save(d)                                                                          # derruba sessões

    def check(self, senha: str) -> bool:
        d = self._load()
        if not d.get("hash"):
            return False
        return hmac.compare_digest(self._hash(senha or "", d["salt"]), d["hash"])

    def locked(self, ip: str) -> bool:
        now = time.time()
        recentes = [t for t in self._erros.get(ip, []) if now - t < TRAVA_S]
        self._erros[ip] = recentes
        return len(recentes) >= ERROS_MAX

    def login(self, senha: str, ip: str) -> bool:
        if self.locked(ip):
            return False
        if self.check(senha):
            self._erros.pop(ip, None)
            return True
        self._erros.setdefault(ip, []).append(time.time())
        return False

    def new_session(self) -> str:
        d = self._load()
        exp = str(int(time.time()) + SESSAO_S)
        sig = hmac.new(bytes.fromhex(d["segredo"]), exp.encode(), hashlib.sha256).hexdigest()
        return f"{exp}.{sig}"

    def valid(self, token: str | None) -> bool:
        d = self._load()
        if not token or "." not in token or not d.get("segredo"):
            return False
        exp, sig = token.split(".", 1)
        good = hmac.new(bytes.fromhex(d["segredo"]), exp.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, good) and exp.isdigit() and int(exp) > time.time()

    def options(self) -> dict:
        return {"auto": bool(self._load().get("auto", False))}

    def set_auto(self, on: bool) -> None:
        d = self._load()
        d["auto"] = bool(on)
        self._save(d)


def tunnel_url(text: str) -> str:
    m = _URL_RE.search(text or "")
    return m.group(0) if m else ""


class Tunnel:
    def __init__(self, data_dir: Path, exe: Path | None = None) -> None:
        self.log = data_dir / "logs" / "tunel.log"
        self._exe = exe
        self.proc: subprocess.Popen | None = None
        self.url = ""
        self.estado = ""
        self.msg = ""

    def find_exe(self) -> Path | None:
        for c in (self._exe, os.environ.get("CLOUDFLARED_EXE"), shutil.which("cloudflared"),
                  TOOLS / "cloudflared.exe", TOOLS / "cloudflared"):
            if c and Path(c).is_file():
                return Path(c)
        return None

    def install(self) -> Path:
        url = _URLS.get(platform.system())
        if not url or url.endswith(".tgz"):
            raise RuntimeError("baixe o cloudflared em developers.cloudflare.com e coloque em tools/cloudflared")
        TOOLS.mkdir(parents=True, exist_ok=True)
        dest = TOOLS / ("cloudflared.exe" if url.endswith(".exe") else "cloudflared")
        with urllib.request.urlopen(url, timeout=180) as r, dest.open("wb") as f:  # noqa: S310 — URL fixa
            shutil.copyfileobj(r, f)
        dest.chmod(0o755)
        return dest

    def start(self, porta: int, wait: float = 40) -> None:
        if self.proc and self.proc.poll() is None:
            return
        try:
            exe = self.find_exe()
            if exe is None:
                self.estado, self.msg = "instalando", "Baixando o cloudflared (uns 40 MB)…"
                exe = self.install()
            self.estado, self.msg, self.url = "ligando", "Abrindo o endereço na internet…", ""
            self.log.parent.mkdir(parents=True, exist_ok=True)
            out = self.log.open("w", encoding="utf-8")
            self.proc = subprocess.Popen(  # noqa: S603
                [str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{porta}"],
                stdout=out, stderr=subprocess.STDOUT, creationflags=_NO_WINDOW)
            fim = time.time() + wait
            while time.time() < fim and self.proc.poll() is None:
                self.url = tunnel_url(self.log.read_text(encoding="utf-8", errors="replace"))
                if self.url:
                    break
                time.sleep(0.3)
            if not self.url:
                raise RuntimeError("o túnel não respondeu; veja data/logs/tunel.log")
            self.estado, self.msg = "", ""
        except Exception as e:  # noqa: BLE001 — vira mensagem na tela
            self.stop()
            self.estado, self.msg = "erro", str(e)

    def start_background(self, porta: int) -> None:
        self.estado, self.msg = "ligando", "Abrindo o endereço na internet…"
        threading.Thread(target=self.start, args=(porta,), name="tunel", daemon=True).start()

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc, self.url = None, ""
        if self.estado != "erro":
            self.estado, self.msg = "", ""

    def status(self) -> dict:
        ligado = bool(self.proc and self.proc.poll() is None and self.url)
        return {"ligado": ligado, "url": self.url if ligado else "",
                "estado": self.estado or ("ligado" if ligado else "desligado"), "msg": self.msg}
