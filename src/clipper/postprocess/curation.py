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


DIMENSOES = ("gancho", "engajamento", "valor", "compartilhamento")  # 0–25 cada; a nota é a soma (US19)


@dataclass
class Curation:
    start: float
    end: float
    nota: int
    motivos: list[str] = field(default_factory=list)
    gancho: str = ""
    post: str = ""
    fonte: str = "regras"   # regras | claude | ollama
    notas: dict[str, int] = field(default_factory=dict)
    tipo_gancho: str = "fala"
    relevancia: int = 0
    titulo: str = ""
    subtitulo: str = ""     # linha menor embaixo do título no vídeo, ex.: "(FARELO É A CARA DO ALAN)"
    momento: str = ""       # risada, policia, realismo... (viral.MOMENTS)
    contexto: str = ""      # 1ª linha da descrição: o momento contado com suspense (spec 015)
    pergunta: str = ""      # pergunta que puxa comentário
    tags: list[str] = field(default_factory=list)   # assunto do corte, vira hashtag: urso, polícia…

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
    end_found = False
    for j, w in enumerate(words):
        if w.end < peak + 3 or w.start < start:
            continue
        nxt = words[j + 1].start if j + 1 < len(words) else None
        if w.text.endswith((".", "!", "?")) or nxt is None or nxt - w.end >= 0.6:
            end = min(duration, w.end + 0.5)
            end_found = True
            notes.append("termina no fim da reação")
            break
    # Duração conforme o momento (30–60 s): se o streamer vinha falando sem parar antes do lance, volta frase a
    # frase para incluir a história; uma reação solta fica curta.
    if starts and end_found:
        all_starts = _starts(words)
        k = next((n for n, i in enumerate(all_starts) if words[i].start >= start), None)
        extended = 0
        while k is not None and k > 0:
            prev_i = all_starts[k - 1]
            cur_i = all_starts[k]
            gap = words[cur_i].start - words[cur_i - 1].end if cur_i > 0 else 99.0
            new_start = max(0.0, words[prev_i].start - 0.3)
            if gap > 1.5 or end - new_start > max_dur or norm(words[prev_i].text) in FILLERS:
                break
            start, k = new_start, k - 1
            extended += 1
        if extended:
            notes.append(f"incluiu {extended} frase(s) de contexto antes do lance")
    if end - start < min_dur:
        end = min(duration, start + min_dur)
        start = max(0.0, end - min_dur)
    if end - start > max_dur:
        end = start + max_dur
    return round(start, 2), round(end, 2), notes


# ---------- análise em quatro notas (US19) ----------
_LAUGH = re.compile(r"^(k{3,}|(ha){2,}h?|(rs){2,}|(he){2,}|kk+|rindo|risada|zoeira|piada|engracado)$")
SURPRESA = {"caraca", "caramba", "mds", "nossa", "socorro", "uau", "omg", "wow", "absurdo", "insano", "surreal",
            "bizarro", "impossivel", "mentira", "porra", "caralho", "pqp", "merda", "jesus", "cacete", "eita", "vixe",
            "naooo", "naoooo", "insane", "crazy", "what"}
DESCOBERTA = {"olha", "olhem", "descobri", "segredo", "easter", "egg", "detalhe", "primeira", "nunca", "escondido",
              "achei", "reparou", "repara", "novidade", "mapa", "real", "realista", "graficos", "grafico"}
PERGUNTA = {"que", "porque", "por", "como", "quem", "cade", "onde", "qual", "sera", "quanto", "oq", "pq", "why",
            "what", "how", "who", "where"}
GTA = {"gta", "vice", "city", "leonida", "lucia", "jason", "rockstar", "policia", "procurado", "estrelas", "assalto",
       "banco", "carro", "moto", "missao", "cops", "heist", "wanted", "mapa", "praia", "miami"}


def _clamp(v: float, hi: int = 25) -> int:
    return int(max(0, min(hi, round(v))))


def _is_laugh(w: str) -> bool:
    return bool(_LAUGH.match(norm(w)))


