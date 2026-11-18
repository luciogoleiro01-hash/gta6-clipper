"""US1c — tela da vigia e orçamento de cota do YouTube."""

from clipper.cli import _auto_search_every, _print_watchlist
from clipper.discovery.watchlist import ChannelStatus, WatchEntry, Watchlist


def test_quota_budget_fits_daily_limit() -> None:
    # só busca mundial: ~15 min, com 5% de folga na cota
    only = _auto_search_every(1, 0, 300)
    assert 900 <= only <= 960 and 101 * 86_400 / only <= 9_500
    # mundo + Brasil + vigia com 10 canais a cada 5 min (11 unidades)
    every = _auto_search_every(2, 11, 300)
    per_day = 202 * 86_400 / every + 11 * 86_400 / 300
    assert per_day <= 10_000 and every < 3600


def test_watchlist_screen(capsys) -> None:  # type: ignore[no-untyped-def]
    wl = Watchlist([
        WatchEntry(nome="Alanzoka", twitch=["alanzoka"], permissao_clipar="nao"),
        WatchEntry(nome="Davy Jones", youtube=["UC1", "UC2"], twitch=["davyjones", "davyjonesbr"]),
    ])
    st = {
        ("twitch", "alanzoka"): ChannelStatus("twitch", "alanzoka", "live", True, 41000, url="https://t/alanzoka"),
        ("youtube", "UC1"): ChannelStatus("youtube", "UC1", "offline"),
        ("youtube", "UC2"): ChannelStatus("youtube", "UC2", "scheduled", True, scheduled_ms=1794999600000,
                                          url="https://y/sched"),
        ("twitch", "davyjones"): ChannelStatus("twitch", "davyjones", "offline"),
        ("twitch", "davyjonesbr"): ChannelStatus("twitch", "davyjonesbr", "not_found"),
    }
    _print_watchlist(wl, st, wl.update(st))
    out = capsys.readouterr().out
    assert "Alanzoka [NÃO CLIPAR]" in out and "AO VIVO EM GTA VI · 41.0k" in out
    assert "AGENDADA 18/11" in out and "(GTA VI)" in out and "https://y/sched" in out
    assert "não encontrado: Twitch davyjonesbr" in out
    assert "\a*** Alanzoka ENTROU AO VIVO EM GTA VI no Twitch" in out and "NÃO CLIPAR" in out


def test_windows_helpers_are_noops_elsewhere() -> None:
    import os

    from clipper.tools import disable_console_quick_edit, kill_children_on_exit

    if os.name != "nt":
        assert disable_console_quick_edit() is False and kill_children_on_exit() is False
