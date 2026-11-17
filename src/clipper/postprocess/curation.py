"""Curadoria do corte (spec 002, US13/US14, FR-027–029, NFR-006, research R24/R25, T204).

- Janela inteligente: começa no início de uma frase (sem "é…", "então…" na abertura) e termina logo depois da
  reação, dentro do trecho gravado.
- Nota de viralidade 0–99 com motivos, calculada por regras locais (sinais da live + fala).
- Gancho: a frase mais forte do trecho, em maiúsculas.
- IA opcional (`CURADORIA` no .env: auto | claude | ollama | desligada). `auto` usa Claude se houver
  `ANTHROPIC_API_KEY`, senão Ollama se estiver rodando, senão só as regras. Falhou ou demorou → regras.
  A IA recebe só o texto da fala, nunca o vídeo.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from clipper.postprocess.captions import WordLike, is_keyword, norm

FILLERS = {"e", "eh", "ah", "uh", "hum", "hmm", "entao", "tipo", "assim", "bom", "bem", "enfim", "voltando",
           "so", "yeah", "um", "uhm", "like", "okay", "ok", "ne", "ai", "da", "aham", "beleza", "pois"}


@dataclass
class Curation:
    start: float
    end: float
    nota: int
    motivos: list[str] = field(default_factory=list)
    gancho: str = ""
    post: str = ""
    fonte: str = "regras"   # regras | claude | ollama

    def to_meta(self) -> dict:
        return asdict(self)


# ---------- frases ----------
def sentences(words: Sequence[WordLike], gap: float = 0.5) -> list[list[WordLike]]:
    out: list[list[WordLike]] = []
    cur: list[WordLike] = []
    for w in words:
        if cur and (w.start - cur[-1].end >= gap or cur[-1].text.endswith((".", "!", "?"))):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def _starts(words: Sequence[WordLike], gap: float = 0.35) -> list[int]:
    return [i for i, w in enumerate(words)
            if i == 0 or w.start - words[i - 1].end >= gap or words[i - 1].text.endswith((".", "!", "?"))]


def smart_window(words: Sequence[WordLike], duration: float, peak: float, min_dur: float = 15.0,
                 max_dur: float = 60.0) -> tuple[float, float, list[str]]:
    """(início, fim, notas) dentro de [0, duration]. O pico costuma vir alguns segundos depois do lance
    (o chat reage com atraso), por isso o início mira ~15 s antes do pico."""
    notes: list[str] = []
    min_dur = min(min_dur, duration)
    if not words:
        return 0.0, duration, ["sem fala: trecho inteiro"]
    target = peak - 15.0
    starts = [i for i in _starts(words) if max(0.0, peak - 32) <= words[i].start <= peak - 3]
    if starts:
        i = min(starts, key=lambda j: abs(words[j].start - target))
        skipped = 0
        while i + 1 < len(words) and norm(words[i].text) in FILLERS and words[i + 1].start <= peak - 3:
            i += 1
            skipped += 1
        if skipped:
            notes.append(f"pulou {skipped} palavra(s) de enrolação no início")
        start = max(0.0, words[i].start - 0.3)
        # se a palavra anterior termina colada, não corta no meio dela
        if i > 0 and words[i - 1].end > start:
            start = max(0.0, min(words[i].start - 0.05, words[i - 1].end))
        notes.append("começa no início de uma frase")
    else:
        start = max(0.0, peak - 15.0)
    end = duration
    for j, w in enumerate(words):
        if w.end < peak + 3 or w.start < start:
            continue
        nxt = words[j + 1].start if j + 1 < len(words) else None
        if w.text.endswith((".", "!", "?")) or nxt is None or nxt - w.end >= 0.6:
            end = min(duration, w.end + 0.5)
            notes.append("termina no fim da reação")
            break
    if end - start < min_dur:
        end = min(duration, start + min_dur)
        start = max(0.0, end - min_dur)
    if end - start > max_dur:
        end = start + max_dur
    return round(start, 2), round(end, 2), notes


# ---------- nota ----------
def local_score(words: Sequence[WordLike], start: float, end: float, signal: float | None,
                gatilho: str | None) -> tuple[int, list[str]]:
    inside = [w for w in words if start <= w.start < end]
    dur = max(end - start, 1.0)
    motivos: list[str] = []
    if gatilho == "manual":
        pts_sinal, motivos_sinal = 25.0, "você marcou na hora"
    elif signal is not None:
        pts_sinal = max(0.0, min(1.0, (signal - 0.4) / 0.6)) * 35
        motivos_sinal = f"pico da live {signal:.2f}"
    else:
        pts_sinal, motivos_sinal = 15.0, "sem dados da live"
    motivos.append(motivos_sinal)
    rate = len(inside) / dur
    pts_fala = max(0.0, min(1.0, rate / 2.2)) * 20
    hits = sum(1 for w in inside if is_keyword(w.text))
    pts_reacao = min(hits, 8) / 8 * 25
    if hits:
        motivos.append(f"{hits} palavra(s) de reação")
    pts_emocao = 5.0 if any("!" in w.text for w in inside) else 0.0
    abertura = [w for w in inside if w.start < start + 3]
    pts_gancho = 10.0 if len(abertura) >= 3 else 0.0
    if pts_gancho:
        motivos.append("fala logo no começo")
    else:
        motivos.append("começo calado")
    penal = 0.0
    if inside and norm(inside[0].text) in FILLERS:
        penal += 8
        motivos.append("abre com enrolação")
    if len(inside) < 8:
        penal += 25
        motivos.append("quase sem fala")
    nota = round(pts_sinal + pts_fala + pts_reacao + pts_emocao + pts_gancho - penal)
    return max(1, min(99, nota)), motivos


def local_hook(words: Sequence[WordLike], start: float, end: float, nome: str = "") -> str:
    best, best_score = None, -1.0
    for s in sentences([w for w in words if start <= w.start < end]):
        n = len(s)
        if n < 2:
            continue
        txt = " ".join(w.text for w in s)
        score = 2 * sum(is_keyword(w.text) for w in s) + txt.count("!") + (2 if 3 <= n <= 8 else 0)
        if score > best_score:
            best, best_score = txt, score
    if not best or best_score < 3:  # nenhuma frase forte: gancho genérico em vez de frase solta sem sentido
        return f"{nome.upper()} NÃO ACREDITOU NISSO" if nome else "OLHA O QUE ACONTECEU NA LIVE"
    t = re.sub(r"\s+", " ", best).strip(" .,…-").upper()
    if len(t) > 45:
        t = t[:42].rsplit(" ", 1)[0] + "…"
    return t


# ---------- IA opcional ----------
PROMPT = """Você escolhe cortes virais de lives de GTA 6 para TikTok/Reels/Shorts.
Streamer: {nome}. Trecho de {dur:.0f} s; o pico de reação do chat foi em {peak:.0f} s.
Fala com tempos (segundos desde o início do trecho):
{fala}

