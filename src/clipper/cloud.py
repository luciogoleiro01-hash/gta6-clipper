"""Cortes aprovados no MEGA do operador, pelo rclone (spec 012, ADR 0004).

O painel baixa o rclone sozinho, conecta com o e-mail e a senha do MEGA e, a cada corte aprovado, sobe os vídeos e o
texto de postar para `GTA6 Clipper/<data>/`. A senha só passa pelo stdin do `rclone obscure` (nunca na linha de
comando) e fica ofuscada em `data/nuvem/rclone.conf`, fora do git.
"""

from __future__ import annotations

import json
import os
import platform
import queue
import shutil
import subprocess
import threading
import time
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

from clipper.postprocess.job import purge_clip, read_meta, write_meta

ROOT = Path(__file__).resolve().parents[2]
REMOTE = "mega"
PASTA = "GTA6 Clipper"
TOOLS = ROOT / "tools" / "rclone"
_URLS = {"Windows": "https://downloads.rclone.org/rclone-current-windows-amd64.zip",
         "Linux": "https://downloads.rclone.org/rclone-current-linux-amd64.zip",
         "Darwin": "https://downloads.rclone.org/rclone-current-osx-amd64.zip"}
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # não abre janela preta no Windows

Runner = Callable[..., subprocess.CompletedProcess]


def _download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as r, dest.open("wb") as f:  # noqa: S310 — URL fixa do rclone
        shutil.copyfileobj(r, f)


