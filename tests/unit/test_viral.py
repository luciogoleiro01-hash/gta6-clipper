"""Títulos e textos no padrão viral (pesquisa de 18/11)."""

from __future__ import annotations

from clipper.postprocess import viral


def test_classify_uses_speech_and_chat() -> None:
    assert viral.classify(["olha o mapa dessa cidade"])[0] == "mapa"
    assert viral.classify(["mano"], chat=["KKKKKKK", "kkkkk", "KEKW"])[0] is None  # chat rindo ≠ streamer (22/11)
    assert viral.classify(["nada a ver aqui"])[0] is None
    assert viral.classify(["preciso pagar com pix"])[0] == "dinheiro"   # não vira "assalto"


def test_titles_start_with_streamer_and_have_gta6() -> None:
    for kind in list(viral.MOMENTS) + [None]:
        ts = viral.titles_for(kind, "Alanzoka")
        assert ts[0].startswith("Alanzoka") and "GTA 6" in ts[0]
        assert all(len(t) <= 100 for t in ts)
        hook = viral.hook_for(kind, "Alanzoka")
        assert not viral.bad_hook(hook) and hook == hook.upper()


def test_few_hashtags_and_credit_in_post() -> None:
    assert viral.hashtags("Paulinho o LOKO", "youtube") == ["#gta6", "#paulinhooloko", "#shorts"]
    assert len(viral.hashtags("Alanzoka", "tiktok")) == 5
    t = viral.post_texts("Alanzoka", "Twitch", "https://twitch.tv/alanzoka", "risada", "Título")
    assert "Créditos: Alanzoka (Twitch)" in t["youtube"] and "twitch.tv/alanzoka" in t["tiktok"]   # Art. III
    assert t["tiktok"].startswith("Título")


def test_bad_hook_detects_speech_fragments() -> None:
    assert viral.bad_hook("IDADE É SÓ UM NÚMERO MEU BEM 6 7 MANO ELA…")
    assert not viral.bad_hook("ALANZOKA VENDO O MAPA DE GTA 6")


def test_chat_laughing_does_not_make_the_streamer_laugh() -> None:
    """22/11: todo corte virava "chorou de rir" porque o chat sempre manda KKKK."""
    from clipper.postprocess import viral

    chat = ["KKKKKKK", "kkkk", "kkkkk mano", "LUL", "kkkkkkkk"] * 20
    kind, _ = viral.classify(["Qual cor é ideal pra esse tipo de carro, chat?"], chat)
    assert kind == "carro"
    kind, _ = viral.classify(["Vamos fazer isso, estamos aqui agora."], chat)
    assert kind is None
    assert "primeira vez" not in " ".join(viral.titles_for(None, "Coringa")).lower()
    assert viral.hook_for(None, "Coringa") == "CORINGA NO GTA 6"


def test_streamer_laughing_in_speech_still_counts() -> None:
    from clipper.postprocess import viral

    kind, _ = viral.classify(["kkkkkkk eu tô morrendo de rir, mano"], [])
    assert kind == "risada"


def test_chat_topic_counts_only_with_consensus() -> None:
    from clipper.postprocess import viral

    assert viral.classify(["olha isso"], ["policia vindo"] + ["oi"] * 9)[0] is None   # 10%: não
    assert viral.classify(["olha isso"], ["policia vindo"] * 3 + ["oi"] * 7)[0] == "policia"  # 30%: sim


def test_post_uses_the_ai_question() -> None:
    from clipper.postprocess import viral

    q = viral.question_from_post("Coringa tem só 2 dólares? 🤯 Quanto você tem? #gta6 #coringa")
    assert q == "Coringa tem só 2 dólares? 🤯 Quanto você tem?"
    t = viral.post_texts("coringa", "Kick", "https://kick.com/coringa", "risada", "T", pergunta=q)
    assert "ia rir" not in t["youtube"] and q in t["tiktok"]