Responda SÓ um JSON: {{"nota": 0-99, "inicio": s, "fim": s, "gancho": "...", "porque": "...", "post": "..."}}
Regras:
- nota: 90+ qualquer um para de rolar o feed; 70-89 bom; abaixo de 50 se precisa de contexto, é enrolação,
  propaganda, leitura de doação ou fala picada.
- inicio/fim: {min_dur:.0f} a {max_dur:.0f} s de duração; comece 1-2 s antes da frase que prende, nunca no meio de
  palavra nem com "é...", "então...", "tipo"; termine logo depois da reação.
- gancho: título curto (até 45 letras) em MAIÚSCULAS, na língua da live, sem contar o final.
- post: 1 frase + 4 a 6 hashtags, sempre com #gta6."""


def _fala(words: Sequence[WordLike]) -> str:
    return "\n".join(f"[{s[0].start:.1f}] " + " ".join(w.text for w in s) for s in sentences(words))


def parse_json_loose(text: str) -> dict | None:
    t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", (text or "").strip())
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    chunk = re.sub(r",\s*([\]}])", r"\1", t[a:b + 1])
    try:
        d = json.loads(chunk)
    except json.JSONDecodeError:
        return None
    return d if isinstance(d, dict) else None


def provider() -> str:
    mode = os.environ.get("CURADORIA", "auto").strip().lower()
    if mode in ("desligada", "off", "regras", "nao", "não"):
        return "regras"
    if mode in ("claude", "anthropic") or (mode == "auto" and os.environ.get("ANTHROPIC_API_KEY")):
        return "claude" if os.environ.get("ANTHROPIC_API_KEY") else "regras"
    if mode in ("ollama", "auto") and _ollama_model():
        return "ollama"
    return "regras"