class Cloud:
    def __init__(self, data_dir: Path, run: Runner | None = None, exe: Path | None = None,
                 download: Callable[[str, Path], None] = _download) -> None:
        self.dir = data_dir / "nuvem"
        self.conf = self.dir / "rclone.conf"
        self.opts_path = self.dir / "opcoes.json"
        self._run = run or subprocess.run
        self._exe = exe
        self._download = download
        self.estado = ""          # instalando | conectando | erro (vazio = deduz do arquivo)
        self.msg = ""
        self._about: tuple[float, dict] = (0.0, {})
        self._q: queue.Queue[Path] = queue.Queue()
        self._worker: threading.Thread | None = None
        self.enviando: str = ""

    # ---------- rclone ----------
    def find_exe(self) -> Path | None:
        for cand in (self._exe, os.environ.get("RCLONE_EXE"), shutil.which("rclone"),
                     TOOLS / "rclone.exe", TOOLS / "rclone"):
            if cand and Path(cand).is_file():
                return Path(cand)
        return None

    def install(self) -> Path:
        url = _URLS.get(platform.system())
        if not url:
            raise RuntimeError("sistema sem rclone pronto para baixar")
        TOOLS.mkdir(parents=True, exist_ok=True)
        z = TOOLS / "rclone.zip"
        self._download(url, z)
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if Path(info.filename).name in ("rclone.exe", "rclone"):
                    out = TOOLS / Path(info.filename).name
                    out.write_bytes(zf.read(info))
                    out.chmod(0o755)
        z.unlink(missing_ok=True)
        exe = self.find_exe()
        if exe is None:
            raise RuntimeError("não achei o rclone dentro do arquivo baixado")
        return exe

    def _rclone(self, *args: str, timeout: float = 600, stdin: str | None = None) -> subprocess.CompletedProcess:
        exe = self.find_exe()
        if exe is None:
            raise RuntimeError("rclone não instalado")
        return self._run([str(exe), *args, "--config", str(self.conf)], capture_output=True, text=True,
                         timeout=timeout, creationflags=_NO_WINDOW, input=stdin)

    # ---------- conexão ----------
    def connected(self) -> bool:
        try:
            t = self.conf.read_text(encoding="utf-8")
        except OSError:
            return False
        return f"[{REMOTE}]" in t and "pass" in t

    def account(self) -> str:
        try:
            for ln in self.conf.read_text(encoding="utf-8").splitlines():
                if ln.startswith("user = "):
                    return ln[7:].strip()
        except OSError:
            pass
        return ""

    def connect(self, email: str, senha: str, codigo: str = "") -> None:
        """Bloqueante: baixa o rclone se faltar, guarda a conta e confere o login (nada fica salvo se falhar)."""
        try:
            if self.find_exe() is None:
                self.estado, self.msg = "instalando", "Baixando o rclone (uns 20 MB)…"
                self.install()
            self.estado, self.msg = "conectando", "Entrando no MEGA…"
            self.dir.mkdir(parents=True, exist_ok=True)
            ob = self._rclone("obscure", "-", timeout=30, stdin=senha)
            if ob.returncode != 0 or not ob.stdout.strip():
                raise RuntimeError("não consegui preparar a senha")
            args = ["config", "create", REMOTE, "mega", f"user={email.strip()}", f"pass={ob.stdout.strip()}"]
            if codigo.strip():
                args.append(f"2fa={codigo.strip()}")
            r = self._rclone(*args, "--no-obscure", "--non-interactive", timeout=60)
            if r.returncode != 0 or not self.connected():
                raise RuntimeError((r.stderr or r.stdout or "não consegui salvar a conta").strip()[-300:])
            check = self._rclone("about", f"{REMOTE}:", "--json", timeout=60)
            if check.returncode != 0:
                self.conf.unlink(missing_ok=True)
                err = (check.stderr or check.stdout or "").lower()
                if any(k in err for k in ("not found", "enoent", "password", "multi-factor", "mfa", "2fa")):
                    raise RuntimeError("E-mail ou senha do MEGA não conferem (se a conta tem verificação em "
                                       "2 etapas, preencha o código de 6 dígitos).")
                raise RuntimeError("Não consegui entrar no MEGA: " + (check.stderr or check.stdout).strip()[-200:])
            self._about = (time.time(), json.loads(check.stdout or "{}"))
            self.estado, self.msg = "", ""
        except Exception as e:  # noqa: BLE001 — vira mensagem na tela
            self.estado, self.msg = "erro", str(e)

    def connect_background(self, email: str, senha: str, codigo: str = "") -> None:
        self.estado, self.msg = "conectando", "Conectando…"
        threading.Thread(target=self.connect, args=(email, senha, codigo), name="nuvem-login", daemon=True).start()

    def disconnect(self) -> None:
        self.conf.unlink(missing_ok=True)
        self.estado, self.msg, self._about = "", "", (0.0, {})

    def about(self) -> dict:
        t, cache = self._about
        if time.time() - t < 60:
            return cache
        info: dict = {}
        try:
            r = self._rclone("about", f"{REMOTE}:", "--json", timeout=30)
            if r.returncode == 0:
                info = json.loads(r.stdout or "{}")
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
            info = {}
        self._about = (time.time(), info)
        return info

    # ---------- opções ----------
    def options(self) -> dict:
        try:
            d = json.loads(self.opts_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        return {"auto": bool(d.get("auto", True)), "apagar": bool(d.get("apagar", False))}

    def set_options(self, auto: bool | None = None, apagar: bool | None = None) -> dict:
        o = self.options()
        if auto is not None:
            o["auto"] = auto
        if apagar is not None:
            o["apagar"] = apagar
        self.dir.mkdir(parents=True, exist_ok=True)
        self.opts_path.write_text(json.dumps(o), encoding="utf-8")
        return o

    def status(self) -> dict:
        ok = self.connected()
        estado = self.estado or ("conectado" if ok else "desconectado")
        out = {"estado": estado, "msg": self.msg, "conectado": ok, "fila": self._q.qsize(),
               "enviando": self.enviando, "pasta": PASTA, "conta": self.account() if ok else "", **self.options()}
        if ok:
            a = self.about()
            if a.get("total"):
                out["usado_gb"] = round(a.get("used", 0) / 1e9, 1)
                out["total_gb"] = round(a["total"] / 1e9, 1)
        return out

    # ---------- envio ----------
    def enqueue(self, mp4: Path) -> None:
        self._q.put(mp4)
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._loop, name="nuvem-envio", daemon=True)
            self._worker.start()

    def _loop(self) -> None:
        while True:
            try:
                mp4 = self._q.get(timeout=5)
            except queue.Empty:
                return
            try:
                self.send(mp4)
            except Exception:  # noqa: BLE001, S112 — o erro já fica no .json do corte
                continue

    def send(self, mp4: Path) -> bool:
        """Sobe os arquivos aprovados do corte. True se tudo subiu."""
        if not self.connected():
            return False
        m = read_meta(mp4)
        if m.get("decisao") != "aprovado":
            return False
        videos = [Path(a) for a in (m.get("aprovados") or [m.get("aprovado_em")]) if a]
        files = []
        for v in videos:
            files.append(v)
            txt = v.with_name(v.stem + ".postar.txt")
            if txt.exists():
                files.append(txt)
        self.enviando = m.get("titulo") or mp4.stem
        enviados: list[str] = []
        try:
            for f in files:
                if not f.exists():
                    raise RuntimeError(f"arquivo sumiu do PC: {f.name}")
                destino = f"{REMOTE}:{PASTA}/{f.parent.name}/{f.name}"
                r = self._rclone("copyto", str(f), destino, timeout=1800)
                if r.returncode != 0:
                    raise RuntimeError((r.stderr or r.stdout or "falhou").strip()[-300:])
                enviados.append(f"{PASTA}/{f.parent.name}/{f.name}")
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            m = read_meta(mp4)
            m["nuvem"] = {"estado": "erro", "erro": str(e), "tentado_ms": int(time.time() * 1000)}
            write_meta(mp4, m)
            self.enviando = ""
            return False
        nuvem = {"estado": "enviado", "enviado_ms": int(time.time() * 1000), "arquivos": enviados,
                 "apagado_do_pc": False}
        if self.options()["apagar"]:
            for f in files:
                f.unlink(missing_ok=True)
            for v in videos:
                v.with_suffix(".json").unlink(missing_ok=True)   # cópia da ficha em aprovados/
            purge_clip(mp4)
            nuvem["apagado_do_pc"] = True
        m = read_meta(mp4)
        m["nuvem"] = nuvem
        write_meta(mp4, m)
        self._about = (0.0, {})
        self.enviando = ""
        return True
