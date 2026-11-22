"""Ponto de partida do aplicativo (spec 013, T1305): `pythonw -m clipper.launch`.

Importa o mínimo possível antes de proteger tudo com try/except: sem janela preta, um erro no primeiro segundo
(ex.: uma biblioteca faltando) sumiria sem deixar rastro. Aqui ele vira aviso na tela e linha no log.
"""

from __future__ import annotations

import contextlib
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _log_and_warn(msg: str) -> Path:
    log = ROOT / "data" / "logs" / "aplicativo.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass
    text = ("O GTA6 Clipper não conseguiu abrir.\n\nO erro ficou anotado em data\\logs\\aplicativo.log. "
            "Mande esse arquivo para quem cuida do programa.")
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "GTA6 Clipper", 0x10)  # type: ignore[attr-defined]
    else:
        print(text, msg, file=sys.stderr)
    return log


def start() -> None:
    os.chdir(ROOT)                     # .env, config/ e data/ são relativos à pasta do programa
    try:
        from clipper.desktop import main, make_shortcuts

        with contextlib.suppress(Exception):   # sem atalho o programa abre do mesmo jeito
            make_shortcuts()
        main()
    except BaseException as e:  # noqa: BLE001
        if isinstance(e, SystemExit) and not e.code:
            return
        _log_and_warn(traceback.format_exc())


if __name__ == "__main__":
    start()
