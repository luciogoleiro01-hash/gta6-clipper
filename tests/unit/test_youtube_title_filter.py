"""US1b.2 — filtro de título do YouTube. Casos reais do ranking de 17/11/2026."""

import pytest

from clipper.discovery.youtube import is_gta6_title

KEEP = [
    "I GOT GTA 6🌴ANKIT BAIYANPURIA vs RACHITROO 🌴RACKATHON 2 🌴",
    "WorldTour Miami - Grand Theft Auto VI Launch Week #InviteOnly",
    "GTA 6 için 24 Saat Konsol Oyun Dükkan Yayın Hazırlığı [NPC]",
    "QUEDA 1 DIA PARA GTA 6 - Nuevas Capturas, Ultimo Martes | LAN",
    "First Ever 100% Speedrun! GTA VI TOMORROW 11:00 AM UK!",
    "GTA 6: GAMEPLAY MARATHON + COUNTDOWN (GRAND THEFT AUTO VI)",
    "🔴 GTA 6 Countdown LIVE | Grand Theft Auto VI Release Date",
    "GTA6 AO VIVO - PRIMEIRA HORA",
    "gta vi gameplay pt-br",
    "GTA 6 VICE CITY AO VIVO",  # Vice City é o cenário do GTA VI, não é outro jogo
]

DROP = [
    "Gta v Panther live #shorts  #gtav  #shortsfeed  #gta6",  # só hashtag
    "🔴LIVE ➡️ GTA 6 AMANHÃ E VÍDEOS NO CANAL ➡️ !loja ➡️ GTA 5 RP",  # joga GTA 5
    "GTA 6 വന്നു.! LAST GTA 5 LIVE STREAM",
    "MABAR BARENG VIEWERS GTA 5 ONLINE ENHANCED PC SEBELUM GTA 6",
    "1 ДЕНЬ ДО GTA 6 | ФИНАЛ GTA SAN ANDREAS | Прохождение",
    "Minecraft live #gta6 #gtavi",
    "GTA V RP antes do GTA 6",
    "GTA Online grind until GTA VI",
]


@pytest.mark.parametrize("title", KEEP)
def test_keeps_gta6_streams(title: str) -> None:
    assert is_gta6_title(title)


@pytest.mark.parametrize("title", DROP)
def test_drops_false_positives(title: str) -> None:
    assert not is_gta6_title(title)


def test_strict_off_keeps_mixed_titles() -> None:
    assert is_gta6_title("GTA 6 AMANHÃ ➡️ GTA 5 RP", strict=False)
    assert not is_gta6_title("Minecraft #gta6", strict=False)  # hashtag nunca conta
