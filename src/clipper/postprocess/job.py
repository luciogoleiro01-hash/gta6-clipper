"""Pós-produção de um clipe (T112 + spec 002/T207).

transcrição → curadoria (janela, nota, gancho) → roteiro de render → vertical com crédito → títulos.

Estado de cada clipe fica em `<clipe>.json` ao lado do .mp4. Estados: cortado → renderizando → pronto | erro.
A revisão só deixa aprovar clipes `pronto` (constituição, Art. II). O editor da revisão chama `apply_edits`, que
refaz o vertical com as escolhas do operador sem transcrever de novo (FR-032).
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from clipper.postprocess import transcriber
from clipper.postprocess.captions import W_, blocks_of, words_from_lines
from clipper.postprocess.curation import curate
from clipper.postprocess.style import load_style
from clipper.postprocess.titles import PLATFORM_LABEL, credit_text, streamer_name, suggest
from clipper.postprocess.vertical import RenderError, RenderPlan, probe_media, render_plan

LAYOUTS = ("auto", "stack", "follow", "blur", "center")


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


def clip_files(clip: Path) -> list[Path]:
    """Tudo que pertence ao corte (original, verticais, capas, legendas…), menos o `.json` com as notas."""
    stem = clip.stem
    out = []
    for p in clip.parent.iterdir():
        if p.is_file() and p != meta_path(clip) and (p.name.startswith(stem + ".") or p.name.startswith(stem + "_")):
            out.append(p)
    return out


def purge_clip(clip: Path) -> int:
    """Apaga os arquivos do corte descartado e devolve os bytes liberados. O `.json` fica (calibração).

    Arquivo preso (ex.: o vídeo ainda renderizando no Windows) fica para a próxima limpeza.
    """
    freed = 0
    for p in clip_files(clip):
        try:
            n = p.stat().st_size
            p.unlink()
            freed += n
        except OSError:
            continue
    return freed


def write_meta(clip: Path, meta: dict) -> None:
    """Escrita atômica (o revisor pode estar lendo ao mesmo tempo)."""
    p = meta_path(clip)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def _words(meta: dict) -> list[W_]:
    if meta.get("palavras"):
        return [W_(float(a), float(b), str(t)) for a, b, t in meta["palavras"]]
    blocos = meta.get("legenda_blocos") or []  # clipes do MVP: só blocos
    return words_from_lines(blocos, [str(b[2]) for b in blocos])


def _peak(meta: dict, duration: float) -> float:
    if meta.get("pico_ms") and meta.get("inicio_ms"):
        return max(0.0, min(duration, (meta["pico_ms"] - meta["inicio_ms"]) / 1000))
    if meta.get("gatilho") == "auto":
        return max(0.0, duration - 10.0)
    if meta.get("gatilho") == "manual":
        return max(0.0, duration - 5.0)
    return duration * 0.7


VERSION_LABELS = {"stack": "Câmera em cima", "follow": "Tela cheia no rosto", "blur": "Fundo desfocado",
                  "center": "Centro"}


def variant_path(clip: Path, name: str) -> Path:
    """Arquivo de cada versão: a principal é `<clipe>_vertical.mp4`, as outras `<clipe>_vertical_<nome>.mp4`."""
    return clip.with_name(f"{clip.stem}_vertical.mp4" if name == "principal" else f"{clip.stem}_vertical_{name}.mp4")


def _render(clip: Path, meta: dict, words: list[W_], plano: dict) -> dict:
    """Roda o(s) vertical(is) com o plano e atualiza o meta (pronto ou erro).

    `versoes` da marca: ambas → versão principal (câmera em cima, se houver facecam) + fundo desfocado.
    """
    style = load_style()
    credito = meta.get("credito") or credit_text(meta.get("streamer", ""), meta.get("plataforma", ""))
    t0 = time.time()

    def run(out: Path, layout: str) -> dict:
        return render_plan(clip, out, RenderPlan(
            credit=credito, words=words, start=plano["inicio"], end=plano["fim"], hook=plano.get("gancho") or None,
            layout=layout, style=style, emojis=plano.get("emojis"), cut_pauses=plano.get("pausas"),
            captions=plano.get("legenda"), subtitle=plano.get("subtitulo") or None, chat=meta.get("chat"),
            show_chat=plano.get("chat")))

    escolhido = plano.get("layout", "auto")  # escolha do editor vale mais que o padrão da marca
    primary_layout = "blur" if (style.versoes == "desfocado" and escolhido == "auto") else escolhido
    vertical = variant_path(clip, "principal")
    try:
        info = run(vertical, primary_layout)
        versoes = [{"nome": "principal", "layout": info["layout"],
                    "rotulo": VERSION_LABELS.get(info["layout"], info["layout"]), "arquivo": str(vertical)}]
        extra = variant_path(clip, "blur")
        if style.versoes == "ambas" and info["layout"] != "blur":
            run(extra, "blur")
            versoes.append({"nome": "blur", "layout": "blur", "rotulo": VERSION_LABELS["blur"], "arquivo": str(extra)})
        elif extra.exists():
            extra.unlink()  # sobrou de um render anterior com outra configuração
    except RenderError as e:
        # guarda a fala (já traduzida, se for o caso) e o plano: "Refazer vídeo" parte daqui, sem perder a legenda
        meta.update({"estado": "erro", "erro": str(e), "plano": plano,
                     "palavras": [[round(w.start, 3), round(w.end, 3), w.text] for w in words]})
        write_meta(clip, meta)
        return meta
    inside = [w for w in words if plano["inicio"] <= w.start < plano["fim"]]
    transcript = " ".join(w.text for w in inside)
    meta.update({
        "estado": "pronto", "vertical": str(vertical), "versoes": versoes, "credito": credito,
        "transcricao": transcript, "palavras": [[round(w.start, 3), round(w.end, 3), w.text] for w in words],
        "legenda_blocos": blocks_of(inside, style), "legendas": len(inside), "plano": plano, "render": info,
        "layout": info["layout"], "render_s": round(time.time() - t0, 1),
    })
    sug = suggest(meta.get("streamer", ""), meta.get("plataforma", ""), meta.get("origem", ""), transcript)
    cur_meta = meta.get("curadoria") or {}
    from clipper.postprocess import viral

    kind = cur_meta.get("momento") or None
    nome = streamer_name(meta.get("streamer", ""))
    por_ia = cur_meta.get("fonte") not in (None, "regras")
    ia_title = str(cur_meta.get("titulo") or "").strip() if por_ia else ""
    # Com título da IA, as alternativas são neutras: os títulos prontos de um tipo ("chorou de rir") só entram
    # quando não há IA, e o tipo vem da fala (viral.classify), não do "KKKK" do chat (22/11).
    alternativas = viral.titles_for(None if ia_title else kind, nome)
    sug["titulos"] = list(dict.fromkeys(([ia_title] if ia_title else []) + alternativas))
    pergunta = (str(cur_meta.get("pergunta") or "").strip()
                or viral.question_from_post(str(cur_meta.get("post") or ""))) if por_ia else ""
    textos = viral.post_texts(nome, PLATFORM_LABEL.get(meta.get("plataforma", ""), meta.get("plataforma", "")),
                              meta.get("origem", ""), None if ia_title and not pergunta else kind,
                              sug["titulos"][0], pergunta=pergunta,
                              contexto=str(cur_meta.get("contexto") or "") if por_ia else "",
                              tags=cur_meta.get("tags") if por_ia else None)
    sug["descricao"] = textos["youtube"]
    sug["legenda_tiktok"] = textos["tiktok"]
    sug["hashtags"] = viral.hashtags(nome, "tiktok")
    meta.update(sug)
    if style.capa:
        try:
            meta["capas"] = make_covers(clip, meta, plano)
        except Exception as e:  # noqa: BLE001 — sem capa é melhor que sem corte
            meta["aviso_capa"] = str(e)[:200]
    write_meta(clip, meta)
    return meta


def make_covers(clip: Path, meta: dict, plano: dict) -> dict:
    """Capa no estilo KaBuM: o próprio quadro do vertical (rosto + título branco), no momento de rosto mais nítido
    e expressivo, fora da abertura e do zoom. Sem título fixo no vídeo, usa a capa montada (thumbnail.py)."""
    import subprocess

    from clipper.postprocess import thumbnail
    from clipper.tools import ffmpeg_path

    vertical = Path(meta.get("vertical") or variant_path(clip, "principal"))
    info = meta.get("render") or {}
    if vertical.exists() and info.get("titulo_fixo"):
        dur = float(info.get("duracao_s") or 0) or 10.0
        lo, hi = (0.9 if info.get("aviso_spoiler") else 0.3), max(1.0, dur - 0.5)
        shot = thumbnail.pick_shot(vertical, lo, hi, samples=20)
        t = shot.t
        zs = info.get("zooms") or ([info["zoom_reacao"]] if info.get("zoom_reacao") else [])
        z = next((z for z in zs if z[0] - 0.2 <= t <= z[1] + 0.2), None)
        if z and info.get("zoom_modo", "tela_cheia") == "tela_cheia":   # o zoom não tem título: pega um pouco antes
            t = max(lo, z[0] - 0.8)
        out = vertical.with_suffix(".capa_vertical.jpg")
        r = subprocess.run([ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}",
                            "-i", str(vertical), "-frames:v", "1", "-q:v", "2", str(out)],
                           capture_output=True, timeout=60)
        if r.returncode == 0 and out.exists():
            return {"tiktok": str(out), "youtube": str(out), "tempo_s": round(t, 2)}
    from clipper.postprocess.captions import is_keyword
    from clipper.postprocess.vertical import choose_layout_full

    _, _, area = choose_layout_full(clip)
    a = (area.x, area.y, area.w, area.h) if area else None
    texto = (plano.get("capa") or plano.get("gancho") or (meta.get("curadoria") or {}).get("titulo")
             or streamer_name(meta.get("streamer", ""))).strip()
    return thumbnail.make_thumbnails(clip, plano["inicio"], plano["fim"], texto,
                                     streamer_name(meta.get("streamer", "")), meta.get("plataforma", ""),
                                     variant_path(clip, "principal").with_suffix(""), area=a, keyword=is_keyword)


def process_clip(clip: Path, label: str, platform: str, source_url: str, whisper_model: str = "small",
                 language: str | None = "pt", layout: str = "auto") -> dict:
    meta = read_meta(clip)
    if language is None:  # refazer: usa o idioma gravado no clipe
        language = meta.get("idioma") or "pt"
    for k in ("decisao", "titulo", "aprovado_em", "decidido_ms", "erro", "aviso_legenda", "legenda_editada",
              "traducao", "aviso_traducao", "transcricao_original"):
        meta.pop(k, None)  # vertical refeito volta para a fila de aprovação
    meta.update({"streamer": label, "plataforma": platform, "origem": source_url, "estado": "renderizando"})
    write_meta(clip, meta)
    style = load_style()
    t0 = time.time()
    words: list[W_] = []
    if transcriber.available():
        try:
            words = [W_(w.start, w.end, w.text) for w in transcriber.transcribe(clip, whisper_model, language)]
        except Exception as e:  # noqa: BLE001 — sem legenda é melhor que sem clipe
            meta["aviso_legenda"] = str(e)[:300]
    else:
        meta["aviso_legenda"] = "faster-whisper não instalado: clipe sem legenda"
    lang = (language or "pt").lower()[:2]
    traduzir = lang != "pt" and bool(words)
    if traduzir:  # spec 008: live em outro idioma → legenda em pt-BR
        from clipper.postprocess import translate

        meta["transcricao_original"] = " ".join(w.text for w in words)
        tr = translate.translate_words(words, lang)
        if tr:
            words = tr
            meta["traducao"] = {"de": lang, "via": translate.status()["via"]}
            meta.pop("aviso_traducao", None)
        else:
            meta.pop("traducao", None)
            meta["aviso_traducao"] = ("Legenda ficou no idioma original: nenhuma IA para traduzir. Instale o Ollama "
                                      "(veja Sistema) ou configure ANTHROPIC_API_KEY.")
    meta["idioma"] = lang
    t1 = time.time()
    duration, _ = probe_media(clip)
    from clipper.postprocess.viral import chat_texts

    cur = curate(words, duration, _peak(meta, duration), signal=meta.get("nota"), gatilho=meta.get("gatilho"),
                 nome=streamer_name(label), min_dur=style.duracao_min, max_dur=style.duracao_max,
                 smart=style.corte_inteligente, chat=chat_texts(meta.get("chat")))
    meta.update({"credito": credit_text(label, platform), "modelo_legenda": whisper_model,
                 "transcricao_s": round(t1 - t0, 1), "curadoria": cur.to_meta(), "nota_viral": cur.nota,
                 "duracao_original_s": round(duration, 2)})
    plano = {"inicio": cur.start, "fim": cur.end, "gancho": cur.gancho, "subtitulo": cur.subtitulo, "layout": layout,
             "emojis": style.emojis, "pausas": style.tirar_pausas, "chat": style.chat,
             "legenda": True if lang != "pt" else style.legenda}  # outro idioma: legenda sempre
    out = _render(clip, meta, words, plano)
    if cur.post and out.get("estado") == "pronto":
        out["descricao"] = f"{cur.post}\n\n{out.get('descricao', '')}"
        write_meta(clip, out)
    return out


def apply_edits(clip: Path, edits: dict) -> dict:
    """Editor da revisão: janela, gancho, texto da legenda, layout, emojis e pausas → novo vertical."""
    meta = read_meta(clip)
    duration = float(meta.get("duracao_original_s") or probe_media(clip)[0])
    plano = dict(meta.get("plano") or {"inicio": 0.0, "fim": duration, "gancho": "", "layout": "auto",
                                       "emojis": None, "pausas": None})
    words = _words(meta)
    if "inicio" in edits or "fim" in edits:
        ini = float(edits.get("inicio", plano["inicio"]))
        fim = float(edits.get("fim", plano["fim"]))
        ini, fim = max(0.0, min(ini, duration)), max(0.0, min(fim, duration))
        if fim - ini < 1.0:
            raise ValueError("o fim precisa ser pelo menos 1 s depois do início")
        plano["inicio"], plano["fim"] = round(ini, 2), round(fim, 2)
    if "blocos" in edits:  # editor com tempo: [[início, fim, texto], ...] em segundos do clipe original
        blocos = []
        for b in edits["blocos"]:
            ini, fim, txt = float(b[0]), float(b[1]), str(b[2]).strip()
            if not txt:
                continue
            ini = max(plano["inicio"], min(ini, plano["fim"]))
            fim = max(ini + 0.2, min(fim, plano["fim"]))
            blocos.append([ini, fim, txt])
        blocos.sort(key=lambda b: b[0])
        before = [w for w in words if w.start < plano["inicio"]]
        after = [w for w in words if w.start >= plano["fim"]]
        words = before + (words_from_lines(blocos, [b[2] for b in blocos]) if blocos else []) + after
        meta["legenda_editada"] = True
    elif "linhas" in edits:
        inside = [w for w in words if plano["inicio"] <= w.start < plano["fim"]]
        before = [w for w in words if w.start < plano["inicio"]]
        after = [w for w in words if w.start >= plano["fim"]]
        lines = [str(x) for x in edits["linhas"]]
        if inside:  # mesmos blocos que o editor mostrou (uma linha por bloco)
            new = words_from_lines(blocks_of(inside, load_style()), lines)
        else:  # não havia fala: espalha o texto pela janela
            new = words_from_lines([[plano["inicio"], plano["fim"], ""]], [" ".join(lines)])
        words = before + new + after
        meta["legenda_editada"] = True
    if "gancho" in edits:
        plano["gancho"] = str(edits["gancho"]).strip()[:80]
    if "capa" in edits:
        plano["capa"] = str(edits["capa"]).strip()[:80]
    if "subtitulo" in edits:
        plano["subtitulo"] = str(edits["subtitulo"]).strip().strip("()")[:40]
    if edits.get("layout") in LAYOUTS:
        plano["layout"] = edits["layout"]
    for k in ("emojis", "pausas", "legenda", "chat"):
        if k in edits and isinstance(edits[k], bool):
            plano[k] = edits[k]
    meta.update({"estado": "renderizando"})
    meta.pop("erro", None)
    write_meta(clip, meta)
    return _render(clip, meta, words, plano)


def apply_caption_edits(clip: Path, lines: list[str]) -> dict:
    """Compatível com a revisão do MVP: só o texto da legenda."""
    return apply_edits(clip, {"linhas": lines})
