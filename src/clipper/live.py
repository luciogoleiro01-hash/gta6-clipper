"""Modo ao vivo (T040): vigia → grava quem entrar em GTA VI → corta sob comando.

Fase A: corte manual (tecla). Fases B e C plugam aqui: detector automático e render vertical.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from clipper.clipping.cutter import CutError, cut
from clipper.discovery.watchlist import PLATFORM_LABEL, ChannelStatus, WatchEntry, Watchlist, check_all
from clipper.ingest.recorder import Recorder
from clipper.postprocess.job import process_clip, write_meta
from clipper.signals.lexicon import Lexicon
from clipper.signals.pipeline import StreamSignals

Echo = Callable[[str], None]


@dataclass
class ClipRequest:
    key: str
    at_ms: int          # instante de referência: aperto da tecla ou pico detectado
    pre_ms: int
    post_ms: int
    gatilho: str        # manual | auto
    extra: dict | None = None


@dataclass
class Target:
    key: str        # "twitch:alanzoka"
    label: str      # "Alanzoka (Twitch)"
    platform: str
    url: str
    viewers: int = 0
    priority: int = 0
    language: str = "pt"   # idioma falado; diferente de pt → legenda traduzida (spec 008)


def target_from_url(url: str) -> Target:
    """`--teste URL`: grava qualquer live, de qualquer jogo, para ensaiar."""
    u = url.strip()
    if "twitch.tv/" in u:
        name = re.split(r"twitch\.tv/", u)[1].split("/")[0].split("?")[0].lower()
        return Target(f"twitch:{name}", f"{name} (Twitch)", "twitch", f"https://www.twitch.tv/{name}")
    if "kick.com/" in u:
        name = re.split(r"kick\.com/", u)[1].split("/")[0].split("?")[0].lower()
        return Target(f"kick:{name}", f"{name} (Kick)", "kick", f"https://kick.com/{name}")
    if "youtube.com" in u or "youtu.be" in u:
        vid = re.search(r"(?:v=|youtu\.be/|/live/)([\w-]{11})(?:[?&#/]|$)", u)
        if vid:
            name = vid.group(1)
            return Target(f"youtube:{name}", f"{name} (YouTube)", "youtube", u)
        # live atual de um canal: youtube.com/@handle(/live) ou youtube.com/channel/UC…(/live)
        ch = re.search(r"youtube\.com/(@[\w.-]+|channel/UC[\w-]{22})", u)
        if ch:
            ident = ch.group(1).replace("channel/", "")
            return Target(f"youtube:{ident}", f"{ident.lstrip('@')} (YouTube)", "youtube",
                          f"https://www.youtube.com/{ch.group(1)}/live")
        name = re.sub(r"\W+", "-", u.split("/")[-1])[:20]
        return Target(f"youtube:{name}", f"{name} (YouTube)", "youtube", u)
    raise ValueError(f"não reconheci a plataforma do link: {url}")


def youtube_channel_name(url: str, timeout: float = 25.0) -> str | None:
    """Nome do canal de um link de vídeo/live do YouTube, para o crédito (Art. III).

    1º: YouTube Data API `videos.list` (1 unidade de cota) se houver `YOUTUBE_API_KEY`. 2º: yt-dlp. Falhou → None.
    """
    import os
    import subprocess

    vid = re.search(r"(?:v=|youtu\.be/|/live/)([\w-]{11})", url)
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if vid and key:
        try:
            import httpx

            r = httpx.get("https://www.googleapis.com/youtube/v3/videos", timeout=10,
                          params={"part": "snippet", "id": vid.group(1), "key": key})
            items = r.json().get("items") or []
            if items and items[0]["snippet"].get("channelTitle"):
                return str(items[0]["snippet"]["channelTitle"]).strip()
        except Exception:  # noqa: BLE001 — cai para o yt-dlp
            pass
    try:
        from clipper.tools import py_module

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        r2 = subprocess.run([*py_module("yt_dlp"), "--no-warnings", "--skip-download", "--print", "channel", url],
                            capture_output=True, text=True, timeout=timeout, creationflags=flags)
        name = r2.stdout.strip().splitlines()[0] if r2.stdout.strip() else ""
        return name or None
    except Exception:  # noqa: BLE001
        return None


def youtube_live_video(url: str, timeout: float = 40.0) -> tuple[str, str] | None:
    """Link `/@canal/live` → (id do vídeo da live atual, nome do canal) pelo yt-dlp. Fora do ar → None."""
    import os
    import subprocess

    from clipper.tools import py_module

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        r = subprocess.run([*py_module("yt_dlp"), "--no-warnings", "--skip-download", "--print", "id",
                            "--print", "channel", "--print", "live_status", url],
                           capture_output=True, text=True, timeout=timeout, creationflags=flags)
    except Exception:  # noqa: BLE001
        return None
    lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    if len(lines) >= 3 and lines[2] == "is_live" and re.fullmatch(r"[\w-]{11}", lines[0]):
        return lines[0], lines[1]
    return None


def _plain(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def targets_from_text(text: str, entries: list[WatchEntry]) -> list[Target]:
    """Um item da caixa "Links": link, ou o nome de alguém da lista de streamers (ex.: "IShowSpeed").

    Nome → o 1º canal cadastrado dele (YouTube, depois Twitch, depois Kick): um só, para não gravar a
    mesma live duas vezes quando ele transmite em mais de um lugar. Quer outro? Cole o link.
    "@handle" sozinho vira o canal do YouTube. Não reconheceu → ValueError (o painel avisa).
    """
    u = text.strip()
    if "/" in u or "." in u:
        return [target_from_url(u)]
    if u.startswith("@") and len(u) > 1:
        return [target_from_url(f"https://www.youtube.com/{u}")]
    for e in entries:
        if _plain(e.nome) == _plain(u) and _plain(u):
            urls = ([f"https://www.youtube.com/channel/{c}" if c.startswith("UC") else f"https://www.youtube.com/{c}"
                     for c in e.youtube if c.startswith(("UC", "@"))]
                    + [f"https://www.twitch.tv/{c}" for c in e.twitch] + [f"https://kick.com/{c}" for c in e.kick])
            if urls:
                return [target_from_url(urls[0])]
            raise ValueError(f"{e.nome} está na lista, mas sem canal cadastrado: adicione em Streamers")
    raise ValueError(f"não reconheci o link: {u} (cole o link da live ou o nome de alguém da lista de streamers)")


def with_watch_language(t: Target, entries: list[WatchEntry]) -> Target:
    """Link avulso (ensaio) de alguém que está na vigia: usa o idioma marcado lá (spec 008).

    Sem isso, um link do IShowSpeed era transcrito como português e a legenda não era traduzida.
    Casa pelo canal (Twitch/Kick/ID do YouTube) ou pelo nome do canal no rótulo.
    """
    ident = t.key.split(":", 1)[1].lower() if ":" in t.key else ""
    name = t.label.rsplit(" (", 1)[0].strip().lstrip("@").lower()
    for e in entries:
        chans = {c.lower() for p, c in e.channels() if p == t.platform}
        if ident in chans or name == e.nome.strip().lower():
            return replace(t, language=e.idioma) if e.idioma != t.language else t
    return t


def with_channel_name(t: Target) -> Target:
    """Troca o código do vídeo pelo nome do canal no rótulo (vira o @ do crédito).

    Link de canal (`/@canal/live`): descobre o vídeo da live atual, para gravar e ler o chat dele.
    """
    if t.platform != "youtube":
        return t
    if t.url.endswith("/live") and "/live/" not in t.url:
        found = youtube_live_video(t.url)
        if found:
            vid, name = found
            return replace(t, label=f"{name} (YouTube)", url=f"https://www.youtube.com/watch?v={vid}")
        return t
    name = youtube_channel_name(t.url)
    return replace(t, label=f"{name} (YouTube)") if name else t


def pick_targets(entries: list[WatchEntry], statuses: dict[tuple[str, str], ChannelStatus],
                 any_game: bool = False) -> list[Target]:
    """Quem deve ser gravado agora: ao vivo em GTA VI (ou qualquer jogo, no modo de teste).
    Se o streamer estiver em várias plataformas ao mesmo tempo, grava só a com mais espectadores."""
    out: list[Target] = []
    for e in entries:
        if e.permissao_clipar == "nao":
            continue
        best: Target | None = None
        for platform, ch in e.channels():
            st = statuses.get((platform, ch))
            if not st or st.state != "live" or not (st.is_gta6 or any_game) or not st.url:
                continue
            t = Target(f"{platform}:{ch}", f"{e.nome} ({PLATFORM_LABEL[platform]})", platform, st.url, st.viewers,
                       e.prioridade, e.idioma)
            if best is None or t.viewers > best.viewers:
                best = t
        if best:
            out.append(best)
    return sorted(out, key=lambda t: (t.priority, t.viewers), reverse=True)


class LiveSession:
    def __init__(self, data_dir: Path, max_lives: int, entries: list[WatchEntry] | None = None,
                 twitch: object | None = None, kick: object | None = None, youtube: object | None = None,
                 tests: list[Target] | None = None, any_game: bool = False, pre_s: int = 55, post_s: int = 10,
                 buffer_minutes: float = 10.0, vigia_every: int = 60, youtube_every: int = 300,
                 auto: bool = True, threshold: float = 0.40, warmup_s: int = 120, auto_pre_s: int = 55,
                 auto_post_s: int = 15, lexicon: Lexicon | None = None,
                 signals_factory: Callable[[Target, Path], StreamSignals] | None = None,
                 render: bool = True, render_workers: int = 1, whisper_model: str = "small",
                 echo: Echo = print) -> None:
        self.data_dir = data_dir
        self.max_lives = max_lives
        self.wl = Watchlist(entries) if entries else None
        self.clients = {"twitch": twitch, "kick": kick, "youtube": youtube}
        self.tests = tests or []
        self.any_game = any_game
        self.pre_ms, self.post_ms = pre_s * 1000, post_s * 1000
        self.buffer_minutes = buffer_minutes
        self.vigia_every, self.youtube_every = vigia_every, youtube_every
        self.echo = echo
        self.recorders: dict[str, Recorder] = {}
        self.targets: dict[str, Target] = {}
        self._missing: dict[str, int] = {}
        self._status: dict[tuple[str, str], ChannelStatus] = {}
        self._pending: list[ClipRequest] = []
        self.auto = auto
        self.threshold, self.warmup_s = threshold, warmup_s
        self.auto_pre_ms, self.auto_post_ms = auto_pre_s * 1000, auto_post_s * 1000
        self.lexicon = lexicon if lexicon is not None else (Lexicon.default() if auto else Lexicon())
        self.signals_factory = signals_factory
        self.signals: dict[str, StreamSignals] = {}
        self.render = render
        self.whisper_model = whisper_model
        self._pool = ThreadPoolExecutor(max_workers=max(1, render_workers), thread_name_prefix="render")
        self.render_queue = 0
        self.clips_today = 0
        self._stop = False
        self._yt_at = 0.0
        # escolha do operador no painel (nomes da lista de vigia). Vazio = automático: os mais assistidos.
        self.chosen: set[str] = set()

    # ---------- gravação ----------
    def _start(self, t: Target) -> None:
        if t.key in self.recorders or len(self.recorders) >= self.max_lives:
            return
        safe = re.sub(r"[^\w.-]+", "_", t.key)
        rec = Recorder(t.key, t.label, t.platform, t.url, self.data_dir / "buffer" / safe, self.buffer_minutes)
        rec.start()
        self.recorders[t.key] = rec
        self.targets[t.key] = t
        if self.auto:
            work = self.data_dir / "buffer" / safe
            sig = (self.signals_factory(t, work) if self.signals_factory else
                   StreamSignals(t.key, t.platform, t.url, work, self.lexicon, self.threshold, self.warmup_s))
            try:
                sig.start()
            except Exception as e:  # noqa: BLE001
                self.echo(f"AVISO: chat de {t.label} indisponível ({e}); seguindo só com volume")
            self.signals[t.key] = sig
        self.echo(f"\a>>> GRAVANDO {t.label} — {t.url}")

    def _stop_rec(self, key: str, why: str) -> None:
        rec = self.recorders.pop(key, None)
        self.targets.pop(key, None)
        sig = self.signals.pop(key, None)
        if sig:
            sig.stop()
        if rec:
            rec.stop()
            self.echo(f"--- parou de gravar {rec.label} ({why})")

    async def _check_vigia(self) -> None:
        if not self.wl:
            return
        yt = self.clients["youtube"] if time.monotonic() - self._yt_at >= self.youtube_every else None
        statuses, errors = await check_all(self.wl.entries, twitch=self.clients["twitch"],
                                           kick=self.clients["kick"], youtube=yt)
        if yt is not None and "vigia-youtube" not in errors:
            self._yt_at = time.monotonic()
        self._status.update(statuses)
        for a in self.wl.update(statuses):
            self.echo("\a" + a)
        for k, err in errors.items():
            self.echo(f"AVISO {k}: {err}")
        self._apply_wanted()

    def live_in_list(self) -> list[Target]:
        """Todos da lista que estão ao vivo agora (no jogo certo), para o operador escolher no painel."""
        return pick_targets(self.wl.entries, self._status, self.any_game) if self.wl else []

    def set_threshold(self, value: float) -> None:
        """Nota mínima nova, valendo na hora para todas as lives (com ou sem chat)."""
        self.threshold = value
        for sig in self.signals.values():
            sig.scorer.audio_only_threshold = value
            sig.scorer.threshold = value

    def set_entries(self, entries: list[WatchEntry]) -> None:
        """Lista de streamers nova (o modo "mais assistidos do Brasil" acrescenta gente durante a sessão)."""
        self.wl = Watchlist(entries) if entries else None

    def set_chosen(self, names: list[str]) -> None:
        """Operador escolheu quem gravar. Para quem saiu da escolha e começa quem entrou (sem esperar a vigia)."""
        self.chosen = {n.strip() for n in names if n and n.strip()}
        self.echo("Escolha do operador: " + (", ".join(sorted(self.chosen)) if self.chosen
                                             else "automático (os mais assistidos)"))
        self._apply_wanted(immediate=True)

    def _apply_wanted(self, immediate: bool = False) -> None:
        wanted = self.live_in_list()
        if self.chosen:
            wanted = [t for t in wanted if t.label.rsplit(" (", 1)[0] in self.chosen]
            for key in list(self.recorders):  # quem não está na escolha para na hora
                if key in self.targets and not any(key == t.key for t in self.tests) \
                        and self.targets[key].label.rsplit(" (", 1)[0] not in self.chosen:
                    self._stop_rec(key, "fora da escolha do operador")
        wanted = wanted[: self.max_lives] if self.chosen else wanted
        wanted_keys = {t.key for t in wanted}
        self._make_room(wanted)
        for t in wanted:
            self._start(t)
            if t.key in self.targets:
                self.targets[t.key].viewers = t.viewers
        for key in list(self.recorders):
            if key.startswith("teste:") or any(key == t.key for t in self.tests):
                continue
            if key in wanted_keys:
                self._missing.pop(key, None)
            elif not immediate:
                self._missing[key] = self._missing.get(key, 0) + 1
                if self._missing[key] >= 2:  # 2 checagens seguidas fora do ar / fora de GTA VI
                    self._stop_rec(key, "saiu do ar ou trocou de jogo")
                    self._missing.pop(key, None)

    def _make_room(self, wanted: list[Target]) -> None:
        """Vagas cheias e entrou alguém de prioridade MAIOR: para a gravação de menor prioridade da vigia.

        Só troca por prioridade (não por número de espectadores), para não ficar trocando de live à toa.
        """
        for t in wanted:
            if t.key in self.recorders or len(self.recorders) < self.max_lives:
                continue
            running = [(self.targets[k].priority, k) for k in self.recorders
                       if k in self.targets and not any(k == x.key for x in self.tests)]
            if not running:
                return
            low_prio, low_key = min(running)
            if t.priority > low_prio:
                self._stop_rec(low_key, f"dando a vaga para {t.label} (prioridade maior)")

    # ---------- cortes ----------
    def request_clip(self, index: int) -> None:
        keys = list(self.recorders)
        if not 1 <= index <= len(keys):
            self.echo(f"(não existe gravação número {index})")
            return
        key = keys[index - 1]
        self._pending.append(ClipRequest(key, int(time.time() * 1000), self.pre_ms, self.post_ms, "manual"))
        self.echo(f"✂ corte pedido: {self.recorders[key].label} — sai em ~{self.post_ms // 1000 + 4} s")

    def _process_pending(self) -> None:
        now = int(time.time() * 1000)
        still = []
        for req in self._pending:
            rec = self.recorders.get(req.key)
            if rec is None:
                continue
            latest = rec.latest_ms() or 0
            if latest < req.at_ms + req.post_ms and now < req.at_ms + req.post_ms + 20_000:
                still.append(req)  # espera os segmentos do "depois" fecharem
                continue
            threading.Thread(target=self._do_cut, args=(rec, req), daemon=True).start()
        self._pending = still

    def _do_cut(self, rec: Recorder, req: ClipRequest) -> None:
        at = req.at_ms
        start, end = at - req.pre_ms, at + req.post_ms
        day = datetime.fromtimestamp(at / 1000).strftime("%Y-%m-%d")
        stamp = datetime.fromtimestamp(at / 1000).strftime("%H%M%S")
        name = re.sub(r"[^\w-]+", "_", rec.label).strip("_")
        tag = "_auto" if req.gatilho == "auto" else ""
        out = self.data_dir / "clipes" / day / f"{name}_{stamp}{tag}.mp4"
        try:
            cut(rec.select(start, end), start, end, out)
        except CutError as e:
            self.echo(f"ERRO no corte de {rec.label}: {e}")
            return
        self.clips_today += 1
        meta = {"arquivo": str(out), "streamer": rec.label, "plataforma": rec.platform, "origem": rec.url,
                "inicio_ms": start, "fim_ms": end, "pico_ms": at, "gatilho": req.gatilho,
                "criado_ms": int(time.time() * 1000),
                **(req.extra or {})}
        sig = self.signals.get(req.key)
        if sig is not None and getattr(sig, "has_chat", False):
            meta["chat"] = sig.chat_between(start, end)
        with (self.data_dir / "clipes" / "clipes.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        write_meta(out, {**meta, "estado": "cortado" if self.render else "pronto"})
        self.echo(f"\a✅ CLIPE PRONTO: {out}")
        if self.render:
            self.render_queue += 1
            t = self.targets.get(req.key)
            self._pool.submit(self._render, out, rec.label, rec.platform, rec.url, t.language if t else "pt")

    def _render(self, clip: Path, label: str, platform: str, url: str, language: str = "pt") -> None:
        try:
            m = process_clip(clip, label, platform, url, whisper_model=self.whisper_model, language=language)
            if m.get("estado") == "pronto":
                extra = "" if m.get("legendas") else " (sem legenda)"
                if m.get("traducao"):
                    extra += f" (legenda traduzida do {m['traducao']['de']})"
                elif language != "pt" and m.get("aviso_traducao"):
                    extra += " (legenda sem tradução: veja Sistema)"
                self.echo(f"🎬 VERTICAL PRONTO{extra}: {m['vertical']} — revise no revisar.bat")
            else:
                self.echo(f"ERRO no vertical de {clip.name}: {m.get('erro', '?')}")
        except Exception as e:  # noqa: BLE001
            self.echo(f"ERRO no vertical de {clip.name}: {e}")
        finally:
            self.render_queue -= 1

    def _on_candidate(self, key: str, cand) -> None:  # type: ignore[no-untyped-def]
        rec = self.recorders.get(key)
        if rec is None:
            return
        nomes = {"chat_velocity": "chat", "chat_reaction": "reações", "audio_peak": "volume"}
        detalhe = ", ".join(f"{nomes.get(k, k)} {v['z']:+.1f}σ" for k, v in cand.signals.items())
        self.echo(f"\a🤖 MOMENTO DETECTADO em {rec.label}: nota {cand.score:.2f} ({detalhe}) — cortando")
        self._pending.append(ClipRequest(key, cand.peak_ms, self.auto_pre_ms, self.auto_post_ms, "auto",
                                         {"nota": round(cand.score, 3), "sinais": cand.signals}))

    # ---------- painel ----------
    def snapshot(self) -> dict:
        """Estado estruturado para o painel (spec 003, T300). Só leitura: pode ser chamado de outra thread."""
        now = int(time.time() * 1000)
        lives = []
        for i, (key, rec) in enumerate(list(self.recorders.items()), 1):
            t = self.targets.get(key)
            sig = self.signals.get(key)
            item = {"indice": i, "key": key, "label": rec.label, "plataforma": rec.platform, "url": rec.url,
                    "estado": rec.state, "buffer_s": rec.buffered_seconds(), "espectadores": t.viewers if t else 0,
                    "reconexoes": rec.reconnects, "erro": (rec.last_error or "")[-200:]
                    if rec.state in ("reconectando", "falhou") else ""}
            if sig:
                warm_left = max(0, (sig.scorer.warmup_ms - (now - sig.started_ms)) // 1000)
                item.update({"chat_min": sig.chat_per_min(now) if sig.has_chat else None,
                             "nota": round(sig.scorer.last_score, 3), "aquecendo_s": int(warm_left),
                             "limiar": sig.scorer.threshold})
            lives.append(item)
        sched = []
        for e in (self.wl.entries if self.wl else []):
            for k in e.channels():
                st = self._status.get(k)
                if st and st.state == "scheduled" and st.scheduled_ms:
                    sched.append({"nome": e.nome, "quando_ms": st.scheduled_ms})
        na_lista = []
        try:
            for t in self.live_in_list():
                nome = t.label.rsplit(" (", 1)[0]
                na_lista.append({"nome": nome, "plataforma": t.platform, "espectadores": t.viewers, "url": t.url,
                                 "gravando": t.key in self.recorders, "escolhido": nome in self.chosen})
        except Exception:  # noqa: BLE001 — leitura de outra thread durante a vigia; tenta no próximo
            pass
        ao_vivo = {x["nome"] for x in na_lista}
        fora = [{"nome": e.nome, "motivo": self._why_off(e)} for e in (self.wl.entries if self.wl else [])
                if e.nome not in ao_vivo]
        return {"gravando": lives, "fora_do_ar": fora, "max_lives": self.max_lives, "clipes": self.clips_today,
                "fila_vertical": self.render_queue, "agendados": sorted(sched, key=lambda x: x["quando_ms"])[:5],
                "na_lista": na_lista, "escolha": sorted(self.chosen)}

    def _why_off(self, e: WatchEntry) -> str:
        if e.permissao_clipar == "nao":
            return "marcado como não clipar"
        sts = [st for k in e.channels() if (st := self._status.get(k))]
        if any(st.state == "live" and not st.is_gta6 for st in sts):
            return "ao vivo, mas fora de GTA VI"
        if any(st.state == "scheduled" for st in sts):
            return "live agendada"
        return "fora do ar" if sts else "ainda não conferido"

    def stop(self) -> None:
        self._stop = True

    # ---------- tela ----------
    def status_lines(self) -> list[str]:
        hora = datetime.now().strftime("%H:%M:%S")
        fila = f" · na fila do vertical: {self.render_queue}" if self.render_queue else ""
        lines = [f"\n[{hora}] AO VIVO — gravando {len(self.recorders)}/{self.max_lives} · clipes nesta sessão: "
                 f"{self.clips_today}{fila}"]
        if not self.recorders:
            lines.append("  (ninguém da vigia ao vivo em GTA VI agora — esperando)")
        for i, (key, rec) in enumerate(self.recorders.items(), 1):
            t = self.targets.get(key)
            viewers = f" · {t.viewers:,} espect.".replace(",", ".") if t and t.viewers else ""
            buf = rec.buffered_seconds()
            extra = f" ({rec.reconnects}x)" if rec.reconnects else ""
            sig = self.signals.get(key)
            sinais = f" · {sig.summary(int(time.time() * 1000))}" if sig else ""
            lines.append(f"  [{i}] {rec.label:<30} {rec.state}{extra} · buffer {buf // 60}:{buf % 60:02d}"
                         f"{viewers}{sinais}")
            if rec.state in ("reconectando", "falhou") and rec.last_error:
                lines.append(f"      motivo: {rec.last_error[-160:]}")
        sched = [(st, e.nome) for e in (self.wl.entries if self.wl else []) for k in e.channels()
                 if (st := self._status.get(k)) and st.state == "scheduled" and st.scheduled_ms]
        for st, nome in sorted(sched, key=lambda x: x[0].scheduled_ms or 0)[:3]:
            when = datetime.fromtimestamp((st.scheduled_ms or 0) / 1000).strftime("%d/%m %H:%M")
            lines.append(f"  agendado: {nome} — {when}")
        if self.recorders:
            lines.append(f"  Aperte 1–{len(self.recorders)} para clipar os últimos "
                         f"{(self.pre_ms + self.post_ms) // 1000} s · Q para sair")
        return lines

    # ---------- loop ----------
    async def run(self, keys: asyncio.Queue[str] | None = None) -> None:
        (self.data_dir / "clipes").mkdir(parents=True, exist_ok=True)
        for t in self.tests:
            self._start(t)
        last_vigia = 0.0
        last_screen = 0.0
        last_shape = ""
        try:
            while not self._stop:
                now = time.monotonic()
                if self.wl and now - last_vigia >= self.vigia_every:
                    last_vigia = now
                    try:
                        await self._check_vigia()
                    except Exception as e:  # noqa: BLE001
                        self.echo(f"AVISO vigia: {e}")
                now_ms = int(time.time() * 1000)
                for key, rec in list(self.recorders.items()):
                    try:  # um erro numa live não pode derrubar as outras
                        new = await asyncio.to_thread(rec.poll)
                        sig = self.signals.get(key)
                        if sig is None:
                            continue
                        if new:
                            await asyncio.to_thread(sig.add_segments, new)
                        cand = sig.tick(now_ms)
                        if cand:
                            self._on_candidate(key, cand)
                    except Exception as e:  # noqa: BLE001
                        self.echo(f"AVISO {getattr(rec, 'label', key)}: {e} (continuando)")
                self._process_pending()
                shape = "|".join(f"{k}:{r.state}" for k, r in self.recorders.items())
                if now - last_screen >= 30 or shape != last_shape:
                    last_screen, last_shape = now, shape
                    for line in self.status_lines():
                        self.echo(line)
                if keys is not None:
                    while not keys.empty():
                        k = keys.get_nowait().strip().lower()
                        if k in ("q", "s"):
                            self._stop = True
                        elif k.isdigit():
                            self.request_clip(int(k))
                await asyncio.sleep(1)
        finally:
            for key in list(self.recorders):
                self._stop_rec(key, "encerrando")
            if self.render_queue:
                self.echo(f"Esperando {self.render_queue} vertical(is) terminar...")
            self._pool.shutdown(wait=True)


def start_key_reader(loop: asyncio.AbstractEventLoop, q: asyncio.Queue[str]) -> None:
    """Lê teclas sem precisar de Enter no Windows; no Linux/macOS, lê linhas."""
    def worker() -> None:
        if os.name == "nt":
            import msvcrt  # type: ignore[import-not-found]

            while True:
                ch = msvcrt.getwch()
                loop.call_soon_threadsafe(q.put_nowait, ch)
        else:
            for line in sys.stdin:
                loop.call_soon_threadsafe(q.put_nowait, line)

    threading.Thread(target=worker, name="teclado", daemon=True).start()
