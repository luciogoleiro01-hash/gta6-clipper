"""Spec 008: idioma por streamer e legenda traduzida para pt-BR."""

from __future__ import annotations

import json
from pathlib import Path

from clipper.discovery.watchlist import ChannelStatus, WatchEntry, load_watchlist, norm_idioma
from clipper.postprocess import translate
from clipper.postprocess.captions import W_


def _words(text: str, start: float = 0.0, step: float = 0.3) -> list[W_]:
    out, t = [], start
    for tok in text.split():
        out.append(W_(t, t + step - 0.05, tok))
        t += step
    return out


def test_norm_idioma() -> None:
    assert norm_idioma(None) == "pt" and norm_idioma("EN") == "en" and norm_idioma("en-US") == "en"
    assert norm_idioma("jp") == "pt"


def test_watchlist_reads_idioma(tmp_path: Path) -> None:
    p = tmp_path / "v.yaml"
    p.write_text("streamers:\n  - nome: Speed\n    youtube: [UCWsDFcIhY2DBi3GB5uykGXA]\n    idioma: en\n"
                 "  - nome: Alan\n    twitch: [alanzoka]\n", encoding="utf-8")
    es = load_watchlist(p)
    assert [e.idioma for e in es] == ["en", "pt"]


def test_target_carries_language() -> None:
    from clipper.live import pick_targets

    e = WatchEntry(nome="Speed", youtube=["UCWsDFcIhY2DBi3GB5uykGXA"], idioma="en")
    st = {("youtube", "UCWsDFcIhY2DBi3GB5uykGXA"): ChannelStatus("youtube", "UCWsDFcIhY2DBi3GB5uykGXA", "live", True,
                                                                  viewers=900, url="https://youtu.be/x")}
    assert pick_targets([e], st)[0].language == "en"


def test_validate_streamer_keeps_idioma() -> None:
    from clipper.panel import validate_streamer

    assert validate_streamer({"nome": "S", "youtube": ["UCWsDFcIhY2DBi3GB5uykGXA"], "idioma": "en"})["idioma"] == "en"
    assert "idioma" not in validate_streamer({"nome": "A", "twitch": ["alanzoka"], "idioma": "pt"})


def test_phrases_split_long_sentences() -> None:
    ws = _words(" ".join(f"w{i}" for i in range(30)))
    ph = translate.phrases(ws)
    assert all(len(p) <= translate.MAX_PALAVRAS for p in ph) and sum(len(p) for p in ph) == 30


