"""Chat da Twitch por IRC anônimo sobre WebSocket (research R2). Só leitura, sem token."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable

import websockets

IRC_URL = "wss://irc-ws.chat.twitch.tv:443"
OnMessage = Callable[[int, str, str], None]


def parse_irc(line: str) -> tuple[int, str, str] | None:
    """`@tags :nick!... PRIVMSG #canal :texto` → (ts_ms, usuário, texto). Outras linhas → None."""
    line = line.strip()
    if " PRIVMSG #" not in line:
        return None
    tags: dict[str, str] = {}
    rest = line
    if line.startswith("@"):
        raw_tags, _, rest = line[1:].partition(" ")
        for kv in raw_tags.split(";"):
            k, _, v = kv.partition("=")
            tags[k] = v
    prefix, _, after = rest.partition(" PRIVMSG #")
    user = prefix.lstrip(":").split("!")[0].lower()
    _, _, text = after.partition(" :")
    try:
        ts = int(tags.get("tmi-sent-ts", ""))
    except ValueError:
        ts = int(time.time() * 1000)
    return ts, user, text


async def run_twitch_chat(channel: str, on_message: OnMessage, stop: asyncio.Event) -> None:
    """Conecta, entra no canal e chama on_message para cada mensagem. Reconecta com backoff."""
    attempt = 0
    while not stop.is_set():
        try:
            async with websockets.connect(IRC_URL, ping_interval=60, open_timeout=15) as ws:
                await ws.send("CAP REQ :twitch.tv/tags")
                await ws.send("PASS SCHMOOPIIE")
                await ws.send(f"NICK justinfan{random.randint(10000, 99999)}")
                await ws.send(f"JOIN #{channel.lower()}")
                attempt = 0
                while not stop.is_set():
                    try:
                        data = await asyncio.wait_for(ws.recv(), timeout=5)
                    except TimeoutError:
                        continue
                    for line in str(data).split("\r\n"):
                        if line.startswith("PING"):
                            await ws.send("PONG :tmi.twitch.tv")
                        elif (msg := parse_irc(line)) is not None:
                            on_message(*msg)
        except Exception:  # noqa: BLE001 — rede cai; tenta de novo
            attempt += 1
            await asyncio.sleep(min(60, 2 ** attempt))
