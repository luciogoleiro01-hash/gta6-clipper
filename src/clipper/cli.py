"""CLI `clipper` — contrato em specs/001-clipador-mvp/contracts/cli.md.

Comandos: doctor, top, ao-vivo, vertical, preparar, revisar. O `.env` é lido antes de qualquer comando.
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


@app.callback()
def _main() -> None:
    """GTA6 Clipper."""
    from clipper.env import load_dotenv

    load_dotenv()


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
        for line in quality_report():
            typer.echo(f"     {line}")
    if not all(c["ok"] for c in checks):
        raise typer.Exit(EXIT_MISSING_DEP)


def quality_report() -> list[str]:
    """Situação dos recursos da Fase D (spec 002): rosto, emojis, fonte, identidade visual e IA de curadoria."""
    from clipper.postprocess import curation, reframe
    from clipper.postprocess.captions import EMOJI_DIR
    from clipper.postprocess.style import DEFAULT_PATH, load_style
    from clipper.postprocess.vertical import caption_font

    lines = []
    det = "YuNet" if reframe.YUNET.is_file() else "Haar (modelo YuNet não encontrado em models/)"
    lines.append(f"Rosto: {det}")
    lines.append(f"Emojis: {len(list(EMOJI_DIR.glob('*.png')))} disponíveis")
    cf = caption_font()
    lines.append(f"Fonte da legenda: {cf[1] if cf else 'Impact (coloque a Pricedown em fonts/)'}")
    st = load_style()
    lines.append(f"Identidade visual: {DEFAULT_PATH.name}" + (f" — {len(st.avisos)} aviso(s): " + "; ".join(st.avisos)
                                                           if st.avisos else " ok"))
    prov = curation.provider()
    nomes = {"claude": "Claude (ANTHROPIC_API_KEY)", "ollama": "Ollama local", "regras": "regras locais (sem IA)"}
    lines.append(f"Curadoria: {nomes.get(prov, prov)}")
    return lines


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



YOUTUBE_DAILY_QUOTA = 10_000
YOUTUBE_QUOTA_SAFETY = 0.95


def _auto_search_every(n_searches: int, watch_units: int, watch_every: int) -> int:
    """Intervalo das buscas do YouTube para caber na cota diária junto com a vigia (research R3b).

    Cada busca custa ~101 unidades; a vigia custa `watch_units` a cada `watch_every` segundos.
    """
    budget = YOUTUBE_DAILY_QUOTA * YOUTUBE_QUOTA_SAFETY
    if watch_units:
        budget -= watch_units * 86_400 / max(watch_every, 60)
    per_round = 101 * max(n_searches, 1)
    if budget <= per_round:
        return 86_400
    return max(900, int(86_400 * per_round / budget) + 1)


_STATE_RANK = {"live": 3, "scheduled": 2, "offline": 1, "error": 0, "not_found": 0}


def _fmt_status(st) -> str:  # type: ignore[no-untyped-def]
    from datetime import datetime

    if st.state == "live" and st.is_gta6:
        return f"AO VIVO EM GTA VI · {_fmt_viewers(st.viewers)}"
    if st.state == "live":
        return f"ao vivo ({st.category or 'outro conteúdo'}) · {_fmt_viewers(st.viewers)}"
    if st.state == "scheduled":
        when = datetime.fromtimestamp(st.scheduled_ms / 1000).strftime("%d/%m %H:%M") if st.scheduled_ms else "?"
        return f"AGENDADA {when}" + (" (GTA VI)" if st.is_gta6 else "")
    return {"offline": "offline", "not_found": "não encontrado", "error": "erro"}.get(st.state, st.state)


def _print_watchlist(wl, statuses, alerts) -> None:  # type: ignore[no-untyped-def]
    from clipper.discovery.watchlist import PLATFORM_LABEL

    typer.echo(f"\n=== VIGIA: {len(wl.entries)} streamers ===")
    for e in wl.entries:
        parts, links, missing = [], [], []
        for platform in ("youtube", "twitch", "kick"):
            chans = [c for p, c in e.channels() if p == platform]
            sts = [statuses[(platform, c)] for c in chans if (platform, c) in statuses]
            if not chans:
                continue
            if not sts:
                parts.append(f"{PLATFORM_LABEL[platform]}: aguardando")
                continue
            missing += [f"{PLATFORM_LABEL[platform]} {x.channel}" for x in sts if x.state == "not_found"]
            found = [x for x in sts if x.state != "not_found"] or sts
            best = max(found, key=lambda x: (_STATE_RANK.get(x.state, 0), x.is_gta6, x.viewers))
            parts.append(f"{PLATFORM_LABEL[platform]}: {_fmt_status(best)}")
            if best.state in ("live", "scheduled") and best.url:
                links.append(best.url)
        flag = " [NÃO CLIPAR]" if e.permissao_clipar == "nao" else ""
        typer.echo(f"  {e.nome + flag:<28} " + " | ".join(parts))
        for url in links:
            typer.echo(f"  {'':<28} {url}")
        if missing:
            typer.echo(f"  {'':<28} (não encontrado: {', '.join(missing)})")
    for a in alerts:
        typer.echo("\a" + a)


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
                                      help="No --watch, consultar a busca do YouTube no máximo a cada N s. "
                                           "0 = automático, calculado para caber na cota diária com a vigia"),
    history: str = typer.Option("data/rankings.jsonl", "--history",
                                help="Arquivo JSONL onde cada rodada é salva ('' desliga)"),
    vigia: str = typer.Option("", "--vigia",
                              help="Arquivo da lista de vigia (ex.: config/vigia.yaml); '' desliga"),
    vigia_every: int = typer.Option(300, "--vigia-youtube-every",
                                    help="No --watch, checar os canais do YouTube da vigia a cada N s"),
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

    from clipper.discovery.watchlist import Watchlist, check_all, load_watchlist

    wl = Watchlist(load_watchlist(vigia)) if vigia else None
    yt_watch_units = (len({c for e in wl.entries for c in e.youtube}) + 1) if wl else 0

    async def main() -> None:
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "gta6-clipper/0.1"}) as c:
            sources = []
            tw = kk = None
            if "twitch" in wanted:
                tw = TwitchDiscovery(c, os.getenv("TWITCH_CLIENT_ID", ""), os.getenv("TWITCH_CLIENT_SECRET", ""),
                                     game_name=game, game_id=os.getenv("TWITCH_GAME_ID") or None)
                sources.append(tw)
            if "kick" in wanted:
                kid = os.getenv("KICK_CATEGORY_ID")
                kk = KickDiscovery(c, os.getenv("KICK_CLIENT_ID", ""), os.getenv("KICK_CLIENT_SECRET", ""),
                                   category_name=game, category_id=int(kid) if kid else None)
                sources.append(kk)
            if "youtube" in wanted:
                key = os.getenv("YOUTUBE_API_KEY", "")
                yts = [YouTubeDiscovery(c, key, query=query, strict=not mixed)]
                if brasil:
                    yts.append(YouTubeDiscovery(c, key, query=query, strict=not mixed, name="youtube-br",
                                                region_code="BR", relevance_language="pt"))
                every = youtube_every or _auto_search_every(len(yts), yt_watch_units, vigia_every)
                sources.extend(_Cached(y, every) if watch else y for y in yts)
            yt_watch = YouTubeDiscovery(c, os.getenv("YOUTUBE_API_KEY", "")) if "youtube" in wanted else None
            yt_watch_at = 0.0
            last_status: dict = {}
            hist = Path(history) if history else None
            if hist:
                hist.parent.mkdir(parents=True, exist_ok=True)
            while True:
                started = time.monotonic()
                statuses, watch_errors, alerts = {}, {}, []
                if wl:
                    use_yt = yt_watch is not None and (not watch or time.monotonic() - yt_watch_at >= vigia_every
                                                       or yt_watch_at == 0.0)
                    statuses, watch_errors = await check_all(wl.entries, twitch=tw, kick=kk,
                                                             youtube=yt_watch if use_yt else None)
                    if use_yt:
                        yt_watch_at = time.monotonic()
                    alerts = wl.update(statuses)
                    last_status.update(statuses)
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
                if wl:
                    payload["vigia"] = [
                        {"nome": e.nome, "permissao_clipar": e.permissao_clipar,
                         "canais": [last_status[k].to_dict() for k in e.channels() if k in last_status]}
                        for e in wl.entries]
                    payload["alertas"] = alerts
                    result.errors.update(watch_errors)
                if hist:
                    with hist.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
                if as_json:
                    typer.echo(json.dumps(payload, ensure_ascii=False))
                else:
                    if wl:
                        _print_watchlist(wl, last_status, alerts)
                    _print_table(result, started, top_br)
                if not result.per_platform and result.errors and all(
                        "ausente" in e for e in result.errors.values()):
                    raise typer.Exit(3)
                if not watch:
                    return
                await asyncio.sleep(watch)

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())


@app.command("ao-vivo")
def ao_vivo(
    vigia: str = typer.Option("config/vigia.yaml", "--vigia", help="Lista de vigia ('' desliga)"),
    teste: list[str] = typer.Option([], "--teste", "-t",
                                    help="Gravar este link agora, de qualquer jogo, para ensaiar (repita para vários)"),
    qualquer_jogo: bool = typer.Option(False, "--qualquer-jogo",
                                       help="Gravar streamers da vigia ao vivo em qualquer jogo (ensaio)"),
    max_lives: int = typer.Option(0, "--max-lives", help="Máximo de lives gravando juntas (0 = automático)"),
    antes: int = typer.Option(55, "--antes", help="Segundos antes do aperto da tecla"),
    depois: int = typer.Option(10, "--depois", help="Segundos depois do aperto da tecla"),
    buffer_min: float = typer.Option(10, "--buffer-min", help="Minutos guardados de cada live"),
    sem_auto: bool = typer.Option(False, "--sem-auto", help="Desliga a detecção automática (só tecla)"),
    sem_vertical: bool = typer.Option(False, "--sem-vertical", help="Não gera o vertical com legenda"),
    limiar: float = typer.Option(0.40, "--limiar", help="Nota mínima para cortar sozinho (0 a 1)"),
    aquecimento: int = typer.Option(120, "--aquecimento",
                                    help="Segundos observando cada live antes de cortar sozinho"),
    data_dir: str = typer.Option("data", "--dados"),
) -> None:
    """Modo ao vivo: grava quem da vigia entrar em GTA VI; corta sozinho nos picos e quando você aperta a tecla."""
    import asyncio
    import os
    from pathlib import Path

    import httpx

    from clipper.discovery.kick import KickDiscovery
    from clipper.discovery.twitch import TwitchDiscovery
    from clipper.discovery.watchlist import load_watchlist
    from clipper.discovery.youtube import YouTubeDiscovery
    from clipper.env import load_dotenv
    from clipper.live import LiveSession, start_key_reader, target_from_url
    from clipper.tools import ffmpeg_path, machine_profile

    load_dotenv()
    try:
        ff = ffmpeg_path()
    except RuntimeError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(4) from e
    from clipper.tools import disable_console_quick_edit, kill_children_on_exit

    disable_console_quick_edit()   # clique na janela não congela mais o programa
    kill_children_on_exit()        # fechar a janela encerra também as gravações
    prof = machine_profile()
    lives = max_lives or prof.max_lives
    try:
        tests = [target_from_url(u) for u in teste]
        if tests:
            from clipper.live import with_channel_name

            tests = [with_channel_name(t) for t in tests]
            for t in tests:
                if t.platform == "youtube" and t.url.endswith("/live"):
                    typer.echo(f"AVISO: {t.label} não parece estar ao vivo agora ({t.url}). Vou tentar mesmo assim.",
                               err=True)
                elif t.platform == "youtube" and t.label.startswith(t.key.split(":", 1)[1].lstrip("@")):
                    typer.echo(f"AVISO: não achei o nome do canal de {t.url}; o crédito vai sair com o código do "
                               f"vídeo. Corrija o @ na página de aprovação antes de aprovar.", err=True)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    entries = load_watchlist(vigia) if vigia else []
    if tests:  # ensaio com link: quem está na vigia leva o idioma marcado lá (legenda traduzida, spec 008)
        from pathlib import Path

        from clipper.live import with_watch_language

        lookup = entries or (load_watchlist("config/vigia.yaml") if Path("config/vigia.yaml").exists() else [])
        tests = [with_watch_language(t, lookup) for t in tests]
        for t in tests:
            if t.language != "pt":
                typer.echo(f"{t.label}: live em {t.language} → legenda traduzida para português")
    typer.echo(f"GTA6 Clipper — modo ao vivo · {prof.threads} threads → até {lives} lives · ffmpeg: {ff}")
    if entries:
        modo = " · QUALQUER JOGO (ensaio)" if qualquer_jogo else ""
        typer.echo(f"Vigia: {len(entries)} streamers ({vigia}){modo}")
    typer.echo("Detecção automática: " + ("DESLIGADA (só tecla)" if sem_auto else
               f"ligada · nota mínima {limiar} · começa depois de {aquecimento} s de cada live"))

    async def main() -> None:
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "gta6-clipper/0.1"}) as c:
            tw = TwitchDiscovery(c, os.getenv("TWITCH_CLIENT_ID", ""), os.getenv("TWITCH_CLIENT_SECRET", ""))
            kk = KickDiscovery(c, os.getenv("KICK_CLIENT_ID", ""), os.getenv("KICK_CLIENT_SECRET", ""))
            yt = YouTubeDiscovery(c, os.getenv("YOUTUBE_API_KEY", ""))
            session = LiveSession(Path(data_dir), lives, entries=entries, twitch=tw, kick=kk, youtube=yt,
                                  tests=tests, any_game=qualquer_jogo, pre_s=antes, post_s=depois,
                                  buffer_minutes=buffer_min, auto=not sem_auto, threshold=limiar,
                                  warmup_s=aquecimento, render=not sem_vertical,
                                  render_workers=prof.render_workers, whisper_model=prof.whisper_model,
                                  echo=typer.echo)
            keys: asyncio.Queue[str] = asyncio.Queue()
            start_key_reader(asyncio.get_running_loop(), keys)
            await session.run(keys)

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())


def _todo(task: str) -> None:
    typer.echo(f"Ainda não implementado ({task}).", err=True)
    raise typer.Exit(EXIT_NOT_IMPLEMENTED)


@app.command()
def run() -> None:
    """Sobe o pipeline completo."""
    _todo("T035")




@app.command("vertical")
def vertical(
    arquivos: list[str] = typer.Argument(..., help="Clipes .mp4 já cortados (pode usar vários)"),
    streamer: str = typer.Option(..., "--streamer", help="Nome para o crédito, ex.: Gaules"),
    plataforma: str = typer.Option("twitch", "--plataforma", help="twitch, youtube ou kick"),
    origem: str = typer.Option("", "--origem", help="Link da live original (vai na descrição)"),
    layout: str = typer.Option("auto", "--layout", help="auto, stack, follow, blur, center"),
    idioma: str = typer.Option("", "--idioma", help="Idioma falado: pt, en ou es (vazio = o gravado no clipe). "
                                                   "Diferente de pt: legenda traduzida para português"),
) -> None:
    """Gera o vertical com legenda e crédito para clipes já existentes; aparecem no revisar."""
    from pathlib import Path

    from clipper.postprocess.job import process_clip
    from clipper.postprocess.titles import PLATFORM_LABEL
    from clipper.tools import machine_profile

    prof = machine_profile()
    label = f"{streamer} ({PLATFORM_LABEL.get(plataforma, plataforma)})"
    for a in arquivos:
        p = Path(a)
        if not p.exists() or p.stem.endswith("_vertical"):
            typer.echo(f"pulando {a}")
            continue
        typer.echo(f"Gerando vertical de {p.name}...")
        m = process_clip(p, label, plataforma, origem, whisper_model=prof.whisper_model, layout=layout,
                         language=idioma.strip().lower() or None)
        if m.get("estado") == "pronto":
            typer.echo(f"  pronto em {m.get('transcricao_s', 0) + m.get('render_s', 0):.0f} s"
                       f" · layout {m.get('layout')} · {m.get('legendas', 0)} palavras"
                       f" · nota {m.get('nota_viral', '?')}"
                       f" · gancho \"{(m.get('plano') or {}).get('gancho', '')}\" → {m['vertical']}")
            if m.get("aviso_legenda"):
                typer.echo(f"  aviso da legenda: {m['aviso_legenda']}", err=True)
        else:
            typer.echo(f"  ERRO: {m.get('erro')}", err=True)

@app.command("preparar")
def preparar() -> None:
    """Baixa o modelo de legenda certo para esta máquina (rodado pelo instalador)."""
    import time

    from clipper.postprocess import transcriber
    from clipper.postprocess.vertical import video_encoder
    from clipper.tools import ffmpeg_path, machine_profile

    prof = machine_profile()
    typer.echo(f"Máquina: {prof.threads} threads → até {prof.max_lives} lives, legenda modelo '{prof.whisper_model}'")
    typer.echo(f"ffmpeg: {ffmpeg_path()}")
    typer.echo("Encoder do vertical: " + ("h264_amf (placa AMD)" if "h264_amf" in video_encoder() else "libx264 (CPU)"))
    for line in quality_report():
        typer.echo(line)
    if not transcriber.available():
        typer.echo("AVISO: legenda automática não instalada; clipes sairão sem legenda.", err=True)
        raise typer.Exit(4)
    t0 = time.time()
    typer.echo("Baixando o modelo de legenda (só na primeira vez; pode levar alguns minutos)...")
    transcriber._model(prof.whisper_model)
    typer.echo(f"Modelo de legenda pronto em {time.time() - t0:.0f} s.")

@app.command("revisar")
def revisar(
    porta: int = typer.Option(8787, "--porta"),
    data_dir: str = typer.Option("data", "--dados"),
    abrir: bool = typer.Option(True, "--abrir/--nao-abrir", help="Abrir o navegador automaticamente"),
) -> None:
    """Página para assistir, aprovar ou descartar os clipes (http://127.0.0.1:8787)."""
    import threading
    import webbrowser
    from pathlib import Path

    import uvicorn

    from clipper.tools import disable_console_quick_edit

    disable_console_quick_edit()

    from clipper.review.app import create_app

    url = f"http://127.0.0.1:{porta}"
    typer.echo(f"Página de aprovação: {url}  (deixe esta janela aberta; Ctrl+C para fechar)")
    if abrir:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(Path(data_dir)), host="127.0.0.1", port=porta, log_level="warning")


