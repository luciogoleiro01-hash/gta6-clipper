"""Identidade visual do canal (brand kit) — `config/marca.yaml` (spec 002, FR-031, T201).

Tudo que define a cara dos cortes fica num arquivo que o operador edita sem mexer em código. Arquivo ausente,
chave ausente ou valor inválido → padrão seguro (e um aviso em `Style.avisos`), nunca erro de render.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PATH = ROOT / "config" / "marca.yaml"
_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


@dataclass(frozen=True)
class Style:
    # legenda
    legenda: bool = True                   # false = corte sem legenda (gancho e emojis continuam, se ligados)
    legenda_fonte: str = "auto"            # "auto" = Pricedown em fonts/ se houver, senão Impact
    legenda_tamanho: int = 86
    legenda_cor: str = "#FFE600"           # amarelo dos cortes
    legenda_cor_ativa: str = "#FFFFFF"     # palavra falada no momento
    legenda_cor_destaque: str = "#3CFF6E"  # palavras-chave (reação, nomes do jogo, números)
    legenda_contorno: int = 6
    legenda_palavras_por_bloco: int = 3
    legenda_karaoke: bool = True
    legenda_pulo: int = 114                # escala (%) do "pulo" da palavra ativa
    legenda_estilo: str = "amarelo"        # nome do estilo escolhido no painel (LEGENDA_ESTILOS)
    legenda_maiusculas: bool = True
    legenda_marcador: bool = False         # palavra falada com um "marca-texto" colorido atrás
    legenda_cor_marcador: str = "#7C3AED"
    # gancho
    gancho: bool = True
    gancho_segundos: float = 3.5
    gancho_tamanho: int = 72
    gancho_cor_texto: str = "#000000"
    gancho_cor_fundo: str = "#FFFFFF"
    gancho_y: int = 230                    # centro do gancho (de 0 a 1920); no estilo "titulo" fica na divisa
    gancho_estilo: str = "fixo"            # fixo (branco na divisa, o vídeo todo) | titulo (amarelo) | caixa
    aviso_spoiler: bool = True             # abertura "AVISO DE SPOILER" (meio segundo)
    zoom_reacao: bool = True               # zoom no rosto no pico do áudio (estilo KaBuM)
    # chat da live por cima do jogo
    chat: bool = False
    chat_max: int = 5                      # mensagens na tela ao mesmo tempo
    chat_tamanho: int = 34
    # capa (miniatura) automática
    capa: bool = True
    # emojis
    emojis: bool = True
    emoji_tamanho: int = 120
    emoji_intervalo_min: float = 4.0
    # enquadramento e corte
    acompanhar_rosto: bool = True
    corte_inteligente: bool = True
    duracao_min: float = 15.0
    duracao_max: float = 60.0
    tirar_pausas: bool = False
    pausa_max: float = 1.2
    limpar_audio: bool = False   # redução de ruído: desligada (piorava voz e jogo, 18/11)
    # versões de cada corte: ambas (câmera em cima + fundo desfocado) | camera | desfocado
    versoes: str = "desfocado"   # padrão do operador desde 18/11
    # marca d'água (o .env MARCA_DAGUA, se existir, tem prioridade)
    marca_dagua: str = "@gtheftclipsbr"
    avisos: tuple[str, ...] = field(default=(), compare=False)

    @property
    def watermark(self) -> str:
        return os.environ.get("MARCA_DAGUA", self.marca_dagua).strip()


# Estilos prontos de legenda (tela Criar). Cada um só troca campos da marca; a prévia é renderizada de verdade
# (review/previews.py), então o que aparece no painel é o que sai no vídeo.
LEGENDA_ESTILOS: dict[str, dict] = {
    "amarelo": {"nome": "Amarelo com pulo", "desc": "O padrão dos cortes: 3 palavras, a falada pula",
                "valores": {"legenda_cor": "#FFE600", "legenda_cor_ativa": "#FFFFFF", "legenda_cor_destaque": "#3CFF6E",
                            "legenda_karaoke": True, "legenda_pulo": 114, "legenda_palavras_por_bloco": 3,
                            "legenda_tamanho": 86, "legenda_contorno": 6, "legenda_maiusculas": True,
                            "legenda_marcador": False}},
    "palavra": {"nome": "Uma por vez", "desc": "Uma palavra grande de cada vez",
                "valores": {"legenda_cor": "#FFFFFF", "legenda_cor_ativa": "#FFE600", "legenda_cor_destaque": "#FFE600",
                            "legenda_karaoke": True, "legenda_pulo": 122, "legenda_palavras_por_bloco": 1,
                            "legenda_tamanho": 118, "legenda_contorno": 7, "legenda_maiusculas": True,
                            "legenda_marcador": False}},
    "karaoke": {"nome": "Karaokê", "desc": "Brancas; a falada acende em verde",
                "valores": {"legenda_cor": "#FFFFFF", "legenda_cor_ativa": "#3CFF6E", "legenda_cor_destaque": "#FFFFFF",
                            "legenda_karaoke": True, "legenda_pulo": 100, "legenda_palavras_por_bloco": 3,
                            "legenda_tamanho": 86, "legenda_contorno": 6, "legenda_maiusculas": True,
                            "legenda_marcador": False}},
    "marcador": {"nome": "Marca-texto", "desc": "A palavra falada ganha um marca-texto roxo",
                 "valores": {"legenda_cor": "#FFFFFF", "legenda_cor_ativa": "#FFFFFF",
                             "legenda_cor_destaque": "#FFFFFF", "legenda_karaoke": True,
                             "legenda_pulo": 106, "legenda_palavras_por_bloco": 3,
                             "legenda_tamanho": 84, "legenda_contorno": 5, "legenda_maiusculas": True,
                             "legenda_marcador": True, "legenda_cor_marcador": "#7C3AED"}},
    "destaque": {"nome": "Palavras-chave", "desc": "Brancas, com nomes e reações em rosa",
                 "valores": {"legenda_cor": "#FFFFFF", "legenda_cor_ativa": "#FFFFFF",
                             "legenda_cor_destaque": "#FF3D8B", "legenda_karaoke": False,
                             "legenda_pulo": 100, "legenda_palavras_por_bloco": 3,
                             "legenda_tamanho": 86, "legenda_contorno": 6, "legenda_maiusculas": True,
                             "legenda_marcador": False}},
    "limpo": {"nome": "Limpo", "desc": "Frase inteira, minúsculas, sem efeito",
              "valores": {"legenda_cor": "#FFFFFF", "legenda_cor_ativa": "#FFFFFF", "legenda_cor_destaque": "#FFFFFF",
                          "legenda_karaoke": False, "legenda_pulo": 100, "legenda_palavras_por_bloco": 5,
                          "legenda_tamanho": 70, "legenda_contorno": 4, "legenda_maiusculas": False,
                          "legenda_marcador": False}},
}
GANCHO_ESTILOS: dict[str, dict] = {
    "fixo": {"nome": "Divisa", "desc": "Branco na divisa câmera/jogo, o vídeo todo"},
    "titulo": {"nome": "Título amarelo", "desc": "Grande no topo nos primeiros segundos"},
    "caixa": {"nome": "Caixa", "desc": "Texto escuro numa caixa clara"},
}


def ass_color(hex_color: str, alpha: int = 0) -> str:
    """#RRGGBB → &HAABBGGRR (formato de cor do ASS)."""
    m = _HEX.match(hex_color.strip())
    rgb = m.group(1) if m else "FFFFFF"
    r, g, b = rgb[0:2], rgb[2:4], rgb[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ass_inline(hex_color: str) -> str:
    """Cor para override inline do ASS (`{\\c&HBBGGRR&}`): devolve `&HBBGGRR&`."""
    return "&H" + ass_color(hex_color)[4:] + "&"


_LIMITS: dict[str, tuple[float, float]] = {
    "legenda_tamanho": (40, 140), "legenda_contorno": (0, 12), "legenda_palavras_por_bloco": (1, 6),
    "legenda_pulo": (100, 140), "gancho_segundos": (0, 10), "gancho_tamanho": (30, 150), "gancho_y": (80, 1700),
    "emoji_tamanho": (60, 220), "emoji_intervalo_min": (1, 30), "duracao_min": (5, 60), "duracao_max": (10, 180),
    "pausa_max": (0.4, 5), "chat_max": (1, 10), "chat_tamanho": (20, 60),
}


def parse_style(data: object) -> Style:
    base = Style()
    if not isinstance(data, dict):
        return replace(base, avisos=("marca.yaml vazio ou inválido: usando o padrão",)) if data else base
    avisos: list[str] = []
    values: dict[str, object] = {}
    known = {f.name: f for f in fields(Style) if f.name != "avisos"}
    for key, raw in data.items():
        if key not in known:
            avisos.append(f"chave desconhecida ignorada: {key}")
            continue
        default = getattr(base, key)
        try:
            if isinstance(default, bool):
                if not isinstance(raw, bool):
                    raise ValueError
                val: object = raw
            elif isinstance(default, int):
                val = int(raw)
            elif isinstance(default, float):
                val = float(raw)
            else:
                val = str(raw)
                if key.endswith("_cor") or "_cor_" in key:
                    if not _HEX.match(str(val).strip()):
                        raise ValueError
                    val = "#" + str(val).strip().lstrip("#").upper()
        except (TypeError, ValueError):
            avisos.append(f"{key}: valor inválido ({raw!r}), usando {default!r}")
            continue
        if key in _LIMITS and isinstance(val, int | float):
            lo, hi = _LIMITS[key]
            if not lo <= val <= hi:
                avisos.append(f"{key}: {val} fora de {lo:g}–{hi:g}, usando {default!r}")
                continue
        values[key] = val
    if values.get("versoes") not in (None, "ambas", "camera", "desfocado"):
        avisos.append(f"versoes: use ambas, camera ou desfocado (veio {values['versoes']!r}); usando 'ambas'")
        values.pop("versoes")
    if values.get("gancho_estilo") not in (None, "fixo", "titulo", "caixa"):
        avisos.append(f"gancho_estilo: use fixo, titulo ou caixa (veio {values['gancho_estilo']!r}); usando 'fixo'")
        values.pop("gancho_estilo")
    style = replace(base, **values)  # type: ignore[arg-type]
    if style.duracao_min > style.duracao_max:
        avisos.append("duracao_min maior que duracao_max: usando o padrão das duas")
        style = replace(style, duracao_min=base.duracao_min, duracao_max=base.duracao_max)
    return replace(style, avisos=tuple(avisos))


def load_style(path: Path | None = None) -> Style:
    p = path or Path(os.environ.get("MARCA_ARQUIVO", DEFAULT_PATH))
    if not p.is_file():
        return Style()
    import yaml

    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except (yaml.YAMLError, OSError) as e:
        return replace(Style(), avisos=(f"marca.yaml não pôde ser lido: {e}",))
    return parse_style(data)
