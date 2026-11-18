"""Título amarelo e chat da live por cima do vídeo (estilo dos cortes de react/live: Shorts from Brazuka).

Gera eventos ASS para juntar ao arquivo da legenda. Tempos em segundos do vídeo final.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

TITLE_FONT = "Anton"
CHAT_FONT = "Archivo Black"

# cores padrão de nome do chat da Twitch (quando a mensagem não traz a cor do usuário)
NAME_COLORS = ["#FF4A80", "#1E90FF", "#00C46A", "#B22222", "#FF7F50", "#9ACD32", "#FF4500", "#2E8B57",
               "#DAA520", "#D2691E", "#5F9EA0", "#8A2BE2", "#FF69B4", "#00A3CC", "#E05B00"]
BOTS = {"nightbot", "streamelements", "moobot", "streamlabs", "fossabot", "wizebot", "botrixoficial",
        "sery_bot", "kofistreambot", "soundalerts", "commanderroot"}
# ofensas graves que nunca vão para o vídeo (o operador ainda revisa tudo antes de postar, Art. II)
BLOCK = ("macaco", "viado", "veado", "bicha", "traveco", "retardado", "mongol", "crioulo", "nazista",
         "estupr", "pedofil", "nigg", "fagg", "kys", "se mata")
_URL = re.compile(r"https?://|www\.|\.com\b|\.gg\b|\.tv/", re.I)


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _ass_text(s: str) -> str:
    s = s.replace("\\", "/").replace("{", "(").replace("}", ")")
    # fora do plano básico (emojis): a fonte não tem, vira quadrado
    return "".join(c for c in s if ord(c) < 0x2000 or 0x2010 <= ord(c) <= 0x206F).strip()


def ass_color(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def name_color(user: str) -> str:
    return NAME_COLORS[int(hashlib.md5(user.lower().encode()).hexdigest(), 16) % len(NAME_COLORS)]


def clean_chat(msgs: list, min_gap: float = 0.8, max_len: int = 90) -> list[tuple[float, str, str]]:
    """Tira bots, comandos, links, ofensas e mensagens vazias; no máximo uma mensagem a cada `min_gap` s."""
    out: list[tuple[float, str, str]] = []
    for m in sorted(msgs, key=lambda m: float(m[0])):
        t, user, text = float(m[0]), str(m[1]).strip(), " ".join(str(m[2]).split())
        if not user or user.lower() in BOTS or text.startswith("!") or _URL.search(text):
            continue
        p = _plain(text)
        if any(b in p for b in BLOCK):
            continue
        text = _ass_text(text)
        if not text:
            continue
        if len(text) > max_len:
            text = text[: max_len - 1].rstrip() + "…"
        if out and t - out[-1][0] < min_gap:
            continue
        out.append((t, user, text))
    return out


def wrap(text: str, max_chars: int) -> list[str]:
    lines: list[str] = []
    cur = ""
    for w in text.split():
        while len(w) > max_chars:  # KKKKKKKKKKKKKKKKKKKKKKKKKKKK
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:max_chars])
            w = w[max_chars:]
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= max_chars:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:3]


def _t(s: float) -> str:
    s = max(0.0, s)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


def styles(title_size: int, title_color: str, chat_size: int) -> list[str]:
    preto = "&H00000000"
    return [
        f"Style: Titulo,{TITLE_FONT},{title_size},{ass_color(title_color)},{ass_color(title_color)},{preto},"
        f"&H90000000,0,0,0,0,100,100,1,0,1,{max(4, title_size // 16)},4,5,40,40,0,1",
        f"Style: Subtitulo,{TITLE_FONT},{int(title_size * 0.5)},&H00F2F2F2,&H00F2F2F2,{preto},&H90000000,"
        f"0,0,0,0,100,100,1,0,1,{max(3, title_size // 22)},3,5,40,40,0,1",
        f"Style: ChatNome,{CHAT_FONT},{int(chat_size * 0.78)},&H00FFFFFF,&H00FFFFFF,&H00FF4A80,&H00000000,"
        f"0,0,0,0,100,100,0,0,3,{max(5, chat_size // 5)},0,7,0,0,0,1",
        f"Style: ChatMsg,{CHAT_FONT},{chat_size},&H00241A1A,&H00241A1A,&H00FFFFFF,&H00000000,"
        f"0,0,0,0,100,100,0,0,3,{max(6, chat_size // 4)},0,7,0,0,0,1",
    ]


def title_events(title: str, subtitle: str, center_y: int, until: float, size: int, width: int = 1080) -> list[str]:
    """Título em até 2 linhas (amarelo, grosso) e a linha menor entre parênteses logo abaixo."""
    words = _ass_text(title).upper().split()
    if not words:
        return []
    per = max(8, int((width - 100) / (size * 0.46)))  # Anton é condensada: ~0,46 da altura por letra
    lines = wrap(" ".join(words), per)[:2]
    if len(lines) == 2 and len(words) >= 3 and abs(len(lines[0]) - len(lines[1])) > 8:
        mid = len(words) // 2 + (1 if len(words) % 2 else 0)  # equilibra as duas linhas
        lines = [" ".join(words[:mid]), " ".join(words[mid:])]
    block = int(size * 1.02 * len(lines))
    ev = [f"Dialogue: 3,{_t(0)},{_t(until)},Titulo,,0,0,0,,"
          f"{{\\an5\\pos({width // 2},{center_y})\\fad(150,250)\\fscx90\\fscy90\\t(0,180,\\fscx100\\fscy100)}}"
          + "\\N".join(lines)]
    sub = _ass_text(subtitle).upper().strip()
    if sub:
        sub = sub if sub.startswith("(") else f"({sub})"
        ev.append(f"Dialogue: 3,{_t(0)},{_t(until)},Subtitulo,,0,0,0,,"
                  f"{{\\an5\\pos({width // 2},{center_y + block // 2 + int(size * 0.42)})\\fad(150,250)}}{sub}")
    return ev


def chat_events(msgs: list[tuple[float, str, str]], area: tuple[int, int, int, int], duration: float,
                size: int = 34, max_visible: int = 5, ttl: float = 9.0) -> list[str]:
    """Mensagens empilhadas como no chat da Twitch: a nova entra embaixo e as antigas sobem e somem.

    `area`: (x, y, largura, altura) onde o chat pode aparecer (em cima do jogo, longe do crédito).
    """
    if not msgs:
        return []
    x, y, aw, ah = area
    name_h = int(size * 0.78 * 1.25) + 2 * max(5, size // 5)
    line_h = int(size * 1.22)
    pad = 2 * max(6, size // 4)
    gap = int(size * 0.45)
    per_line = max(10, int(aw / (size * 0.66)))
    items = [(t, u, wrap(txt, per_line)) for t, u, txt in msgs if t < duration]
    times = sorted({t for t, _, _ in items} | {t + ttl for t, _, _ in items})
    events: list[str] = []
    for i, t0 in enumerate(times):
        t1 = times[i + 1] if i + 1 < len(times) else duration
        t1 = min(t1, duration)
        if t1 - t0 < 0.05:
            continue
        live = [m for m in items if m[0] <= t0 < m[0] + ttl][-max_visible:]
        if not live:
            continue
        bottom = y + ah
        for k, (tm, user, lines) in enumerate(reversed(live)):
            h = name_h + int(size * 0.3) + len(lines) * line_h + pad // 2
            top = bottom - h
            if top < y:
                break
            fresh = "\\fad(160,0)" if abs(tm - t0) < 0.01 and k == 0 else ""
            color = ass_color(name_color(user))
            events.append(f"Dialogue: 4,{_t(t0)},{_t(t1)},ChatNome,,0,0,0,,"
                          f"{{\\an7\\pos({x + 10},{top + 6})\\3c{color}{fresh}}}{_ass_text(user)}")
            events.append(f"Dialogue: 4,{_t(t0)},{_t(t1)},ChatMsg,,0,0,0,,"
                          f"{{\\an7\\pos({x + 12},{top + name_h + int(size * 0.3)}){fresh}}}" + "\\N".join(lines))
            bottom = top - gap
    return events