app.command("review", hidden=True)(revisar)


@app.command("painel")
def painel(
    porta: int = typer.Option(8787, "--porta"),
    data_dir: str = typer.Option("data", "--dados"),
    abrir: bool = typer.Option(True, "--abrir/--nao-abrir", help="Abrir o navegador automaticamente"),
) -> None:
    """Painel único: ao vivo, clipes, editor, lives em alta, streamers e visual (http://127.0.0.1:8787)."""
    import socket
    import threading
    import webbrowser
    from pathlib import Path

    import uvicorn

    from clipper.tools import disable_console_quick_edit, kill_children_on_exit

    disable_console_quick_edit()
    kill_children_on_exit()

    from clipper.review.app import create_app

    url = f"http://127.0.0.1:{porta}"
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", porta)) == 0:
            typer.echo(f"O painel já está aberto em outra janela. Abrindo {url}")
            webbrowser.open(url)
            return
    typer.echo(f"Painel do GTA6 Clipper: {url}")
    typer.echo("Deixe esta janela aberta (pode minimizar). Fechar a janela desliga tudo, inclusive o ao vivo.")
    if abrir:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(Path(data_dir), panel=True), host="127.0.0.1", port=porta, log_level="warning")


@app.command("app")
def app_pc(
    porta: int = typer.Option(8787, "--porta"),
    data_dir: str = typer.Option("data", "--dados"),
) -> None:
    """Aplicativo de PC: o painel numa janela própria, sem janela preta. Fechar a janela desliga tudo."""
    from clipper.desktop import main

    main(porta=porta, data_dir=data_dir)


@app.command()
def status() -> None:
    """Resumo do estado."""
    _todo("T094")


if __name__ == "__main__":
    app()
