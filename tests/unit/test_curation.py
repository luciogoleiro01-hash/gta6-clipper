"""T204 — janela inteligente, nota local, gancho e IA opcional (com falhas)."""

from __future__ import annotations

import pytest

from clipper.postprocess import curation
from clipper.postprocess.captions import W_
from clipper.postprocess.curation import curate, local_hook, local_score, parse_json_loose, smart_window


def _speech() -> list[W_]:
    """35 s: conversa, pausa, 'é então' + frase, o lance (~20 s) e a reação; pico do chat em 25 s."""
    out: list[W_] = []
    t = 0.5
    for txt in ["a", "gente", "tá", "indo", "pro", "banco", "agora"]:
        out.append(W_(t, t + 0.3, txt))
        t += 0.35
    t = 8.0
    for txt in ["é", "então", "olha", "isso", "aqui", "mano,", "a", "polícia", "chegou"]:
        out.append(W_(t, t + 0.3, txt))
        t += 0.35
    t = 18.0
    for txt in ["não", "não", "não!", "caraca", "mano", "kkkkk", "morri!"]:
        out.append(W_(t, t + 0.3, txt))
        t += 0.4
    t = 27.0
    for txt in ["que", "isso", "véi."]:
        out.append(W_(t, t + 0.3, txt))
        t += 0.35
    out.append(W_(31.0, 31.3, "bom"))
    return out


def test_window_starts_on_sentence_without_filler_and_ends_after_reaction() -> None:
    w = _speech()
    s, e, notes = smart_window(w, 35.0, peak=25.0)
    assert 8.6 <= s <= 8.7                     # "olha", depois de pular "é então" (sem cortar o "então")
    assert any("enrolação" in n for n in notes)
    assert abs(e - 28.5) < 0.02                 # fim de "véi." + 0,5 s
    assert e - s >= 15.0 - 1e-6
    s2, e2, _ = smart_window([], 35.0, 25.0)
    assert (s2, e2) == (0.0, 35.0)


def test_score_rewards_reaction_and_penalizes_silence() -> None:
    w = _speech()
    good, why = local_score(w, 9.7, 28.6, signal=0.9, gatilho="auto")
    quiet, why_q = local_score(w[:3], 0.0, 30.0, signal=0.6, gatilho="auto")
    assert good > quiet and 1 <= quiet <= 99 and good <= 99
    assert any("reação" in m for m in why) and "quase sem fala" in why_q
    assert local_score(w, 9.7, 28.6, None, "manual")[1][0] == "você marcou na hora"


def test_hook_is_strong_sentence_uppercase() -> None:
    hook = local_hook(_speech(), 9.7, 28.6, "Gaules")
    assert hook == hook.upper() and len(hook) <= 45 and ("CARACA" in hook or "POLÍCIA" in hook)
    assert local_hook([], 0, 10, "Gaules") == "GAULES NÃO ACREDITOU NISSO"
    fraca = [W_(i * 0.3, i * 0.3 + 0.3, t) for i, t in enumerate(["graças", "a", "Deus", "vamos", "voltar"])]
    assert local_hook(fraca, 0, 10, "Gaules") == "GAULES NÃO ACREDITOU NISSO"  # frase sem força não vira gancho


def test_parse_json_loose() -> None:
    assert parse_json_loose('```json\n{"nota": 80, "fim": 30,}\n```') == {"nota": 80, "fim": 30}
    assert parse_json_loose("nada aqui") is None


def test_llm_used_when_available_and_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    w = _speech()
    monkeypatch.setattr(curation, "provider", lambda: "claude")
    monkeypatch.setattr(curation, "ask_llm", lambda p, k: '{"nota": 95, "inicio": 15, "fim": 33, '
                        '"gancho": "ele morreu pra polícia", "porque": "reação forte", "post": "x #gta6"}')
    c = curate(w, 35.0, 25.0, signal=0.8, gatilho="auto", nome="Gaules")
    assert c.fonte == "claude" and (c.start, c.end) == (15.0, 33.0) and c.gancho == "ELE MORREU PRA POLÍCIA"
    assert c.motivos[0] == "IA: reação forte" and 60 <= c.nota <= 99
    monkeypatch.setattr(curation, "ask_llm", lambda p, k: None)
    c2 = curate(w, 35.0, 25.0, signal=0.8, gatilho="auto", nome="Gaules")
    assert c2.fonte == "regras" and any("não respondeu" in m for m in c2.motivos)
    monkeypatch.setattr(curation, "ask_llm", lambda p, k: '{"nota": 90, "inicio": 0, "fim": 2}')
    c3 = curate(w, 35.0, 25.0, nome="Gaules")
    assert c3.end - c3.start >= 15 - 1e-6  # janela absurda da IA é ignorada


def test_provider_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CURADORIA", "desligada")
    assert curation.provider() == "regras"
    monkeypatch.setenv("CURADORIA", "auto")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert curation.provider() == "claude"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.setattr(curation, "_ollama_model", lambda: None)
    assert curation.provider() == "regras"
