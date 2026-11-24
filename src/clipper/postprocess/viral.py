"""Títulos, gancho e textos de post no padrão dos cortes que mais viralizam (pesquisa de 18/11/2026).

O que a pesquisa e os perfis de referência (KaBuM, Shorts from Brazuka) mostram:
- O título e os 3 primeiros segundos decidem se o Short passa do público de teste.
- No lançamento as pessoas PESQUISAM "nome do streamer + GTA 6": os dois vão no começo do título.
- Frase que descreve o momento ("ALANZOKA VENDO O MAPA DE GTA 6 PELA PRIMEIRA VEZ", "O REALISMO NO GTA VI"),
  nunca um pedaço solto da fala com reticências.
- Poucas hashtags: 2–3 no YouTube, 3–5 no TikTok, sempre #gta6 e o nome do streamer.

Sem IA, o tipo do momento sai das palavras da fala E do chat (o chat diz o que o público viu: "KKKK", "BUG").
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence

# tipo do momento → (palavras-chave na fala/chat, títulos, gancho do vídeo, emoji, pergunta para comentários)
MOMENTS: dict[str, dict] = {
    "risada": {
        "palavras": ("kkk", "kkkk", "hahaha", "rsrs", "kekw", "lul", "omegalul", "risada", "rindo", "morri"),
        "titulos": ["{N} não aguentou e CHOROU DE RIR no GTA 6", "{N} morrendo de rir no GTA 6 kkkkk",
                    "O GTA 6 fez o {N} PERDER A LINHA de tanto rir"],
        "gancho": "{N} CHOROU DE RIR NO GTA 6", "emoji": "😂",
        "pergunta": "Você também ia rir? 😂"},
    "policia": {
        "palavras": ("policia", "polícia", "estrela", "estrelas", "procurado", "viatura", "fuga", "perseguicao",
                     "perseguição", "cops", "wanted", "prenderam", "preso"),
        "titulos": ["{N} em uma PERSEGUIÇÃO INSANA no GTA 6", "A polícia do GTA 6 não perdoa o {N}",
                    "{N} tentou fugir da polícia no GTA 6 e..."],
        "gancho": "A POLÍCIA DO GTA 6 É INSANA", "emoji": "🚨",
        "pergunta": "Ele escapava ou não? 🚨"},
    "morte": {
        "palavras": ("morreu", "morri", "mataram", "matou", "morte", "capotou", "bateu", "acidente", "explodiu",
                     "explosao", "explosão", "atropelou"),
        "titulos": ["{N} não esperava ISSO no GTA 6", "O pior jeito de morrer no GTA 6",
                    "{N} capotou feio no GTA 6"],
        "gancho": "{N} NÃO ESPERAVA ISSO NO GTA 6", "emoji": "💀",
        "pergunta": "Qual foi o pior acidente que você já viu? 💀"},
    "realismo": {
        "palavras": ("real", "realismo", "realista", "grafico", "gráfico", "graficos", "detalhe", "detalhes",
                     "fisica", "física", "agua", "água", "lindo", "absurdo", "bizarro", "parece"),
        "titulos": ["O REALISMO do GTA 6 deixou o {N} sem palavras", "{N} achou um detalhe ABSURDO no GTA 6",
                    "Esse detalhe do GTA 6 é surreal"],
        "gancho": "O REALISMO NO GTA 6 É ABSURDO", "emoji": "🤯",
        "pergunta": "Você tinha reparado nesse detalhe? 🤯"},
    "carro": {
        "palavras": ("carro", "carros", "corsa", "moto", "pneu", "tunar", "tunagem", "personalizacao",
                     "personalização", "garagem", "drift", "velocidade"),
        "titulos": ["A personalização de carros no GTA 6 está INSANA", "{N} testando os carros do GTA 6",
                    "{N} mostrou o carro mais absurdo do GTA 6"],
        "gancho": "OS CARROS NO GTA 6 ESTÃO INSANOS", "emoji": "🔥",
        "pergunta": "Qual carro você quer tunar primeiro? 🏎️"},
    "mapa": {
        "palavras": ("mapa", "cidade", "vice", "leonida", "praia", "explorar", "lugar", "missao", "missão"),
        "titulos": ["{N} vendo o mapa de GTA 6 pela PRIMEIRA VEZ", "{N} explorando Vice City no GTA 6",
                    "O tamanho do mapa do GTA 6 assustou o {N}"],
        "gancho": "{N} VENDO O MAPA DO GTA 6 PELA PRIMEIRA VEZ", "emoji": "🗺️",
        "pergunta": "Pra onde você vai primeiro em Vice City? 🌴"},
    "bug": {
        "palavras": ("bug", "bugou", "bugado", "glitch", "travou", "voando"),
        "titulos": ["O GTA 6 BUGOU na live do {N}", "{N} achou um bug bizarro no GTA 6",
                    "Esse bug do GTA 6 é muito engraçado"],
        "gancho": "O GTA 6 BUGOU NA LIVE", "emoji": "🤣",
        "pergunta": "Já viu um bug assim? 🤣"},
    "assalto": {
        "palavras": ("assalto", "assaltar", "banco", "roubo", "roubar", "roubei", "cofre"),
        "titulos": ["{N} tentando ROUBAR no GTA 6", "O assalto do {N} no GTA 6", "{N} e o roubo no GTA 6 kkkk"],
        "gancho": "{N} TENTANDO ROUBAR NO GTA 6", "emoji": "💰",
        "pergunta": "Você roubava ou não? 💰"},
    "dinheiro": {
        "palavras": ("dinheiro", "grana", "pagar", "paguei", "pix", "comprar", "comprei", "loja", "preco", "preço",
                     "caro", "barato", "milhao", "milhão", "rico"),
        "titulos": ["O dinheiro no GTA 6 é outro nível", "{N} descobrindo quanto custa tudo no GTA 6",
                    "{N} e as compras no GTA 6 kkkk"],
        "gancho": "O DINHEIRO NO GTA 6 É OUTRO NÍVEL", "emoji": "💸",
        "pergunta": "Qual a primeira coisa que você compraria? 💸"},
    "susto": {
        "palavras": ("caraca", "caramba", "mds", "socorro", "meu deus", "que isso", "uau", "omg", "pqp",
                     "nao acredito", "não acredito"),
        "titulos": ["{N} NÃO ACREDITOU no que viu no GTA 6", "A reação do {N} no GTA 6 kkkk",
                    "{N} ficou CHOCADO com o GTA 6"],
        "gancho": "{N} NÃO ACREDITOU NO QUE VIU", "emoji": "😱",
        "pergunta": "Qual seria a sua reação? 😱"},
}
# Sem tipo reconhecido: títulos neutros, que não afirmam nada que talvez não tenha acontecido (22/11).
GENERIC = {"titulos": ["{N} no GTA 6", "{N} jogando GTA 6", "Momento do {N} no GTA 6"],
           "gancho": "{N} NO GTA 6", "emoji": "🎮", "pergunta": "O que você achou? 👀"}

# Tipos que afirmam uma emoção do streamer: só valem se a FALA mostrar. O chat rindo ("KKKK" sempre aparece)
# não quer dizer que o streamer riu — era isso que gerava "X chorou de rir" em quase todo corte (22/11).
EMOCOES = {"risada", "susto"}
CHAT_MIN_FRACAO = 0.25   # o chat só pesa num tipo se 1/4 das mensagens falarem disso


def norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _kinds_in(text: str) -> set[str]:
    t = " " + norm(text) + " "
    found = set()
    for kind, m in MOMENTS.items():
        for p in m["palavras"]:
            pn = norm(p)
            if (pn.startswith("kk") and re.search(r"k{3,}", t)) or f" {pn} " in t or (len(pn) >= 5 and pn in t):
                found.add(kind)
                break
    return found


def classify(texts: Iterable[str], chat: Iterable[str] = ()) -> tuple[str | None, dict[str, float]]:
    """Tipo do momento. A FALA decide; o chat só reforça um assunto quando boa parte dele fala disso.

    - risada/susto (emoções do streamer) só pela fala;
    - chat conta 1 ponto por tipo se ≥ 25% das mensagens citarem o assunto (não por mensagem: 200 "KKKK"
      não valem mais que a fala);
    - "susto" só ganha se não houver nada mais específico. None se nada bater.
    """
    score: Counter[str] = Counter()
    for t in texts:
        for k in _kinds_in(t):
            score[k] += 1.0
    msgs = [c for c in chat if str(c).strip()]
    if msgs:
        hits: Counter[str] = Counter()
        for c in msgs:
            hits.update(_kinds_in(c))
        for k, n in hits.items():
            if k not in EMOCOES and n / len(msgs) >= CHAT_MIN_FRACAO:
                score[k] += 1.0
    if not score:
        return None, {}
    best = max(score, key=lambda k: (score[k] - (1.5 if k == "susto" else 0), score[k]))
    return best, dict(score)


def _name(nome: str) -> str:
    return (nome or "o streamer").strip()


def hook_for(kind: str | None, nome: str) -> str:
    m = MOMENTS.get(kind or "", GENERIC)
    return m["gancho"].format(N=_name(nome).upper())


def titles_for(kind: str | None, nome: str) -> list[str]:
    m = MOMENTS.get(kind or "", GENERIC)
    ts = sorted(m["titulos"], key=lambda t: not t.startswith("{N}"))   # o nome do streamer primeiro (busca)
    return [f"{t.format(N=_name(nome))} {m['emoji']}" for t in ts]


def tag(s: str) -> str:
    return "#" + re.sub(r"\W+", "", norm(s))


def hashtags(nome: str, rede: str) -> list[str]:
    """Poucas e certeiras: o YouTube usa as 3 primeiras; o TikTok aceita 3–5."""
    t = tag(nome) if nome else ""
    if rede == "youtube":
        return [x for x in ("#gta6", t, "#shorts") if x]
    return [x for x in ("#gta6", t, "#gtavi", "#gta6brasil", "#cortes") if x]


def question_from_post(post: str) -> str:
    """A pergunta que a IA escreveu para este corte (sem as hashtags), ou "" se não houver."""
    t = re.sub(r"(?:\s*[#@][\w.]+)+\s*$", "", (post or "").strip()).strip()
    return t if 6 <= len(t) <= 140 and "?" in t else ""


CTA = "Se inscreva e ative o 🔔 pra mais cortes da live."
COMENTA = "Comenta aí 👇"
_GENERICAS = {"gta6", "gtavi", "gta", "shorts", "cortes", "grandtheftauto6", "gta6gameplay", "viral"}


def topic_tags(words: Sequence[str] | None, limite: int = 4) -> list[str]:
    """Hashtags do assunto do corte (a IA manda "urso", "polícia"…): sem espaço, minúsculas, sem repetir as fixas."""
    out: list[str] = []
    for w in words or []:
        core = re.sub(r"[^\w]", "", str(w).lower().lstrip("#"))
        if len(core) < 2 or core in _GENERICAS or f"#{core}" in out:
            continue
        out.append(f"#{core}")
    return out[:limite]


def youtube_title(title: str, nome: str) -> str:
    """Os cortes que bombam põem hashtags no próprio título (viram links): KonnorzinClips, 5,2 mil views, usa
    "#shorts #loudcoringa #coringa #coringaloud #cortesloudcoringa…"; Kosky, 232 mil, "#kosky #gtavi #gta6".
    Entram em ordem enquanto couberem nos 100 caracteres do YouTube."""
    title = " ".join(str(title).split())
    t = tag(nome) if nome else ""
    cands = ["#gta6", t, f"#cortes{t[1:]}" if t else "", "#gtavi", "#shorts"]
    out = title
    for h in dict.fromkeys(x for x in cands if x):
        if h.lower() in out.lower().split():
            continue
        if len(out) + 1 + len(h) > 100:
            break
        out = f"{out} {h}"
    return out


def post_texts(nome: str, platform_label: str, source_url: str, kind: str | None, title: str,
               pergunta: str = "", contexto: str = "", tags: Sequence[str] | None = None) -> dict:
    """Descrição do YouTube e legenda do TikTok no formato do corte que mais rendeu no canal (spec 015).

    contexto (frase com suspense) → pergunta + "Comenta aí 👇" → convite pra se inscrever → crédito (Art. III)
    → 3 hashtags (aparecem em cima do título) → hashtags de busca (streamer + "cortes", GTA VI, assunto).
    `pergunta`/`contexto`/`tags` vêm da IA; sem ela, a pergunta do tipo do momento (ou a neutra).
    """
    m = MOMENTS.get(kind or "", GENERIC)
    q = (pergunta or m["pergunta"]).strip()
    q_line = q if "comenta" in q.lower() else f"{q} {COMENTA}"
    nm = _name(nome)
    t = tag(nome) if nome else ""
    credito = f"🎮 Créditos: {nm} ({platform_label}) — live completa: {source_url}"
    assunto = topic_tags(tags)
    busca = ["#gtavi", "#grandtheftauto6", "#gta6gameplay"]
    if t:
        busca += [f"{t}cortes", f"#cortes{t[1:]}"]
    contexto = " ".join(str(contexto or "").split())
    yt = [x for x in (contexto, q_line) if x] + ["", CTA, credito, "",
                                                 " ".join(hashtags(nome, "youtube")),
                                                 " ".join(dict.fromkeys(busca + assunto))]
    tk_tags = [x for x in ("#gta6", t, "#gtavi", f"{t}cortes" if t else "#cortes",
                           (assunto or ["#gta6brasil"])[0]) if x]
    tk = [title] + ([contexto] if contexto else []) + [q_line, credito, " ".join(dict.fromkeys(tk_tags))]
    return {"youtube": "\n".join(yt), "tiktok": "\n".join(tk)}


def bad_hook(text: str) -> bool:
    """Gancho que parece pedaço de fala (reticências, muito longo, sem verbo de ação reconhecível)."""
    t = (text or "").strip()
    return not t or t.endswith(("…", "...")) or len(t) > 56 or len(t.split()) > 10


def chat_texts(chat: Sequence | None) -> list[str]:
    return [str(c[2]) for c in (chat or []) if len(c) >= 3]
