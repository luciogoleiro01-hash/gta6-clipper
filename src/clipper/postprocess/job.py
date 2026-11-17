"""Pós-produção de um clipe: transcrição → legenda → vertical com crédito → títulos (T112).

Estado de cada clipe fica em `<clipe>.json` ao lado do .mp4. Estados: cortado → renderizando → pronto | erro.
A revisão (review/) só deixa aprovar clipes `pronto` (constituição, Art. II).
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from clipper.postprocess import transcriber
from clipper.postprocess.titles import credit_text, suggest
from clipper.postprocess.vertical import RenderError, render_vertical


def meta_path(clip: Path) -> Path:
    return clip.with_suffix(".json")


def read_meta(clip: Path) -> dict:
    p = meta_path(clip)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"arquivo": str(clip)}


def write_meta(clip: Path, meta: dict) -> None:
    """Escrita atômica (o revisor pode estar lendo ao mesmo tempo)."""
    p = meta_path(clip)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def process_clip(clip: Path, label: str, platform: str, source_url: str, whisper_model: str = "base",
                 language: str | None = "pt", layout: str = "auto") -> dict:
    meta = read_meta(clip)
    for k in ("decisao", "titulo", "aprovado_em", "decidido_ms", "erro", "aviso_legenda"):
        meta.pop(k, None)  # vertical refeito volta para a fila de aprovação
    meta.update({"streamer": label, "plataforma": platform, "origem": source_url, "estado": "renderizando"})
    write_meta(clip, meta)
    t0 = time.time()
    captions, transcript = [], ""
    if transcriber.available():
        try:
            words = transcriber.transcribe(clip, whisper_model, language)
            captions = transcriber.chunk_captions(words)
            transcript = " ".join(w.text for w in words)
        except Exception as e:  # noqa: BLE001 — sem legenda é melhor que sem clipe
            meta["aviso_legenda"] = str(e)[:300]
    else:
        meta["aviso_legenda"] = "faster-whisper não instalado: clipe sem legenda"
    t1 = time.time()
    credito = credit_text(label, platform)
    vertical = clip.with_name(clip.stem + "_vertical.mp4")
    try:
        render_vertical(clip, vertical, credito, captions, layout=layout)
    except RenderError as e:
        meta.update({"estado": "erro", "erro": str(e)})
        write_meta(clip, meta)
        return meta
    lay = vertical.with_suffix(".layout.txt")
    meta.update({
        "estado": "pronto", "vertical": str(vertical), "credito": credito, "transcricao": transcript,
        "layout": lay.read_text(encoding="utf-8") if lay.exists() else layout,
        "legendas": len(captions), "transcricao_s": round(t1 - t0, 1), "render_s": round(time.time() - t1, 1),
        **suggest(label, platform, source_url, transcript),
    })
    write_meta(clip, meta)
    return meta