def test_translate_words_keeps_phrase_timing(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    ws = _words("bro what is that.", 1.0) + _words("no way bro!", 5.0)
    seen = {}

    def fake(prompt, kind, timeout=0, max_tokens=0):  # type: ignore[no-untyped-def]
        seen["prompt"] = prompt
        return json.dumps({"linhas": ["mano, que isso?", "não acredito, mano!"]})

    monkeypatch.setattr(translate, "ask_llm", fake)
    out = translate.translate_words(ws, "en", kind="ollama")
    assert out is not None
    assert " ".join(w.text for w in out) == "mano, que isso? não acredito, mano!"
    assert out[0].start == 1.0 and out[-1].end <= 5.0 + 3 * 0.3
    assert all(w.start >= 5.0 for w in out[3:])          # 2ª frase fica no tempo da 2ª fala
    assert "inglês" in seen["prompt"] and "2 linhas" in seen["prompt"]


def test_translate_wrong_count_or_no_ai_returns_none(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    ws = _words("bro what.", 0) + _words("no way!", 3)
    monkeypatch.setattr(translate, "ask_llm", lambda *a, **k: '{"linhas": ["só uma"]}')
    assert translate.translate_words(ws, "en", kind="claude") is None
    assert translate.translate_words(ws, "en", kind="regras") is None


def test_process_clip_translates_and_forces_captions(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from clipper.postprocess import job, transcriber

    clip = tmp_path / "speed.mp4"
    clip.write_bytes(b"x")
    monkeypatch.setattr(transcriber, "available", lambda: True)
    got_lang = {}

    def fake_tr(path, model, language):  # type: ignore[no-untyped-def]
        got_lang["l"] = language
        return _words("bro what is that.", 2.0)

    monkeypatch.setattr(transcriber, "transcribe", fake_tr)
    pt = [W_(2.0, 2.5, "mano"), W_(2.5, 3.0, "que"), W_(3.0, 3.4, "isso?")]
    monkeypatch.setattr(translate, "translate_words", lambda words, src, kind=None: pt)
    monkeypatch.setattr(translate, "status", lambda: {"disponivel": True, "via": "Ollama no PC"})
    monkeypatch.setattr(job, "probe_media", lambda p: (20.0, None))
    captured = {}

    def fake_render(c, meta, words, plano):  # type: ignore[no-untyped-def]
        captured.update(meta=meta, words=words, plano=plano)
        return {"estado": "pronto"}

    monkeypatch.setattr(job, "_render", fake_render)
    job.process_clip(clip, "IShowSpeed (YouTube)", "youtube", "https://youtu.be/x", language="en")
    assert got_lang["l"] == "en"
    assert [w.text for w in captured["words"]] == ["mano", "que", "isso?"]
    assert captured["plano"]["legenda"] is True
    assert captured["meta"]["traducao"] == {"de": "en", "via": "Ollama no PC"}
    assert captured["meta"]["transcricao_original"].startswith("bro what")
    assert captured["meta"]["idioma"] == "en"


def test_process_clip_without_ai_keeps_original_with_warning(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from clipper.postprocess import job, transcriber

    clip = tmp_path / "speed.mp4"
    clip.write_bytes(b"x")
    monkeypatch.setattr(transcriber, "available", lambda: True)
    monkeypatch.setattr(transcriber, "transcribe", lambda *a: _words("no way bro!", 1.0))
    monkeypatch.setattr(translate, "translate_words", lambda *a, **k: None)
    monkeypatch.setattr(job, "probe_media", lambda p: (20.0, None))
    captured = {}
    monkeypatch.setattr(job, "_render", lambda c, m, w, p: captured.update(meta=m, words=w, plano=p) or {})
    job.process_clip(clip, "IShowSpeed (YouTube)", "youtube", "u", language="en")
    assert [w.text for w in captured["words"]] == ["no", "way", "bro!"]
    assert "Ollama" in captured["meta"]["aviso_traducao"] and "traducao" not in captured["meta"]


def test_translate_retries_when_local_model_miscounts(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from clipper.postprocess import translate

    replies = iter(['{"linhas": ["só uma"]}', "", '{"linhas": ["caraca", "mano"]}'])
    monkeypatch.setattr(translate, "ask_llm", lambda *a, **k: next(replies))
    assert translate.translate_lines(["wow", "bro"], "en", "ollama") == ["caraca", "mano"]


def test_slow_ollama_still_detected(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import httpx

    from clipper.postprocess import curation

    calls = []

    class R:
        def json(self) -> dict:
            return {"models": [{"name": "qwen2.5:7b"}]}

    def get(url, timeout):  # type: ignore[no-untyped-def]
        calls.append(timeout)
        if len(calls) == 1:
            raise httpx.ReadTimeout("ocupado")
        return R()

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.delenv("OLLAMA_MODELO", raising=False)
    assert curation._ollama_model() == "qwen2.5:7b" and calls[0] > 1.0


def test_newest_downloaded_model_is_not_picked_by_accident(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import httpx

    from clipper.postprocess import curation

    class R:
        def json(self) -> dict:
            return {"models": [{"name": "qwen3:14b"}, {"name": "qwen2.5:7b"}]}   # o Ollama lista o mais novo 1º

    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    monkeypatch.delenv("OLLAMA_MODELO", raising=False)
    assert curation._ollama_model() == "qwen2.5:7b"
    monkeypatch.setenv("OLLAMA_MODELO", "qwen3:14b")
    assert curation._ollama_model() == "qwen3:14b"
    assert curation._pensa("qwen3:14b") and not curation._pensa("qwen2.5:7b")
