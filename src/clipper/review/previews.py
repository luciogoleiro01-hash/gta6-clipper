"""Prévias de estilo da tela Criar (spec 011): 4 s de um corte de verdade do operador, renderizados pelo mesmo
`render_plan` dos verticais. O que aparece ao passar o mouse é o que vai sair no vídeo.

Cache em `data/previas/`: a chave junta o estilo, a marca atual e o corte de amostra, então mudar a cor da
legenda gera prévias novas sozinho.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import fields, replace
from pathlib import Path

from clipper.postprocess.captions import W_
from clipper.postprocess.job import read_meta
from clipper.postprocess.style import GANCHO_ESTILOS, LEGENDA_ESTILOS, Style, load_style

TIPOS = ("legenda", "gancho")
JANELA_S = 4.0
HOOK_AMOSTRA = "OLHA O QUE ELE FEZ NO GTA 6"
_lock = threading.Lock()
_gerando: set[str] = set()


def sample_clip(data_dir: Path) -> tuple[Path, dict, float] | None:
    """Corte mais recente com fala e vídeo de origem: (mp4, meta, início da janela de 4 s mais falada)."""
    metas = sorted((data_dir / "clipes").glob("*/*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for mp in metas[:80]:
        mp4 = mp.with_suffix(".mp4")
        if not mp4.exists():
            continue
        try:
            meta = read_meta(mp4)
        except (OSError, ValueError):
            continue
        words = meta.get("palavras") or []
        if len(words) < 8:
            continue
        best, best_n = float(words[0][0]), 0
        for a, _b, _t in words:
            n = sum(1 for x in words if a <= x[0] < a + JANELA_S)
            if n > best_n:
                best, best_n = float(a), n
        if best_n >= 5:
            return mp4, meta, max(0.0, best - 0.2)
    return None


def _style_for(tipo: str, estilo: str, base: Style) -> Style:
    """Marca atual + o estilo que está sendo mostrado (sem abertura de spoiler, zoom nem emojis: prévia curta)."""
    known = {f.name for f in fields(Style)}
    extra: dict = {"aviso_spoiler": False, "zoom_reacao": False, "emojis": False, "chat": False, "tirar_pausas": False}
    if tipo == "legenda":
        extra.update({k: v for k, v in LEGENDA_ESTILOS[estilo]["valores"].items() if k in known})
        extra.update({"legenda": True, "legenda_estilo": estilo, "gancho": False})
    else:
        extra.update({"gancho": True, "gancho_estilo": estilo, "gancho_segundos": JANELA_S, "legenda": False})
    return replace(base, **extra)


def preview_path(data_dir: Path, tipo: str, estilo: str) -> tuple[Path | None, str]:
    """(arquivo da prévia, motivo se não houver). O arquivo pode ainda não existir: veja `generate`."""
    if tipo not in TIPOS or estilo not in (LEGENDA_ESTILOS if tipo == "legenda" else GANCHO_ESTILOS):
        return None, "estilo desconhecido"
    amostra = sample_clip(data_dir)
    if amostra is None:
        return None, "ainda não há corte com fala para montar a prévia"
    mp4, _meta, t0 = amostra
    st = _style_for(tipo, estilo, load_style())
    key = json.dumps([tipo, estilo, str(mp4), round(t0, 2), repr(st)], ensure_ascii=False)
    h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
    return data_dir / "previas" / f"{tipo}_{estilo}_{h}.mp4", ""


def generate(data_dir: Path, tipo: str, estilo: str) -> Path | None:
    """Renderiza a prévia (bloqueante, ~5–15 s no notebook). Devolve o arquivo ou None."""
    from clipper.postprocess.vertical import RenderPlan, render_plan

    out, _why = preview_path(data_dir, tipo, estilo)
    amostra = sample_clip(data_dir)
    if out is None or amostra is None:
        return None
    if out.exists():
        return out
    mp4, meta, t0 = amostra
    words = [W_(float(a), float(b), str(t)) for a, b, t in meta.get("palavras") or []]
    style = _style_for(tipo, estilo, load_style())
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".tmp.mp4")
    layout = meta.get("layout") if meta.get("layout") in ("stack", "blur", "center", "follow") else "auto"
    render_plan(mp4, tmp, RenderPlan(
        credit="@streamer · prévia", words=words, start=t0, end=t0 + JANELA_S,
        hook=HOOK_AMOSTRA if tipo == "gancho" else None, layout=layout, style=style, emojis=False,
        cut_pauses=False, track=False, captions=tipo == "legenda", show_chat=False))
    for p in tmp.parent.glob(tmp.stem + "*"):   # .ass/.titulo.png do render temporário
        if p != tmp and p.suffix != ".mp4":
            p.unlink(missing_ok=True)
    tmp.replace(out)
    return out


def generate_all_background(data_dir: Path) -> None:
    """Gera, numa thread, as prévias que faltam (uma de cada vez para não pesar no PC)."""
    pendentes = [(t, e) for t in TIPOS for e in (LEGENDA_ESTILOS if t == "legenda" else GANCHO_ESTILOS)]

    def run() -> None:
        for tipo, estilo in pendentes:
            nome = f"{tipo}:{estilo}"
            with _lock:
                if nome in _gerando:
                    continue
                _gerando.add(nome)
            try:
                generate(data_dir, tipo, estilo)
            except Exception:  # noqa: BLE001 — prévia é enfeite: falhar não pode derrubar o painel
                pass
            finally:
                with _lock:
                    _gerando.discard(nome)

    threading.Thread(target=run, name="previas", daemon=True).start()


def status(data_dir: Path) -> dict:
    """Para a tela: estilos, se a prévia já existe e o motivo quando não dá para ter prévia."""
    out: dict = {"legenda": [], "gancho": [], "motivo": ""}
    for tipo, catalogo in (("legenda", LEGENDA_ESTILOS), ("gancho", GANCHO_ESTILOS)):
        for estilo, info in catalogo.items():
            p, why = preview_path(data_dir, tipo, estilo)
            out["motivo"] = out["motivo"] or why
            out[tipo].append({"id": estilo, "nome": info["nome"], "desc": info["desc"],
                              "pronta": bool(p and p.exists()),
                              "valores": info.get("valores", {})})
    return out