def _ollama_url() -> str:
    return os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


def _ollama_model() -> str | None:
    import httpx

    want = os.environ.get("OLLAMA_MODELO", "").strip()
    try:
        tags = httpx.get(f"{_ollama_url()}/api/tags", timeout=1.0).json().get("models", [])
    except Exception:  # noqa: BLE001 — Ollama não está rodando
        return None
    names = [m.get("name", "") for m in tags]
    if want:
        return want if any(n.startswith(want) for n in names) else None
    return names[0] if names else None


def ask_llm(prompt: str, kind: str, timeout: float = 25.0) -> str | None:
    import httpx

    try:
        if kind == "claude":
            r = httpx.post("https://api.anthropic.com/v1/messages", timeout=timeout,
                           headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                                    "anthropic-version": "2023-06-01", "content-type": "application/json"},
                           json={"model": os.environ.get("CURADORIA_MODELO", "claude-haiku-5-5"),
                                 "max_tokens": 500, "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            return "".join(b.get("text", "") for b in r.json().get("content", []))
        if kind == "ollama":
            model = _ollama_model()
            if not model:
                return None
            r = httpx.post(f"{_ollama_url()}/api/generate", timeout=max(timeout, 90.0),
                           json={"model": model, "prompt": prompt, "stream": False, "format": "json",
                                 "options": {"temperature": 0.2}})
            r.raise_for_status()
            return str(r.json().get("response", ""))
    except Exception:  # noqa: BLE001 — IA é opcional
        return None
    return None


def _num(v: object, default: float) -> float:
    try:
        return float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def curate(words: Sequence[WordLike], duration: float, peak: float | None, signal: float | None = None,
           gatilho: str | None = None, nome: str = "", min_dur: float = 15.0, max_dur: float = 60.0,
           smart: bool = True, use_llm: bool = True) -> Curation:
    pk = peak if peak is not None else max(0.0, duration - 10.0)
    if smart:
        start, end, notes = smart_window(words, duration, pk, min_dur, max_dur)
    else:
        start, end, notes = 0.0, duration, []
    nota, motivos = local_score(words, start, end, signal, gatilho)
    cur = Curation(start, end, nota, notes + motivos, local_hook(words, start, end, nome))
    kind = provider() if use_llm and words else "regras"
    if kind == "regras":
        return cur
    prompt = PROMPT.format(nome=nome or "streamer", dur=duration, peak=pk, fala=_fala(words),
                           min_dur=min(min_dur, duration), max_dur=max_dur)
    data = parse_json_loose(ask_llm(prompt, kind) or "")
    if not data:
        cur.motivos.append(f"IA ({kind}) não respondeu: nota por regras")
        return cur
    s, e = _num(data.get("inicio"), start), _num(data.get("fim"), end)
    s, e = max(0.0, min(s, duration)), max(0.0, min(e, duration))
    if smart and min(min_dur, duration) - 0.5 <= e - s <= max_dur + 0.5:
        cur.start, cur.end = round(s, 2), round(e, 2)
    ia_nota = int(max(1, min(99, _num(data.get("nota"), nota))))
    cur.nota = round(0.7 * ia_nota + 0.3 * nota)
    gancho = str(data.get("gancho") or "").strip().upper()
    if 3 <= len(gancho) <= 60:
        cur.gancho = gancho
    cur.post = str(data.get("post") or "").strip()
    porque = str(data.get("porque") or "").strip()
    cur.motivos = ([f"IA: {porque}"] if porque else []) + cur.motivos
    cur.fonte = kind
    return cur
