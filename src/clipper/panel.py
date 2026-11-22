"""Painel único (spec 003): o modo ao vivo, o ranking, a vigia, a marca e o sistema dentro do servidor da revisão.

O modo ao vivo roda numa thread com o seu próprio loop asyncio; o servidor só lê `snapshot()` e manda comandos
(cortar, parar) com `call_soon_threadsafe`. O que antes saía na janela preta vai para um registro em memória.
Nada aqui publica em rede social (constituição, Art. II).
"""

from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
VIGIA_PATH = ROOT / "config" / "vigia.yaml"

VIGIA_HEADER = """# Lista de vigia — streamers que queremos acompanhar no lançamento de GTA VI.
# Editada pelo painel (página Streamers) ou à mão.
# youtube: IDs de canal (UC...). twitch / kick: login do canal.
# permissao_clipar: sim | nao | verificar  (ver docs/compliance.md)
# prioridade: alta | normal | baixa (opcional). Sem prioridade, grava quem tem mais espectadores.
# idioma: pt | en | es (opcional). Diferente de pt: a legenda do clipe sai traduzida para português.
"""


class EventLog:
    """O que antes ia para a janela preta, com horário, para o painel mostrar."""

    def __init__(self, size: int = 400) -> None:
        self._items: deque[dict] = deque(maxlen=size)
        self._seq = 0
        self._lock = threading.Lock()

    def __call__(self, text: str) -> None:
        for line in str(text).replace("\a", "").splitlines():
            line = line.rstrip()
            if not line.strip():
                continue
            kind = ("corte" if "CLIPE PRONTO" in line or "MOMENTO DETECTADO" in line or "corte pedido" in line
                    else "video" if "VERTICAL PRONTO" in line
                    else "erro" if line.startswith(("ERRO", "AVISO")) or "falhou" in line
                    else "live" if line.startswith(("***", ">>>", "---")) else "info")
            with self._lock:
                self._seq += 1
                self._items.append({"seq": self._seq, "ms": int(time.time() * 1000), "tipo": kind, "texto": line})

    def since(self, seq: int = 0) -> list[dict]:
        with self._lock:
            return [e for e in self._items if e["seq"] > seq]


