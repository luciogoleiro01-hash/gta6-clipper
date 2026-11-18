"""Títulos e textos no padrão viral (pesquisa de 18/11)."""

from __future__ import annotations

from clipper.postprocess import viral


def test_classify_uses_speech_and_chat() -> None:
    assert viral.classify(["olha o mapa dessa cidade"])[0] == "mapa"
    assert viral.classify(["mano"], chat=["KKKKKKK", "kkkkk", "KEKW"])[0] == "risada"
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
