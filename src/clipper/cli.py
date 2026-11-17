"""CLI `clipper` — contrato em specs/001-clipador-mvp/contracts/cli.md.

Apenas `doctor` está implementado; o restante é escopo da tarefa T015 em diante.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import subprocess

import typer

app = typer.Typer(help="GTA6 Clipper", no_args_is_help=True)

EXIT_MISSING_DEP = 4
EXIT_NOT_IMPLEMENTED = 10

REQUIRED_BINARIES = ("ffmpeg", "ffprobe", "streamlink", "yt-dlp")


def _version(binary: str) -> str | None:
    path = shutil.which(binary)
    if not path:
        return None
    flag = "-version" if binary.startswith("ff") else "--version"
    try:
        out = subprocess.run([path, flag], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "?"
    return out.splitlines()[0] if out else "?"


@app.command()
def doctor(as_json: bool = typer.Option(False, "--json")) -> None:
    """Verifica dependências externas."""
    checks = []
    for b in REQUIRED_BINARIES:
        v = _version(b)
        checks.append({"name": b, "ok": v is not None, "detail": v or "não encontrado"})
    if as_json:
        typer.echo(json.dumps({"checks": checks}, ensure_ascii=False))
    else:
        for c in checks:
            typer.echo(f"{'ok ' if c['ok'] else 'ERRO'}  {c['name']:<11} {c['detail']}")
    if not all(c["ok"] for c in checks):
        raise typer.Exit(EXIT_MISSING_DEP)


class _Cached:
    """Reaproveita o último resultado de uma fonte por `every` segundos (cota do YouTube)."""

    def __init__(self, source, every: float) -> None:  # type: ignore[no-untyped-def]
        self.platform = source.platform
        self.name = getattr(source, "name", source.platform)
        self._s = source
        self._every = every
        self._at = 0.0
        self._last: list = []

    async def top(self, limit: int) -> list:
        import time

        if not self._last or time.monotonic() - self._at >= self._every:
            self._last = await self._s.top(limit)
            self._at = time.monotonic()
        return self._last


def _fmt_viewers(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def _print_rows(title: str, streams) -> None:  # type: ignore[no-untyped-def]
    typer.echo(f"\n{title}")
    if not streams:
        typer.echo("   (nenhuma live encontrada agora)")
        return
    typer.echo(f"{'#':>2}  {'plataforma':<8} {'espect.':>8}  {'idioma':<6} {'canal':<22} título")
    for i, s in enumerate(streams, 1):
        t = s.title if len(s.title) <= 60 else s.title[:57] + "..."
        typer.echo(f"{i:>2}  {s.platform:<8} {_fmt_viewers(s.viewers):>8}  {(s.language or '-'):<6} "
                   f"{s.display_name[:22]:<22} {t}")
        typer.echo(f"{'':>13}{s.url}")


def _print_table(result, started: float, brasil: list | None = None) -> None:  # type: ignore[no-untyped-def]
    import time
    from datetime import datetime

    agora = f"{datetime.now():%d/%m %H:%M:%S}"
    _print_rows(f"=== MUNDO: top lives de GTA VI, sem filtro — {agora} ===", result.streams)
    if brasil is not None:
        _print_rows("=== BRASIL: top lives em português ===", brasil)
    ok = ", ".join(f"{p}: {n}" for p, n in result.per_platform.items()) or "nenhuma"
    typer.echo(f"\nPlataformas ok ({ok})  ·  {time.monotonic() - started:.1f}s")
    for p, err in result.errors.items():
        typer.echo(f"AVISO {p}: {err}", err=True)


@app.command()
def top(
    limit: int = typer.Option(20, "--limit", "-n", help="Quantidade de lives no ranking"),
    platform: list[str] = typer.Option(["twitch", "youtube", "kick"], "--platform", "-p",
                                       help="twitch, youtube, kick (repita a opção para várias)"),
    lang: list[str] = typer.Option([], "--lang", "-l", help="Filtrar idioma (ex.: pt, en)"),
    min_viewers: int = typer.Option(0, "--min-viewers"),
    game: str = typer.Option("Grand Theft Auto VI", "--game", help="Categoria na Twitch e na Kick"),
    query: str = typer.Option("GTA 6", "--query", help="Busca no YouTube"),
    watch: int = typer.Option(0, "--watch", "-w", help="Repetir a cada N segundos (0 = uma vez)"),
    brasil: int = typer.Option(0, "--brasil", "-b",
                               help="Mostrar também o top N de lives em português (0 = desliga)"),
    youtube_every: int = typer.Option(0, "--youtube-every",
                                      help="No --watch, consultar o YouTube no máximo a cada N s. "
                                           "0 = automático: 900 s, ou 1800 s com --brasil (2 buscas)"),
    history: str = typer.Option("data/rankings.jsonl", "--history",
                                help="Arquivo JSONL onde cada rodada é salva ('' desliga)"),
    mixed: bool = typer.Option(False, "--mistas",
                               help="YouTube: manter títulos que também citam GTA 5/Online/San Andreas"),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Ranking das lives de GTA VI com mais espectadores no YouTube, Twitch e Kick (US1b)."""
    import asyncio
    import os
    import time
    from pathlib import Path

    import httpx

    from clipper.discovery.kick import KickDiscovery
    from clipper.discovery.ranking import rank
    from clipper.discovery.twitch import TwitchDiscovery
    from clipper.discovery.youtube import YouTubeDiscovery
    from clipper.env import load_dotenv

    load_dotenv()
    wanted = {p.strip().lower() for item in platform for p in item.split(",") if p.strip()}
    unknown = wanted - {"twitch", "youtube", "kick"}
    if unknown:
        typer.echo(f"Plataforma desconhecida: {', '.join(sorted(unknown))}", err=True)
        raise typer.Exit(1)

    async def main() -> None:
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "gta6-clipper/0.1"}) as c:
            sources = []
            if "twitch" in wanted:
                sources.append(TwitchDiscovery(c, os.getenv("TWITCH_CLIENT_ID", ""),
                                               os.getenv("TWITCH_CLIENT_SECRET", ""), game_name=game,
                                               game_id=os.getenv("TWITCH_GAME_ID") or None))
            if "kick" in wanted:
                kid = os.getenv("KICK_CATEGORY_ID")
                sources.append(KickDiscovery(c, os.getenv("KICK_CLIENT_ID", ""),
                                             os.getenv("KICK_CLIENT_SECRET", ""), category_name=game,
                                             category_id=int(kid) if kid else None))
            if "youtube" in wanted:
                key = os.getenv("YOUTUBE_API_KEY", "")
                yts = [YouTubeDiscovery(c, key, query=query, strict=not mixed)]
                if brasil:
                    yts.append(YouTubeDiscovery(c, key, query=query, strict=not mixed, name="youtube-br",
                                                region_code="BR", relevance_language="pt"))
                every = youtube_every or (1800 if brasil else 900)
                sources.extend(_Cached(y, every) if watch else y for y in yts)
            hist = Path(history) if history else None
            if hist:
                hist.parent.mkdir(parents=True, exist_ok=True)
            while True:
                started = time.monotonic()
                result = await rank(sources, limit=limit, min_viewers=min_viewers,
                                    languages={x.lower() for x in lang} or None,
                                    per_source_limit=100 if brasil else None)
                top_br = result.top_language("pt", brasil) if brasil else None
                payload = {
                    "at_ms": int(time.time() * 1000),
                    "streams": [s.to_dict() for s in result.streams],
                    "errors": result.errors,
                }
                if top_br is not None:
                    payload["brasil"] = [s.to_dict() for s in top_br]
                if hist:
                    with hist.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
                if as_json:
                    typer.echo(json.dumps(payload, ensure_ascii=False))
                else:
                    _print_table(result, started, top_br)
                if len(result.errors) == len(sources) and all(
                        "ausente" in e for e in result.errors.values()):
                    raise typer.Exit(3)
                if not watch:
                    return
                await asyncio.sleep(watch)

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())


def _todo(task: str) -> None:
    typer.echo(f"Ainda não implementado ({task}).", err=True)
    raise typer.Exit(EXIT_NOT_IMPLEMENTED)


@app.command()
def run() -> None:
    """Sobe o pipeline completo."""
    _todo("T035")


@app.command()
def review() -> None:
    """Sobe a interface de revisão."""
    _todo("T061")


@app.command()
def status() -> None:
    """Resumo do estado."""
    _todo("T094")


if __name__ == "__main__":
    app()