class LiveController:
    """Liga, desliga e comanda uma LiveSession em segundo plano."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.log = EventLog()
        self.session: Any = None
        self.thread: threading.Thread | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.config: dict = {}
        self.started_ms: int | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self, modo: str = "vigia", links: list[str] | None = None, limiar: float = 0.40,
              max_lives: int | None = None, qualquer_jogo: bool = False, escolhidos: list[str] | None = None,
              ranking: str = "mundo") -> None:
        if self.running:
            raise RuntimeError("o modo ao vivo já está ligado")
        from clipper.tools import kill_children_on_exit

        kill_children_on_exit()
        self.config = {"modo": modo, "links": links or [], "limiar": limiar, "max_lives": max_lives,
                       "qualquer_jogo": qualquer_jogo, "escolhidos": escolhidos or [], "ranking": ranking}
        self.error = None
        self.session = None
        self.started_ms = int(time.time() * 1000)
        self.thread = threading.Thread(target=self._run, name="ao-vivo", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as e:  # noqa: BLE001
            self.error = str(e)[:400]
            self.log(f"ERRO no modo ao vivo: {e}")
        finally:
            self.loop = None

    async def _main(self) -> None:
        import httpx

        from clipper.discovery.kick import KickDiscovery
        from clipper.discovery.twitch import TwitchDiscovery
        from clipper.discovery.watchlist import load_watchlist
        from clipper.discovery.youtube import YouTubeDiscovery
        from clipper.live import LiveSession, targets_from_text, with_channel_name, with_watch_language
        from clipper.tools import machine_profile

        cfg = self.config
        prof = machine_profile()
        lives = cfg.get("max_lives") or prof.max_lives
        tests = []
        links = [u for u in (cfg.get("links") or []) if u.strip()]
        try:
            cadastro = load_watchlist(vigia_path()) if links else []
        except Exception:  # noqa: BLE001 — sem lista: só links aceitos
            cadastro = []
        for u in links:
            try:
                for t in targets_from_text(u, cadastro):  # link ou nome de quem está em Streamers
                    if all(t.key != x.key for x in tests):
                        tests.append(await asyncio.to_thread(with_channel_name, t))
            except ValueError as e:
                self.log(f"AVISO {e}")
        if cfg.get("modo") == "brasil":
            cfg["escolhidos"] = await self._from_ranking(lives)
        entries = load_watchlist(vigia_path()) if cfg.get("modo") in ("vigia", "brasil") else []
        if tests:  # link avulso de quem está na vigia: idioma de lá (IShowSpeed → legenda traduzida)
            try:
                lookup = entries or load_watchlist(vigia_path())
            except Exception:  # noqa: BLE001 — sem vigia, o link segue em português
                lookup = []
            tests = [with_watch_language(t, lookup) for t in tests]
            for t in tests:
                if t.language != "pt":
                    self.log(f"{t.label}: live em {t.language} → legenda traduzida para português")
        self.log(f"Modo ao vivo ligado: até {lives} lives, nota mínima {cfg.get('limiar')}"
                 + (f", vigiando {len(entries)} streamers" if entries else "")
                 + (f", {len(tests)} link(s)" if tests else ""))
        self.loop = asyncio.get_running_loop()
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "gta6-clipper/0.1"}) as c:
            tw = TwitchDiscovery(c, os.getenv("TWITCH_CLIENT_ID", ""), os.getenv("TWITCH_CLIENT_SECRET", ""))
            kk = KickDiscovery(c, os.getenv("KICK_CLIENT_ID", ""), os.getenv("KICK_CLIENT_SECRET", ""))
            yt = YouTubeDiscovery(c, os.getenv("YOUTUBE_API_KEY", ""))
            self.session = LiveSession(self.data_dir, lives, entries=entries, twitch=tw, kick=kk, youtube=yt,
                                       tests=tests, any_game=bool(cfg.get("qualquer_jogo")),
                                       threshold=float(cfg.get("limiar") or 0.40),
                                       render_workers=prof.render_workers, whisper_model=prof.whisper_model,
                                       echo=self.log)
            if cfg.get("escolhidos"):
                self.session.chosen = set(cfg["escolhidos"])
            refresher = (asyncio.create_task(self._ranking_loop(lives))
                         if cfg.get("modo") == "brasil" else None)
            try:
                await self.session.run(None)
            finally:
                if refresher is not None:
                    refresher.cancel()
        self.log("Modo ao vivo desligado.")

    async def _from_ranking(self, lives: int) -> list[str]:
        """Topo do ranking (mundo ou Brasil) → lista de streamers → quem gravar."""
        try:
            data = await fetch_ranking()
        except Exception as e:  # noqa: BLE001 — sem ranking, segue com a escolha anterior
            self.log(f"AVISO não consegui ver os mais assistidos do Brasil agora: {e}")
            return list(self.config.get("escolhidos") or [])
        onde = "brasil" if self.config.get("ranking") == "brasil" else "mundo"
        erros = data.get("erros") or {}
        if not data.get(onde):
            self.log("AVISO o ranking veio vazio, então não sei quem são os mais assistidos"
                     + (f" ({'; '.join(f'{k}: {v}' for k, v in erros.items())})" if erros else ""))
        else:
            for plat, err in erros.items():   # 22/11 20h21: sem o YouTube, o Coringa (97 mil) ficou de fora calado
                motivo = "acabou a cota diária da chave (volta às 5h)" if "quota" in str(err).lower() else err
                self.log(f"AVISO {plat} ficou fora do ranking: {motivo}. Os mais assistidos podem estar incompletos.")
        nomes, novos = await asyncio.to_thread(register_from_ranking, data.get(onde) or [], lives)
        if novos:
            self.log("Entraram na lista de streamers pelo ranking: " + ", ".join(novos))
        self.log(f"Vou gravar os mais assistidos {'do Brasil' if onde == 'brasil' else 'do mundo'}: "
                 + (", ".join(nomes) or "ninguém em GTA VI"))
        return nomes

    async def _ranking_loop(self, lives: int) -> None:
        from clipper.discovery.watchlist import load_watchlist

        while True:
            await asyncio.sleep(RANKING_REFRESH_S)
            nomes = await self._from_ranking(lives)
            if self.session is not None and nomes:
                self.config["escolhidos"] = nomes
                self.session.set_entries(load_watchlist(vigia_path()))
                self.session.set_chosen(nomes)

    def stop(self, wait: float = 30.0) -> None:
        s, loop = self.session, self.loop
        if s is not None:
            if loop is not None:
                loop.call_soon_threadsafe(s.stop)
            else:
                s.stop()
        if self.thread is not None:
            self.thread.join(timeout=wait)

    def choose(self, names: list[str]) -> None:
        """Quem gravar entre os que estão ao vivo (vazio = automático). Vale na hora."""
        s, loop = self.session, self.loop
        if not self.running or s is None or loop is None:
            raise RuntimeError("o modo ao vivo está desligado")
        self.config["escolhidos"] = list(names)
        loop.call_soon_threadsafe(s.set_chosen, list(names))

    def set_threshold(self, value: float) -> None:
        """Muda a nota mínima com o ao vivo ligado (vale na hora)."""
        s, loop = self.session, self.loop
        if not self.running or s is None or loop is None:
            raise RuntimeError("o modo ao vivo está desligado")
        self.config["limiar"] = value
        loop.call_soon_threadsafe(s.set_threshold, value)

    def cut(self, indice: int) -> None:
        s, loop = self.session, self.loop
        if not self.running or s is None or loop is None:
            raise RuntimeError("o modo ao vivo não está ligado")
        loop.call_soon_threadsafe(s.request_clip, indice)

    def status(self) -> dict:
        snap = self.session.snapshot() if (self.session is not None and self.running) else None
        return {"ligado": self.running, "desde_ms": self.started_ms if self.running else None,
                "config": self.config if self.running else None, "erro": self.error, "sessao": snap}


# ---------- ranking (com cache: cada busca do YouTube gasta 100 unidades de cota) ----------
class RankingCache:
    def __init__(self, ttl_s: float = 180.0) -> None:
        self.ttl = ttl_s
        self._at = 0.0
        self._data: dict | None = None
        self._lock = asyncio.Lock()

    async def get(self, force: bool = False) -> dict:
        async with self._lock:
            if self._data is not None and not force and time.monotonic() - self._at < self.ttl:
                return {**self._data, "cache_s": int(time.monotonic() - self._at)}
            self._data = await fetch_ranking()
            self._at = time.monotonic()
            return {**self._data, "cache_s": 0}


async def fetch_ranking(limit: int = 20) -> dict:
    import httpx

    from clipper.discovery.kick import KickDiscovery
    from clipper.discovery.ranking import rank
    from clipper.discovery.twitch import TwitchDiscovery
    from clipper.discovery.youtube import YouTubeDiscovery

    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "gta6-clipper/0.1"}) as c:
        key = os.getenv("YOUTUBE_API_KEY", "")
        sources = [TwitchDiscovery(c, os.getenv("TWITCH_CLIENT_ID", ""), os.getenv("TWITCH_CLIENT_SECRET", "")),
                   KickDiscovery(c, os.getenv("KICK_CLIENT_ID", ""), os.getenv("KICK_CLIENT_SECRET", "")),
                   YouTubeDiscovery(c, key),
                   YouTubeDiscovery(c, key, name="youtube-br", region_code="BR", relevance_language="pt")]
        result = await rank(sources, limit=limit, per_source_limit=100)
    return {"at_ms": int(time.time() * 1000), "mundo": [s.to_dict() for s in result.streams],
            "brasil": [s.to_dict() for s in result.top_language("pt", limit)], "erros": result.errors,
            "por_plataforma": result.per_platform}


# ---------- vigia ----------
_ID_YT = re.compile(r"^UC[\w-]{22}$")
_LOGIN = re.compile(r"^[A-Za-z0-9_]{2,40}$")


def vigia_path() -> Path:
    return Path(os.environ.get("VIGIA_ARQUIVO", VIGIA_PATH))


def read_vigia(path: Path | None = None) -> list[dict]:
    path = path or vigia_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return list((data or {}).get("streamers") or [])


def validate_streamer(item: dict) -> dict:
    nome = str(item.get("nome", "")).strip()
    if not nome:
        raise ValueError("o streamer precisa de um nome")
    out: dict[str, Any] = {"nome": nome[:60]}
    for plat, pat in (("youtube", _ID_YT), ("twitch", _LOGIN), ("kick", _LOGIN)):
        vals = item.get(plat) or []
        vals = [vals] if isinstance(vals, str) else list(vals)
        vals = [str(v).strip() for v in vals if str(v).strip()]
        bad = [v for v in vals if not pat.match(v)]
        if bad:
            dica = "o ID do canal começa com UC e tem 24 caracteres" if plat == "youtube" else "use o login do canal"
            raise ValueError(f"{plat}: '{bad[0]}' não parece válido ({dica})")
        if vals:
            out[plat] = vals
    if not any(k in out for k in ("youtube", "twitch", "kick")):
        raise ValueError("informe pelo menos um canal (YouTube, Twitch ou Kick)")
    perm = str(item.get("permissao_clipar", "verificar")).strip().lower()
    out["permissao_clipar"] = perm if perm in ("sim", "nao", "verificar") else "verificar"
    if item.get("prioridade") not in (None, "", "normal", 0):
        out["prioridade"] = item["prioridade"]
    from clipper.discovery.watchlist import norm_idioma

    if norm_idioma(item.get("idioma")) != "pt":
        out["idioma"] = norm_idioma(item.get("idioma"))
    if str(item.get("nota") or "").strip():
        out["nota"] = str(item["nota"]).strip()[:400]
    return out


def write_vigia(items: list[dict], path: Path | None = None) -> None:
    path = path or vigia_path()
    clean = [validate_streamer(i) for i in items]
    names = [c["nome"].lower() for c in clean]
    if len(names) != len(set(names)):
        raise ValueError("há dois streamers com o mesmo nome")
    body = yaml.safe_dump({"streamers": clean}, allow_unicode=True, sort_keys=False, width=120)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(VIGIA_HEADER + "\n" + body, encoding="utf-8")
    os.replace(tmp, path)


# ---------- modo "mais assistidos do Brasil" (spec 014) ----------
RANKING_REFRESH_S = 3600   # 1 h: cada busca do ranking gasta ~200 unidades de cota do YouTube (10 mil por dia)


def _name_key(s: str) -> str:
    import unicodedata

    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s.lower() if c.isalnum())


def _same_person(a: str, b: str) -> bool:
    a, b = _name_key(a), _name_key(b)
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a)))


def register_from_ranking(streams: list[dict], n: int, path: Path | None = None) -> tuple[list[str], list[str]]:
    """Os N primeiros do ranking que podem ser clipados: (nomes para gravar, quem entrou agora na lista).

    Art. III.3: só se grava quem está na lista, então quem faltar entra nela com `permissao_clipar: verificar`.
    Quem está com `nao` nunca é escolhido. A mesma pessoa em outra plataforma (LOUD Coringa no YouTube e coringa
    na Kick) vira um cadastro só, para não ocupar duas vagas.
    """
    path = path or vigia_path()
    items = read_vigia(path)
    nomes: list[str] = []
    novos: list[str] = []
    changed = False
    for s in streams:
        if len(nomes) >= n:
            break
        plat = s.get("platform")
        if plat not in ("youtube", "twitch", "kick"):
            continue
        ch = str(s.get("channel_id") if plat == "youtube" else (s.get("login") or "")).strip()
        if plat != "youtube":
            ch = ch.lower()
        nome_s = str(s.get("display_name") or ch).strip()
        if not ch:
            continue

        def has(e: dict, plats: tuple[str, ...], ch: str = ch) -> bool:
            return any(ch.lower() == str(x).lower() for p_ in plats for x in (e.get(p_) or []))

        entry = (next((e for e in items if has(e, (plat,))), None)
                 or next((e for e in items if has(e, ("youtube", "twitch", "kick"))), None)
                 or next((e for e in items if _same_person(e["nome"], nome_s) or _same_person(e["nome"], ch)), None))
        if entry is not None and not has(entry, (plat,)):
            if entry.get("permissao_clipar") == "nao":
                continue
            cand = {**entry, plat: [*(entry.get(plat) or []), ch]}
            try:
                validate_streamer(cand)
            except ValueError:
                continue
            entry[plat] = cand[plat]
            changed = True
        elif entry is None:
            cand = {"nome": nome_s[:60], plat: [ch], "permissao_clipar": "verificar",
                    "nota": f"Entrou pela lista de mais assistidos em {time.strftime('%d/%m/%Y')}."}
            from clipper.discovery.watchlist import norm_idioma

            lang = str(s.get("language") or "pt")[:2].lower()
            if norm_idioma(lang) != "pt":
                cand["idioma"] = norm_idioma(lang)   # live em outra língua → legenda traduzida
            try:
                validate_streamer(cand)
            except ValueError:
                continue
            items.append(cand)
            novos.append(cand["nome"])
            entry = cand
            changed = True
        if entry.get("permissao_clipar") == "nao" or entry["nome"] in nomes:
            continue
        nomes.append(entry["nome"])
    if changed:
        write_vigia(items, path)
    return nomes, novos


# ---------- marca ----------
def update_marca(values: dict, path: Path | None = None) -> list[str]:
    """Troca só as linhas `chave: valor` pedidas, mantendo os comentários do arquivo. Devolve os avisos."""
    from clipper.postprocess.style import DEFAULT_PATH, Style, parse_style

    path = path or Path(os.environ.get("MARCA_ARQUIVO", DEFAULT_PATH))
    known = {f for f in Style.__dataclass_fields__ if f != "avisos"}
    current = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    merged = {**(current or {}), **{k: v for k, v in values.items() if k in known}}
    st = parse_style(merged)
    if st.avisos:
        raise ValueError("; ".join(st.avisos))
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    done = set()
    for i, ln in enumerate(lines):
        m = re.match(r"^(\w+):(\s*)([^#]*?)(\s*#.*)?$", ln)
        if m and m.group(1) in values and m.group(1) in known:
            k = m.group(1)
            lines[i] = f"{k}:{m.group(2) or ' '}{_yaml_value(values[k])}{m.group(4) or ''}"
            done.add(k)
    for k in values:
        if k in known and k not in done:
            lines.append(f"{k}: {_yaml_value(values[k])}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return []


def _yaml_value(v: object) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int | float):
        return str(v)
    s = str(v)
    return f'"{s}"' if s.startswith("#") or s.startswith("@") or ":" in s or not s else s


def marca_values() -> dict:
    from dataclasses import asdict

    from clipper.postprocess.style import load_style

    st = load_style()
    d = asdict(st)
    d.pop("avisos", None)
    return {"valores": d, "avisos": list(st.avisos)}


# ---------- receitas (combinações salvas da tela Criar, como as "Receitas" do OpusClip) ----------
RECEITAS_PATH = ROOT / "config" / "receitas.yaml"
_RECEITA_CAMPOS = ("legenda", "legenda_estilo", "gancho", "gancho_estilo", "aviso_spoiler", "zoom_reacao", "emojis",
                   "chat", "tirar_pausas", "versoes", "duracao_min", "duracao_max", "acompanhar_rosto")
RECEITAS_PRONTAS: list[dict] = [
    {"nome": "Gameplay com legenda", "pronta": True,
     "desc": "Câmera em cima, legenda amarela, título na divisa e zoom no rosto nas reações.",
     "valores": {"legenda": True, "legenda_estilo": "amarelo", "gancho": True, "gancho_estilo": "fixo",
                 "aviso_spoiler": True, "zoom_reacao": True, "emojis": True, "chat": False, "tirar_pausas": False}},
    {"nome": "Estilo KaBuM", "pronta": True,
     "desc": "Só o título na divisa (sem legenda das falas), zoom no rosto e abertura de spoiler.",
     "valores": {"legenda": False, "gancho": True, "gancho_estilo": "fixo", "aviso_spoiler": True,
                 "zoom_reacao": True, "emojis": False, "chat": False}},
    {"nome": "Legenda grande", "pronta": True,
     "desc": "Uma palavra grande por vez e título amarelo no começo: bom para falas rápidas.",
     "valores": {"legenda": True, "legenda_estilo": "palavra", "gancho": True, "gancho_estilo": "titulo",
                 "aviso_spoiler": False, "zoom_reacao": True, "emojis": True, "tirar_pausas": True}},
    {"nome": "Chat na tela", "pronta": True,
     "desc": "Mostra o chat da live por cima do jogo, com legenda karaokê.",
     "valores": {"legenda": True, "legenda_estilo": "karaoke", "gancho": True, "gancho_estilo": "fixo",
                 "chat": True, "zoom_reacao": True, "emojis": False}},
]


def receitas_path() -> Path:
    return Path(os.environ.get("RECEITAS_ARQUIVO", RECEITAS_PATH))


def read_receitas() -> list[dict]:
    """Prontas + as do operador (config/receitas.yaml)."""
    p = receitas_path()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    salvas = (data or {}).get("receitas") or []
    minhas = [{**r, "pronta": False} for r in salvas if isinstance(r, dict) and r.get("nome")]
    return RECEITAS_PRONTAS + minhas


def recipe_values(values: dict) -> dict:
    """Só o que uma receita guarda, expandindo o estilo de legenda nos campos de cor/tamanho."""
    from clipper.postprocess.style import LEGENDA_ESTILOS

    out = {k: v for k, v in values.items() if k in _RECEITA_CAMPOS}
    est = out.get("legenda_estilo")
    if est in LEGENDA_ESTILOS:
        out.update(LEGENDA_ESTILOS[est]["valores"])
    return out


def apply_receita(nome: str) -> dict:
    r = next((r for r in read_receitas() if r["nome"] == nome), None)
    if r is None:
        raise ValueError(f"receita não encontrada: {nome}")
    update_marca(recipe_values(r["valores"]))
    return marca_values()


def save_receita(nome: str, desc: str = "") -> list[dict]:
    """Guarda a configuração atual com um nome (não pode repetir o nome de uma pronta)."""
    nome = nome.strip()[:40]
    if not nome:
        raise ValueError("dê um nome para a receita")
    if any(r["nome"] == nome for r in RECEITAS_PRONTAS):
        raise ValueError("esse nome é de uma receita pronta")
    atual = marca_values()["valores"]
    nova = {"nome": nome, "desc": desc.strip()[:120], "valores": {k: atual[k] for k in _RECEITA_CAMPOS if k in atual}}
    p = receitas_path()
    minhas = [r for r in read_receitas() if not r["pronta"] and r["nome"] != nome]
    minhas = [{k: v for k, v in r.items() if k != "pronta"} for r in minhas] + [nova]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# Receitas salvas na tela Criar do painel.\n"
                 + yaml.safe_dump({"receitas": minhas}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return read_receitas()


def delete_receita(nome: str) -> list[dict]:
    p = receitas_path()
    minhas = [{k: v for k, v in r.items() if k != "pronta"} for r in read_receitas()
              if not r["pronta"] and r["nome"] != nome]
    if p.exists() or minhas:
        p.write_text("# Receitas salvas na tela Criar do painel.\n"
                     + yaml.safe_dump({"receitas": minhas}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return read_receitas()


# ---------- sistema ----------
def system_report() -> dict:
    import shutil

    from clipper.postprocess.vertical import video_encoder
    from clipper.tools import ffmpeg_path, machine_profile

    try:
        ff = ffmpeg_path()
    except RuntimeError:
        ff = None
    prof = machine_profile()
    keys = {n: bool(os.getenv(n, "").strip()) for n in ("TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET", "KICK_CLIENT_ID",
                                                         "KICK_CLIENT_SECRET", "YOUTUBE_API_KEY",
                                                         "ANTHROPIC_API_KEY")}
    try:
        from clipper.cli import quality_report

        quality = quality_report()
    except Exception as e:  # noqa: BLE001
        quality = [f"não foi possível ler: {e}"]
    free = shutil.disk_usage(ROOT).free // (1024 ** 3)
    try:
        from clipper.postprocess import curation

        ia = {"via": curation.provider(), "ollama_modelo": curation._ollama_model()}
    except Exception:  # noqa: BLE001
        ia = {"via": "regras", "ollama_modelo": None}
    return {"ffmpeg": ff, "encoder": "placa AMD (h264_amf)" if "h264_amf" in " ".join(video_encoder()) else "CPU",
            "threads": prof.threads, "max_lives": prof.max_lives, "modelo_legenda": prof.whisper_model,
            "chaves": keys, "qualidade": quality, "disco_livre_gb": int(free), "ia": ia}
