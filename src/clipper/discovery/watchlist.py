"""Lista de vigia de streamers (US1c): estado ao vivo por plataforma e alerta ao entrar em GTA VI."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

import yaml

PLATFORM_LABEL = {"twitch": "Twitch", "youtube": "YouTube", "kick": "Kick"}


@dataclass
class ChannelStatus:
    platform: str
    channel: str
    state: str  # live | scheduled | offline | not_found | error
    is_gta6: bool = False
    viewers: int = 0
    title: str = ""
    category: str | None = None
    url: str | None = None
    scheduled_ms: int | None = None
    started_at_ms: int | None = None
    detail: str | None = None

    def to_dict(self) -> dict[str, object]:
        return dict(self.__dict__)


@dataclass
class WatchEntry:
    nome: str
    youtube: list[str] = field(default_factory=list)
    twitch: list[str] = field(default_factory=list)
    kick: list[str] = field(default_factory=list)
    permissao_clipar: str = "verificar"
    nota: str = ""
    prioridade: int = 0   # maior grava primeiro quando as vagas de live acabam (notebook: 2)
    idioma: str = "pt"    # idioma falado na live; diferente de pt → legenda traduzida para pt-BR (spec 008)

    def channels(self) -> list[tuple[str, str]]:
        return ([("youtube", c) for c in self.youtube] + [("twitch", c.lower()) for c in self.twitch]
                + [("kick", c.lower()) for c in self.kick])


def _as_list(v: object) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return [str(x) for x in v]  # type: ignore[union-attr]


def _prio(v: object) -> int:
    """`prioridade`: número (maior = antes) ou alta/normal/baixa."""
    if isinstance(v, str):
        return {"alta": 10, "normal": 0, "baixa": -10}.get(v.strip().lower(), 0)
    try:
        return int(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


IDIOMAS = {"pt": "Português", "en": "Inglês", "es": "Espanhol", "fr": "Francês", "it": "Italiano",
           "de": "Alemão", "ar": "Árabe", "ru": "Russo", "tr": "Turco", "pl": "Polonês", "ko": "Coreano",
           "ja": "Japonês", "zh": "Chinês", "nl": "Holandês"}  # 22/11: o ranking mundial tem lives em várias línguas


def norm_idioma(v: object) -> str:
    t = str(v or "pt").strip().lower()[:2]
    return t if t in IDIOMAS else "pt"


def load_watchlist(path: str | Path) -> list[WatchEntry]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = []
    for raw in data.get("streamers") or []:
        perm = str(raw.get("permissao_clipar", "verificar")).strip().lower()
        if perm not in {"sim", "nao", "verificar"}:
            perm = "verificar"
        out.append(WatchEntry(
            nome=str(raw["nome"]),
            youtube=_as_list(raw.get("youtube")),
            twitch=_as_list(raw.get("twitch")),
            kick=_as_list(raw.get("kick")),
            permissao_clipar=perm,
            nota=str(raw.get("nota") or ""),
            prioridade=_prio(raw.get("prioridade")),
            idioma=norm_idioma(raw.get("idioma")),
        ))
    return out


class Watchlist:
    """Guarda o estado anterior para alertar só na transição para 'ao vivo em GTA VI'."""

    def __init__(self, entries: list[WatchEntry]) -> None:
        self.entries = entries
        self._was_gta6: dict[tuple[str, str], bool] = {}

    def update(self, statuses: dict[tuple[str, str], ChannelStatus]) -> list[str]:
        alerts: list[str] = []
        for e in self.entries:
            for key in e.channels():
                st = statuses.get(key)
                if st is None:  # sem dado nesta rodada (ex.: YouTube em cache): mantém o anterior
                    continue
                now = st.state == "live" and st.is_gta6
                if now and not self._was_gta6.get(key, False):
                    aviso = " (NÃO CLIPAR: sem permissão)" if e.permissao_clipar == "nao" else ""
                    alerts.append(
                        f"*** {e.nome} ENTROU AO VIVO EM GTA VI no {PLATFORM_LABEL[st.platform]}: "
                        f"{st.viewers} espectadores — {st.url or ''}{aviso}")
                self._was_gta6[key] = now
        return alerts


async def check_all(
    entries: list[WatchEntry],
    twitch: object | None = None,
    kick: object | None = None,
    youtube: object | None = None,
) -> tuple[dict[tuple[str, str], ChannelStatus], dict[str, str]]:
    """Consulta as três plataformas em paralelo. Erro numa plataforma vira aviso, não derruba as outras."""
    wanted: dict[str, list[str]] = {"twitch": [], "kick": [], "youtube": []}
    for e in entries:
        for platform, ch in e.channels():
            if ch not in wanted[platform]:
                wanted[platform].append(ch)
    clients = {"twitch": twitch, "kick": kick, "youtube": youtube}
    jobs = {p: clients[p].channel_status(chs)  # type: ignore[union-attr]
            for p, chs in wanted.items() if chs and clients[p] is not None}
    results = await asyncio.gather(*jobs.values(), return_exceptions=True)
    statuses: dict[tuple[str, str], ChannelStatus] = {}
    errors: dict[str, str] = {}
    for platform, res in zip(jobs, results, strict=True):
        if isinstance(res, BaseException):
            errors[f"vigia-{platform}"] = str(res) or type(res).__name__
            continue
        for ch, st in res.items():
            statuses[(platform, ch)] = st
    return statuses, errors
