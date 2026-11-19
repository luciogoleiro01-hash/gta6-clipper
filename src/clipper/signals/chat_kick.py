"""Chat da Kick (somente leitura, sem login) pelo websocket público que o próprio site usa (Pusher).

1. Descobre o id da sala de chat do canal em kick.com/api/v2/channels/<canal>.
2. Assina `chatrooms.<id>.v2` e repassa cada `ChatMessageEvent`.

Até 18/11 a Kick não tinha chat no clipador: a nota dependia só do volume e quase nunca passava do limite.
Out/2026: a Kick trocou a chave do Pusher (a antiga dá erro 4001); a chave atual vem de `pusher_url()`.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections.abc import Callable
from datetime import datetime

import httpx
import websockets

# A Kick troca a chave do Pusher sem aviso (out/2026: 32cbd69e… → 34bf7a0f…). Pergunta a atual ao mesmo
# endereço que o site usa; se falhar, usa a reserva abaixo.
REALTIME_API = "https://web.kick.com/api/v1/realtime/connection"
PUSHER_KEY, PUSHER_CLUSTER = "34bf7a0ff419a2a775b9", "us2"
PUSHER_URL = "wss://ws-{cluster}.pusher.com/app/{key}?protocol=7&client=js&version=8.4.0&flash=false"
CHANNEL_API = "https://kick.com/api/v2/channels/{slug}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/131.0 Safari/537.36", "Accept": "application/json"}
OnMessage = Callable[[int, str, str], None]


def parse_event(raw: str) -> tuple[int, str, str] | None:
    """Mensagem do Pusher → (ts_ms, usuário, texto). None para pings, entradas na sala etc."""
    try:
        ev = json.loads(raw)
    except ValueError:
        return None
    if not str(ev.get("event", "")).endswith("ChatMessageEvent"):
        return None
    try:
        data = json.loads(ev["data"]) if isinstance(ev.get("data"), str) else ev.get("data") or {}
    except ValueError:
        return None
    text = str(data.get("content") or "").strip()
    user = str((data.get("sender") or {}).get("username") or "").strip()
    if not text or not user:
        return None
    ts = int(time.time() * 1000)
    created = data.get("created_at")
    if created:
        with contextlib.suppress(ValueError):
            ts = int(datetime.fromisoformat(str(created).replace("Z", "+00:00")).timestamp() * 1000)
    # emotes vêm como [emote:123:KEKW]: fica só o nome
    import re

    text = re.sub(r"\[emote:\d+:([^\]]+)\]", r"\1", text)
    return ts, user.lower(), text


async def pusher_url(client: httpx.AsyncClient | None = None) -> str:
    """Endereço do Pusher com a chave que a Kick usa hoje (pedindo só "pusher": com centrifugo ela muda de sistema)."""
    own = client is None
    client = client or httpx.AsyncClient(timeout=10, headers=HEADERS, follow_redirects=True)
    key, cluster = PUSHER_KEY, PUSHER_CLUSTER
    try:
        r = await client.post(REALTIME_API, json={"accepted_providers": ["pusher"]})
        if r.status_code == 200:
            for c in ((r.json() or {}).get("data") or {}).get("connections") or []:
                cred = c.get("credentials") or {}
                if c.get("provider") == "pusher" and cred.get("app_key"):
                    key, cluster = str(cred["app_key"]), str(cred.get("cluster") or "us2")
                    break
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        pass
    finally:
        if own:
            await client.aclose()
    return PUSHER_URL.format(cluster=cluster, key=key)


def _room_from(payload: object) -> int | None:
    room = (payload or {}).get("chatroom") or {} if isinstance(payload, dict) else {}
    try:
        return int(room["id"]) if room.get("id") else None
    except (KeyError, TypeError, ValueError):
        return None


def _chatroom_via_streamlink(slug: str) -> int | None:
    """Mesmo caminho da gravação: o plugin Kick do Streamlink passa pelo Cloudflare (cookies do Chrome).

    Usa a sessão do plugin (adaptador TLS, cabeçalhos e cookies em cache); se vier 403, ele resolve o
    desafio com o Chrome do PC uma vez e guarda os cookies. Qualquer falha → None (fica só o volume).
    """
    try:
        from streamlink import Streamlink

        session = Streamlink()
        _name, plugin_cls, url = session.resolve_url(f"https://kick.com/{slug.lower()}")
        plugin = plugin_cls(session, url)
        with contextlib.suppress(Exception):
            plugin.load_cookies()
        api = CHANNEL_API.format(slug=slug.lower())
        for tentativa in range(2):
            r = plugin.session.http.get(api, headers=plugin._get_api_headers(), raise_for_status=False)
            if r.status_code == 200:
                return _room_from(r.json())
            if r.status_code != 403 or tentativa or not plugin._get_cookies_from_webbrowser():
                return None
    except Exception:  # noqa: BLE001 — Streamlink mudou, sem Chrome etc.
        return None
    return None


async def chatroom_id(slug: str, client: httpx.AsyncClient | None = None) -> int | None:
    """Id da sala de chat. 1º: consulta simples; o Cloudflare da Kick costuma recusar (403) → 2º: Streamlink."""
    own = client is None
    client = client or httpx.AsyncClient(timeout=15, headers=HEADERS, follow_redirects=True)
    try:
        r = await client.get(CHANNEL_API.format(slug=slug.lower()))
        if r.status_code == 200:
            room = _room_from(r.json())
            if room:
                return room
    except (httpx.HTTPError, ValueError):
        pass
    finally:
        if own:
            await client.aclose()
    return await asyncio.to_thread(_chatroom_via_streamlink, slug)


async def run_kick_chat(slug: str, on_message: OnMessage, stop: asyncio.Event,
                        on_status: Callable[[str], None] | None = None) -> None:
    """Lê o chat até `stop`. Reconecta com espera crescente. `on_status` recebe avisos legíveis."""
    attempt = 0
    room: int | None = None
    while not stop.is_set():
        if room is None:
            room = await chatroom_id(slug)
            if room is None:
                attempt += 1
                if on_status and attempt in (1, 5):
                    on_status(f"chat da Kick indisponível para {slug} (o site bloqueou a consulta); "
                              "seguindo só com o volume")
                await asyncio.sleep(min(300, 15 * attempt))
                continue
        try:
            async with websockets.connect(await pusher_url(), open_timeout=15, ping_interval=None) as ws:
                await ws.send(json.dumps({"event": "pusher:subscribe",
                                          "data": {"auth": "", "channel": f"chatrooms.{room}.v2"}}))
                attempt = 0
                while not stop.is_set():
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=30)
                    except TimeoutError:
                        await ws.send(json.dumps({"event": "pusher:ping", "data": {}}))
                        continue
                    if '"pusher:ping"' in str(raw):
                        await ws.send(json.dumps({"event": "pusher:pong", "data": {}}))
                        continue
                    if '"pusher:error"' in str(raw):  # ex.: 4001, chave trocada → reconecta pedindo a nova
                        if on_status and attempt == 0:
                            on_status(f"chat da Kick recusou a conexão para {slug}; tentando de novo")
                        raise ConnectionError(str(raw)[:200])
                    msg = parse_event(str(raw))
                    if msg:
                        on_message(*msg)
        except Exception:  # noqa: BLE001 — rede cai; tenta de novo
            attempt += 1
            await asyncio.sleep(min(60, 2 ** attempt))
