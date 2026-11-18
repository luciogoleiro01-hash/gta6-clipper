"""Chat da Kick (somente leitura, sem login) pelo websocket público que o próprio site usa (Pusher).

1. Descobre o id da sala de chat do canal em kick.com/api/v2/channels/<canal>.
2. Assina `chatrooms.<id>.v2` e repassa cada `ChatMessageEvent`.

Até 18/11 a Kick não tinha chat no clipador: a nota dependia só do volume e quase nunca passava do limite.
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

PUSHER_URL = ("wss://ws-us2.pusher.com/app/32cbd69e4b950bf97679"
              "?protocol=7&client=js&version=8.4.0&flash=false")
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


async def chatroom_id(slug: str, client: httpx.AsyncClient | None = None) -> int | None:
    own = client is None
    client = client or httpx.AsyncClient(timeout=15, headers=HEADERS, follow_redirects=True)
    try:
        r = await client.get(CHANNEL_API.format(slug=slug.lower()))
        if r.status_code != 200:
            return None
        room = (r.json() or {}).get("chatroom") or {}
        return int(room["id"]) if room.get("id") else None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    finally:
        if own:
            await client.aclose()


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
            async with websockets.connect(PUSHER_URL, open_timeout=15, ping_interval=None) as ws:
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
                    msg = parse_event(str(raw))
                    if msg:
                        on_message(*msg)
        except Exception:  # noqa: BLE001 — rede cai; tenta de novo
            attempt += 1
            await asyncio.sleep(min(60, 2 ** attempt))
