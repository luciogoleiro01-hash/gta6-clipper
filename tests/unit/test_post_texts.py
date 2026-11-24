"""Spec 015 — título e descrição no formato que funcionou no canal (T1501–T1503).

Referência: o Short de 1,4 mil views do canal (19/11), escrito à mão:
  "Alanzoka foi PERSEGUIDO por um URSO no GTA 6 😱🐻"
  contexto com suspense · pergunta + "Comenta aí 👇" · "Se inscreva…" · "🎮 Créditos" · 2 linhas de hashtags.
"""

from __future__ import annotations

from clipper.posting import default_texts
from clipper.postprocess import viral

CTX = "O Alanzoka só queria explorar Leonida… até um URSO aparecer do nada 🐻💨"
Q = "Você correria ou enfrentaria?"


def _t(**kw: object) -> dict:
    return viral.post_texts("Alanzoka", "Twitch", "https://www.twitch.tv/alanzoka", None,
                            "Alanzoka foi PERSEGUIDO por um URSO no GTA 6 😱🐻", **kw)


def test_youtube_description_follows_the_winner() -> None:
    yt = _t(pergunta=Q, contexto=CTX, tags=["urso", "engraçado"])["youtube"].splitlines()
    assert yt[0] == CTX
    assert yt[1] == f"{Q} Comenta aí 👇"
    assert any(ln.startswith("Se inscreva") for ln in yt)
    assert any(ln.startswith("🎮 Créditos: Alanzoka (Twitch)") and "twitch.tv/alanzoka" in ln for ln in yt)  # Art. III
    tags = [ln for ln in yt if ln.startswith("#")]
    assert tags[0] == "#gta6 #alanzoka #shorts"           # as 3 primeiras aparecem em cima do título
    extra = tags[1].split()
    assert {"#gtavi", "#grandtheftauto6", "#alanzokacortes", "#cortesalanzoka", "#urso", "#engraçado"} <= set(extra)
    assert len(set(tags[0].split() + extra)) <= 15        # mais de 15 o YouTube ignora todas


def test_without_ai_still_has_cta_credit_and_tags() -> None:
    yt = _t()["youtube"]
    assert "Comenta aí 👇" in yt and "Se inscreva" in yt and "Créditos" in yt and "#alanzokacortes" in yt


def test_question_mark_not_doubled() -> None:
    yt = _t(pergunta="Você correria? Comenta aí 👇")["youtube"]
    assert yt.count("Comenta aí") == 1


def test_tiktok_caption_is_short_and_has_five_tags() -> None:
    tk = _t(pergunta=Q, contexto=CTX, tags=["urso"])["tiktok"]
    linhas = tk.splitlines()
    assert linhas[0].startswith("Alanzoka foi PERSEGUIDO") and CTX in tk and "Créditos" in tk
    assert len([w for w in linhas[-1].split() if w.startswith("#")]) == 5
    assert len(tk) <= 2200


def test_youtube_title_gets_streamer_hashtags_while_they_fit() -> None:
    assert viral.youtube_title("Alanzoka CAPOTOU o Corsa no GTA 6 😂🚗", "Alanzoka") == \
        "Alanzoka CAPOTOU o Corsa no GTA 6 😂🚗 #gta6 #alanzoka #cortesalanzoka #gtavi #shorts"
    longo = "x" * 94
    assert viral.youtube_title(longo, "Alanzoka") == longo + " #gta6"            # só o que cabe em 100
    assert len(viral.youtube_title("y" * 80, "Alanzoka")) <= 100
    assert viral.youtube_title("Coringa no GTA 6 #gta6", "Coringa").count("#gta6") == 1


def test_topic_tags_are_cleaned() -> None:
    assert viral.topic_tags(["Urso", "#polícia", "carro rebaixado", "", "gta6", "a"]) == \
        ["#urso", "#polícia", "#carrorebaixado"]


def test_posting_uses_the_youtube_title_and_keeps_both_tag_lines() -> None:
    desc = _t(pergunta=Q, contexto=CTX)["youtube"]
    t = default_texts({"titulo": "Alanzoka CAPOTOU o Corsa no GTA 6 😂🚗", "descricao": desc,
                       "streamer": "Alanzoka (Twitch)"})
    assert "#gta6 #alanzoka #cortesalanzoka" in t["youtube"]["titulo"]
    assert t["youtube"]["descricao"].count("#shorts") == 1


def test_ai_writes_context_question_and_topic_tags(monkeypatch) -> None:  # noqa: ANN001
    from clipper.postprocess import curation
    from clipper.postprocess.transcriber import Word

    words = [Word(i * 0.5, i * 0.5 + 0.4, w) for i, w in enumerate(
        ["mano", "tem", "um", "urso", "atrás", "de", "mim", "corre", "corre", "socorro", "que", "isso"] * 4)]
    pedidos: list[str] = []
    monkeypatch.setattr(curation, "provider", lambda: "ollama")
    monkeypatch.setattr(curation, "ask_llm", lambda p, k: pedidos.append(p) or (
        '{"titulo": "Alanzoka foi PERSEGUIDO por um URSO no GTA 6 😱🐻", "inicio": 0, "fim": 20,'
        ' "contexto": "O Alanzoka só queria explorar Leonida… até um URSO aparecer 🐻💨",'
        ' "pergunta": "Você correria ou enfrentaria?", "tags": ["urso", "#susto"], "post": "x"}'))
    c = curation.curate(words, 24.0, 12.0, signal=0.8, gatilho="auto", nome="Alanzoka")
    assert c.contexto.startswith("O Alanzoka só queria") and c.pergunta == "Você correria ou enfrentaria?"
    assert c.tags == ["urso", "susto"]
    assert "PERSEGUIDO por um URSO" in pedidos[0]          # o exemplo que deu certo vai no pedido
