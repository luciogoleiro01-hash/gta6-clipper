"""US1b — top Brasil (lives em português) e detecção de idioma."""

import pytest

from clipper.discovery.models import LiveStream, guess_lang_from_title, short_lang
from clipper.discovery.ranking import rank


@pytest.mark.parametrize(("value", "expected"), [
    ("pt-BR", "pt"), ("pt", "pt"), ("Portuguese", "pt"), ("en-US", "en"),
    ("zxx", None), ("und", None), ("", None), (None, None),
])
def test_short_lang(value: str | None, expected: str | None) -> None:
    assert short_lang(value) == expected


@pytest.mark.parametrize("title", [
    "🔴 GTA 6 AO VIVO - PRIMEIRA HORA DE JOGO",
    "JOGANDO GTA 6 COM OS INSCRITOS | lançamento hoje",
    "GTA VI chegou!! zerando a história ao vivo",
])
def test_guess_pt(title: str) -> None:
    assert guess_lang_from_title(title) == "pt"


@pytest.mark.parametrize("title", [
    "QUEDA 1 DIA PARA GTA 6 - Nuevas Capturas, Ultimo Martes",  # espanhol
    "GTA 6: GAMEPLAY MARATHON + COUNTDOWN",
    "GTA 6 için 24 Saat Konsol Oyun Dükkan",
    "GTA 6",  # sem pista nenhuma
])
def test_guess_not_pt(title: str) -> None:
    assert guess_lang_from_title(title) is None


def _s(platform: str, url: str, viewers: int, lang: str | None) -> LiveStream:
    return LiveStream(platform=platform, channel_id=url, login=url, display_name=url, title="GTA 6",
                      viewers=viewers, url=url, language=lang)


class Src:
    def __init__(self, name: str, streams: list[LiveStream]) -> None:
        self.platform = name.split("-")[0]
        self.name = name
        self._streams = streams

    async def top(self, limit: int) -> list[LiveStream]:
        return self._streams


async def test_world_and_brasil_from_same_round_with_dedupe() -> None:
    result = await rank([
        Src("twitch", [_s("twitch", "t/en", 9000, "en"), _s("twitch", "t/br", 800, "pt")]),
        Src("youtube", [_s("youtube", "y/1", 3000, "hi"), _s("youtube", "y/br", 1500, "pt")]),
        # a busca Brasil traz de novo a y/br (duplicada) e uma live pequena em pt
        Src("youtube-br", [_s("youtube", "y/br", 1500, "pt"), _s("youtube", "y/br2", 90, "pt")]),
    ], limit=3)
    assert [s.url for s in result.streams] == ["t/en", "y/1", "y/br"]  # mundo, sem filtro
    assert [s.url for s in result.top_language("pt", 10)] == ["y/br", "t/br", "y/br2"]
    assert set(result.per_platform) == {"twitch", "youtube", "youtube-br"}
    assert len(result.all_streams) == 5  # y/br contada uma vez só
