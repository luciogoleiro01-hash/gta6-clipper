"""Legenda traduzida para pt-BR (spec 008, T801).

Lives em outro idioma (ex.: IShowSpeed em inglês): o Whisper transcreve no idioma da live, a fala é dividida em
frases curtas e cada frase é traduzida pela mesma IA da curadoria (Claude se houver `ANTHROPIC_API_KEY`, senão
Ollama rodando no PC). Cada frase traduzida ocupa o tempo da frase original; dentro dela, as palavras recebem
tempo proporcional ao tamanho, e a legenda continua com os blocos de sempre.

Sem IA disponível ou resposta inválida → None (o clipe sai com a legenda no idioma original e um aviso).
Só o texto da fala vai para a IA, nunca o vídeo.
"""

from __future__ import annotations

from collections.abc import Sequence

from clipper.postprocess.captions import W_, WordLike, words_from_lines
from clipper.postprocess.curation import ask_llm, parse_json_loose, provider, sentences

NOMES = {"en": "inglês", "es": "espanhol", "fr": "francês", "it": "italiano", "de": "alemão", "ar": "árabe",
         "ru": "russo", "tr": "turco", "pl": "polonês", "ko": "coreano", "ja": "japonês", "zh": "chinês",
         "nl": "holandês"}
TENTATIVAS = 3
MAX_PALAVRAS = 14   # frase longa é cortada: legenda traduzida fica perto do que está sendo dito

PROMPT = """Traduza as falas de uma live de GTA 6 do {idioma} para o português do Brasil, para legenda de corte.
Regras:
- português falado e natural de streamer brasileiro (mano, caraca, cara, tá ligado, que isso), não tradução literal;
- curto: cada linha no máximo do tamanho da original;
- mantenha nomes próprios (Lucia, Jason, Vice City) e gírias de jogo conhecidas;
- palavrão pesado vira versão leve ("porra" → "caramba"), nada de ofensa;
- exatamente {n} linhas, na mesma ordem, uma tradução por linha.
Responda só com JSON: {{"linhas": ["...", "..."]}}

Falas:
{falas}"""


def phrases(words: Sequence[WordLike]) -> list[list[WordLike]]:
    out: list[list[WordLike]] = []
    for s in sentences(words):
        for i in range(0, len(s), MAX_PALAVRAS):
            out.append(list(s[i:i + MAX_PALAVRAS]))
    return out


def translate_lines(lines: Sequence[str], src: str, kind: str | None = None) -> list[str] | None:
    if not lines:
        return []
    kind = kind or provider()
    if kind == "regras":
        return None
    falas = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(lines))
    prompt = PROMPT.format(idioma=NOMES.get(src, src), n=len(lines), falas=falas)
    for _ in range(TENTATIVAS):  # modelo local às vezes erra o número de linhas ou demora: tenta de novo
        raw = ask_llm(prompt, kind, timeout=40.0, max_tokens=1500)
        d = parse_json_loose(raw or "")
        got = d.get("linhas") if d else None
        if isinstance(got, list) and len(got) == len(lines):
            out = [str(x).strip().lstrip("0123456789. ").strip() for x in got]
            if all(out):
                return out
    return None


def translate_words(words: Sequence[WordLike], src: str, kind: str | None = None) -> list[W_] | None:
    """Palavras no idioma da live → palavras em pt-BR com tempo. None se não deu para traduzir."""
    ph = phrases(words)
    if not ph:
        return []
    lines = translate_lines([" ".join(w.text for w in p) for p in ph], src, kind)
    if lines is None:
        return None
    blocks = [[p[0].start, max(p[-1].end, p[0].start + 0.4), t] for p, t in zip(ph, lines, strict=True)]
    return words_from_lines(blocks, lines)


def status() -> dict:
    """Para a tela Sistema: dá para traduzir agora?"""
    kind = provider()
    return {"disponivel": kind != "regras", "via": {"claude": "Claude (ANTHROPIC_API_KEY)",
                                                     "ollama": "Ollama no PC"}.get(kind, "nenhuma")}