def _is_surprise(w: str) -> bool:
    n = norm(w)
    return n in SURPRESA or bool(re.match(r"^na+o{3,}$", n))


@dataclass
class Analysis:
    notas: dict[str, int]
    tipo_gancho: str
    relevancia: int
    motivos: list[str]

    @property
    def nota(self) -> int:
        return max(1, min(99, sum(self.notas.values())))


def analyze(words: Sequence[WordLike], start: float, end: float, signal: float | None,
            gatilho: str | None) -> Analysis:
    """Gancho, Engajamento, Valor e Compartilhamento (0–25) por regras locais, com motivos em pt-BR."""
    inside = [w for w in words if start <= w.start < end]
    dur = max(end - start, 1.0)
    motivos: list[str] = []
    opening = [w for w in inside if w.start < start + 3]
    first = sentences(inside)[0] if inside else []
    first_txt = " ".join(w.text for w in first)
    laughs = [w for w in inside if _is_laugh(w.text)]
    surprises = [w for w in inside if _is_surprise(w.text)]
    discover = [w for w in inside if norm(w.text) in DESCOBERTA]
    gta = [w for w in inside if norm(w.text) in GTA]
    hot = [w for w in inside if is_keyword(w.text) or _is_laugh(w.text) or _is_surprise(w.text)]
    question = "?" in first_txt or (bool(first) and norm(first[0].text) in PERGUNTA)

    # Gancho: os 3 primeiros segundos prendem?
    g = 8 if len(opening) >= 3 else (4 if opening else 0)
    if any(is_keyword(w.text) or _is_surprise(w.text) or _is_laugh(w.text) for w in first):
        g += 7
    if question:
        g += 6
    if "!" in first_txt or any(_is_laugh(w.text) for w in first):
        g += 4
    if inside and norm(inside[0].text) in FILLERS:
        g -= 6
        motivos.append("abre com enrolação")
    motivos.append("fala logo no começo" if len(opening) >= 3 else "começo calado")

    # Engajamento: o quanto a live reagiu (chat/volume) + intensidade da fala
    if gatilho == "manual":
        e, why = 15.0, "você marcou na hora"
    elif signal is not None:
        e, why = max(0.0, min(1.0, (signal - 0.4) / 0.6)) * 17, f"pico da live {signal:.2f}"
    else:
        e, why = 6.0, "sem dados da live"
    e += min(len(hot), 8)
    motivos.append(why)
    if hot:
        motivos.append(f"{len(hot)} palavra(s) de reação")

    # Valor: tem conteúdo (fala, jogo, descoberta) e duração boa?
    if len(inside) < 8:
        v = 3.0
        motivos.append("quase sem fala")
    else:
        v = min(1.0, len(inside) / dur / 2.2) * 9 + min(len(gta), 3) * 2 + min(len(discover), 2) * 3
        v += 4 if 20 <= dur <= 60 else 1
        if gta:
            motivos.append("fala do jogo")
        if discover:
            motivos.append("descoberta/detalhe")

    # Compartilhamento: humor, choque, emoção que a pessoa manda pros amigos
    c = min(len(laughs), 3) * 4 + min(len(surprises), 3) * 3 + min(len(hot) // 3, 2) * 2
    if laughs:
        motivos.append("humor")
    if surprises:
        motivos.append("surpresa/choque")

    early = [w for w in inside if w.start < start + 6]
    if not inside:
        tipo = "silêncio"
    elif question:
        tipo = "pergunta"
    elif any(_is_laugh(w.text) for w in early):
        tipo = "humor"
    elif any(_is_surprise(w.text) for w in early):
        tipo = "reação"
    elif any(norm(w.text) in DESCOBERTA for w in early):
        tipo = "descoberta"
    else:
        tipo = "fala"
    spoken = sum(max(0.0, w.end - w.start) for w in inside)
    relevancia = int(max(0, min(100, round(100 * spoken / (0.6 * dur)))))
    notas = {"gancho": _clamp(g), "engajamento": _clamp(e), "valor": _clamp(v), "compartilhamento": _clamp(c)}
    return Analysis(notas, tipo, relevancia, motivos)


def local_score(words: Sequence[WordLike], start: float, end: float, signal: float | None,
                gatilho: str | None) -> tuple[int, list[str]]:
    """Nota total (soma das quatro) e motivos — compatível com a versão de uma nota só."""
    a = analyze(words, start, end, signal, gatilho)
    order = ["você marcou na hora", "pico da live", "sem dados da live"]
    first = [m for m in a.motivos if any(m.startswith(o) for o in order)]
    return a.nota, first + [m for m in a.motivos if m not in first]


def short_title(hook: str, nome: str) -> str:
    """Título curto para o painel (ex.: "Gaules E A Polícia" → "Gaules e a polícia")."""
    t = hook.strip(" .!?…").capitalize()
    if not t or t.startswith("Olha o que aconteceu"):
        return f"{nome} no GTA 6" if nome else "Momento da live"
    return t if len(t) <= 40 else t[:38].rsplit(" ", 1)[0] + "…"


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
        return f"{nome.upper()} NO GTA 6" if nome else "MOMENTO DA LIVE NO GTA 6"
    t = re.sub(r"\s+", " ", best).strip(" .,…-").upper()
    if len(t) > 45:
        t = t[:42].rsplit(" ", 1)[0] + "…"
    return t


# ---------- IA opcional ----------
PROMPT = """Você é editor de cortes virais de lives de GTA 6 (Shorts/TikTok/Reels) no Brasil, no padrão da KaBuM.
Streamer: {nome}. Trecho de {dur:.0f} s; o pico de reação do chat/volume foi em {peak:.0f} s ({sinal}).
Fala com tempos (segundos desde o início do trecho):
{fala}
Mensagens do chat nesse trecho (amostra): {chat}

Responda SÓ um JSON:
{{"notas": {{"gancho": 0-25, "engajamento": 0-25, "valor": 0-25, "compartilhamento": 0-25}},
 "tipo_gancho": "pergunta|humor|reação|descoberta|polêmica|fala", "relevancia": 0-100,
 "titulo": "...", "gancho": "...", "subtitulo": "...", "inicio": s, "fim": s, "porque": "...",
 "contexto": "...", "pergunta": "...", "tags": ["...", "..."], "post": "..."}}
Regras:
- notas: gancho = os 3 primeiros segundos fazem parar de rolar? engajamento = grito, surto, chat agitado;
  valor = se entende sem contexto; compartilhamento = alguém mandaria pra um amigo? Enrolação, propaganda,
  leitura de doação ou fala picada: notas baixas.
- gancho (texto que fica no vídeo inteiro): frase que DESCREVE o momento, 3 a 8 palavras, MAIÚSCULAS, com o nome
  do streamer ou "GTA 6". Nunca copie um pedaço da fala; nunca termine com reticências. Exemplos que viralizaram:
  "ALANZOKA VENDO O MAPA DE GTA 6 PELA PRIMEIRA VEZ", "A PERSONALIZAÇÃO DE CARROS NO GTA 6 ESTÁ INSANA!",
  "O REALISMO NO GTA VI", "MISSÃO NO GTA PERSEGUIÇÃO", "DA PRA TREINAR NO GTA VI".
- titulo (do post): até 60 letras. Nome do streamer + verbo forte + 1 a 3 palavras-chave em MAIÚSCULAS + "no
  GTA 6" + 1 ou 2 emojis no fim. Conta o que acontece sem entregar o final. Exemplos do canal que mais renderam:
  "Alanzoka foi PERSEGUIDO por um URSO no GTA 6 😱🐻", "Alanzoka CAPOTOU o Corsa no GTA 6 😂🚗",
  "As LIVES do Alanzoka são feitas por IA? 😮". Também funciona suspense em MAIÚSCULAS com "..." no fim, como
  "KOSKY FOI O PRIMEIRO BRASILEIRO..." (232 mil views), ou pergunta que o público vive, como
  "JÁ ACONTECEU COM VOCÊ? 😂". Evite título genérico ("momento épico", "não acreditou").
- contexto: 1 frase de até 110 letras que conta o começo do momento e corta no suspense, com "…" e 1 ou 2 emojis.
  Ex.: "O Alanzoka só queria explorar Leonida… até um URSO aparecer do nada 🐻💨".
- pergunta: 1 pergunta curta que o público responde nos comentários, sobre o momento.
  Ex.: "Você correria ou enfrentaria?". Nada de "você também ia rir?" se ninguém riu.
- tags: 1 a 3 palavras do assunto (sem #), ex.: ["urso", "perseguição"].
- subtitulo: comentário curto e engraçado, até 30 letras, ex.: "FARELO É A CARA DO ALAN" (ou vazio).
- inicio/fim: {min_dur:.0f} a {max_dur:.0f} s, o mais curto que conta a história inteira (20 a 35 s costuma ser o
  melhor); comece no máximo 2 s antes do que prende, nunca com "é...", "então...", "tipo"; termine logo depois da
  reação.
- post: 1 pergunta que puxa comentário + 3 hashtags (#gta6, o nome do streamer e mais uma).
- NUNCA invente: só diga que o streamer riu, chorou, gritou, se assustou ou "não acreditou" se a FALA mostrar
  isso. O chat rindo ("KKKK") não quer dizer que o streamer riu. Sem emoção clara, descreva O QUE ACONTECE
  (o assunto, a ação, a frase dita). Gancho, título e post falam do mesmo assunto da fala."""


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


MODELOS_PREFERIDOS = ("qwen2.5:7b",)   # troque só depois de comparar nos cortes reais (_claude/comparar_modelos.py)


def _ollama_model() -> str | None:
    import httpx

    want = os.environ.get("OLLAMA_MODELO", "").strip()
    tags = None
    for wait in (3.0, 8.0):  # PC ocupado com o Whisper responde devagar; 1 s fazia a tradução desistir à toa
        try:
            tags = httpx.get(f"{_ollama_url()}/api/tags", timeout=wait).json().get("models", [])
            break
        except Exception:  # noqa: BLE001 — Ollama não está rodando (ou ainda não respondeu)
            continue
    if tags is None:
        return None
    names = [m.get("name", "") for m in tags]
    if want:
        return want if any(n.startswith(want) for n in names) else None
    # Sem OLLAMA_MODELO: um da lista testada, nesta ordem (não o último baixado, que pode ser um teste — 22/11)
    for pref in MODELOS_PREFERIDOS:
        if pref in names:
            return pref
    return names[0] if names else None


def _pensa(model: str) -> bool:
    """Modelos que "pensam" antes de responder (e aceitam desligar isso no Ollama)."""
    m = model.lower()
    return any(x in m for x in ("qwen3", "deepseek-r1", "magistral", "gpt-oss"))


def ask_llm(prompt: str, kind: str, timeout: float = 25.0, max_tokens: int = 500) -> str | None:
    import httpx

    try:
        if kind == "claude":
            r = httpx.post("https://api.anthropic.com/v1/messages", timeout=timeout,
                           headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                                    "anthropic-version": "2023-06-01", "content-type": "application/json"},
                           json={"model": os.environ.get("CURADORIA_MODELO", "claude-haiku-5-5"),
                                 "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            return "".join(b.get("text", "") for b in r.json().get("content", []))
        if kind == "ollama":
            model = _ollama_model()
            if not model:
                return None
            # 1ª chamada carrega o modelo na placa (lento com o Whisper ocupando o PC); depois ele fica carregado
            body = {"model": model, "prompt": prompt, "stream": False, "format": "json",
                    "keep_alive": "30m", "options": {"temperature": 0.2}}
            if _pensa(model):
                body["think"] = False   # qwen3/deepseek-r1: sem "pensar em voz alta" (minutos a mais por corte)
            r = httpx.post(f"{_ollama_url()}/api/generate", timeout=max(timeout, 240.0), json=body)
            if r.status_code == 400 and "think" in body:   # Ollama antigo não conhece "think"
                body.pop("think")
                r = httpx.post(f"{_ollama_url()}/api/generate", timeout=max(timeout, 240.0), json=body)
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
           smart: bool = True, use_llm: bool = True, chat: Sequence[str] = ()) -> Curation:
    pk = peak if peak is not None else max(0.0, duration - 10.0)
    if smart:
        start, end, notes = smart_window(words, duration, pk, min_dur, max_dur)
    else:
        start, end, notes = 0.0, duration, []
    an = analyze(words, start, end, signal, gatilho)
    from clipper.postprocess import viral

    falas = [" ".join(w.text for w in s) for s in sentences([w for w in words if start <= w.start < end])]
    kind, _ = viral.classify(falas, chat)
    hook = viral.hook_for(kind, nome)          # frase do momento, no padrão KaBuM (nunca fala solta com "…")
    cur = Curation(start, end, an.nota, notes + an.motivos, hook, notas=dict(an.notas), tipo_gancho=an.tipo_gancho,
                   relevancia=an.relevancia, titulo=viral.titles_for(kind, nome)[0], momento=kind or "")
    kind = provider() if use_llm and words else "regras"
    if kind == "regras":
        return cur
    sinal = ("você marcou na hora" if gatilho == "manual" else
             f"força {signal:.2f}" if signal is not None else "sem dados")
    amostra = " | ".join(list(dict.fromkeys(c.strip() for c in chat if c.strip()))[:40]) or "(sem chat)"
    prompt = PROMPT.format(nome=nome or "streamer", dur=duration, peak=pk, sinal=sinal, fala=_fala(words),
                           chat=amostra[:1500], min_dur=min(min_dur, duration), max_dur=max_dur)
    data = parse_json_loose(ask_llm(prompt, kind) or "")
    if not data:
        cur.motivos.append(f"IA ({kind}) não respondeu: notas por regras")
        return cur
    s, e = _num(data.get("inicio"), start), _num(data.get("fim"), end)
    s, e = max(0.0, min(s, duration)), max(0.0, min(e, duration))
    if smart and min(min_dur, duration) - 0.5 <= e - s <= max_dur + 0.5:
        cur.start, cur.end = round(s, 2), round(e, 2)
    ia = data.get("notas") if isinstance(data.get("notas"), dict) else {}
    for k in DIMENSOES:
        if k in ia:
            cur.notas[k] = _clamp(0.7 * _num(ia[k], cur.notas[k]) + 0.3 * cur.notas[k])
    cur.nota = max(1, min(99, sum(cur.notas.values())))
    if "nota" in data and not ia:  # IA antiga que só devolve a nota total
        cur.nota = round(0.7 * max(1, min(99, _num(data["nota"], cur.nota))) + 0.3 * cur.nota)
    gancho = str(data.get("gancho") or "").strip().upper()
    if 3 <= len(gancho) <= 60 and not viral.bad_hook(gancho):
        cur.gancho = gancho
    sub = str(data.get("subtitulo") or "").strip().strip("()").upper()
    if 2 <= len(sub) <= 40:
        cur.subtitulo = sub
    titulo = str(data.get("titulo") or "").strip()
    if titulo:
        cur.titulo = titulo[:90]
    tipo = str(data.get("tipo_gancho") or "").strip().lower()
    if tipo:
        cur.tipo_gancho = tipo[:20]
    if "relevancia" in data:
        cur.relevancia = int(max(0, min(100, _num(data["relevancia"], cur.relevancia))))
    cur.post = str(data.get("post") or "").strip()
    ctx = " ".join(str(data.get("contexto") or "").split())
    if 10 <= len(ctx) <= 160:
        cur.contexto = ctx
    perg = " ".join(str(data.get("pergunta") or "").split())
    if 5 <= len(perg) <= 120 and "?" in perg:
        cur.pergunta = perg
    raw_tags = data.get("tags") if isinstance(data.get("tags"), list) else []
    cur.tags = [t for t in (str(x).strip().lstrip("#").strip() for x in raw_tags) if 2 <= len(t) <= 30][:3]
    porque = str(data.get("porque") or "").strip()
    cur.motivos = ([f"IA: {porque}"] if porque else []) + cur.motivos
    cur.fonte = kind
    return cur
