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
from clipper.postprocess.vertical import Caption, RenderError, render_vertical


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


def process_clip(clip: Path, label: str, platform: str, source_url: str, whisper_model: str = "small",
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
        "legendas": len(captions), "legenda_blocos": _blocks(captions), "modelo_legenda": whisper_model,
        "transcricao_s": round(t1 - t0, 1), "render_s": round(time.time() - t1, 1),
        **suggest(label, platform, source_url, transcript),
    })
    write_meta(clip, meta)
    return meta


def _blocks(captions: list[Caption]) -> list[list]:
    return [[round(c.start, 2), round(c.end, 2), c.text] for c in captions]


def retime(blocks: list[list], lines: list[str]) -> list[Caption]:
    """Aplica o texto corrigido pelo operador aos tempos originais.

    Mesmo número de linhas → cada linha fica no tempo do bloco original. Número diferente → o
    intervalo falado (do 1º ao último bloco) é repartido proporcionalmente ao tamanho de cada linha.
    """
    lines = [ln.strip() for ln in lines if ln.strip()]
    if not lines:
        return []
    if len(lines) == len(blocks):
        return [Caption(float(b[0]), float(b[1]), t) for b, t in zip(blocks, lines, strict=True)]
    start = float(blocks[0][0]) if blocks else 0.0
    end = float(blocks[-1][1]) if blocks else start + 1.5 * len(lines)
    total = sum(len(t) for t in lines) or 1
    caps, t = [], start
    for text in lines:
        dur = (end - start) * len(text) / total
        caps.append(Caption(t, t + max(dur, 0.3), text))
        t += dur
    return caps


def apply_caption_edits(clip: Path, lines: list[str]) -> dict:
    """Refaz o vertical com a legenda corrigida na revisão (sem transcrever de novo)."""
    meta = read_meta(clip)
    captions = retime(meta.get("legenda_blocos") or [], lines)
    meta.update({"estado": "renderizando"})
    meta.pop("erro", None)
    write_meta(clip, meta)
    vertical = clip.with_name(clip.stem + "_vertical.mp4")
    credito = meta.get("credito") or credit_text(meta.get("streamer", ""), meta.get("plataforma", ""))
    layout = meta.get("layout") or "auto"
    t0 = time.time()
    try:
        render_vertical(clip, vertical, credito, captions, layout=layout)
    except RenderError as e:
        meta.update({"estado": "erro", "erro": str(e)})
        write_meta(clip, meta)
        return meta
    transcript = " ".join(c.text for c in captions)
    meta.update({
        "estado": "pronto", "vertical": str(vertical), "transcricao": transcript, "legenda_editada": True,
        "legendas": len(captions), "legenda_blocos": _blocks(captions), "render_s": round(time.time() - t0, 1),
        **suggest(meta.get("streamer", ""), meta.get("plataforma", ""), meta.get("origem", ""), transcript),
    })
    write_meta(clip, meta)
    return meta
