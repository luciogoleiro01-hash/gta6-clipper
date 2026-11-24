"""Postagem assistida (grátis): prepara o texto de cada rede e abre a página de envio.

Quem publica é sempre o operador, na página oficial da rede (Art. II): o clipador só
copia o texto, mostra o arquivo aprovado no Explorer e abre a página de envio.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REDES = ("youtube", "tiktok")
UPLOAD_URLS = {
    "youtube": "https://www.youtube.com/upload",
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
}
LINK_HOSTS = {"youtube": ("youtube.com", "youtu.be"), "tiktok": ("tiktok.com",)}
YT_TITLE_MAX = 100
YT_DESC_MAX = 5000
TIKTOK_MAX = 2200


def _clean_title(t: str) -> str:
    # o YouTube recusa < e > no título
    t = re.sub(r"[<>]", "", " ".join(t.split()))
    return t if len(t) <= YT_TITLE_MAX else t[: YT_TITLE_MAX - 1].rstrip() + "…"


def default_texts(meta: dict) -> dict:
    """Texto sugerido de cada rede a partir do título aprovado e da descrição com crédito."""
    titulo = str(meta.get("titulo") or (meta.get("titulos") or ["Corte de GTA 6"])[0])
    desc = str(meta.get("descricao") or "").strip()
    tags = re.findall(r"#\w+", desc)
    yt_desc = desc if "#shorts" in desc.lower() else (desc + " #Shorts").strip()
    sem_tags = "\n".join(ln for ln in desc.splitlines() if not ln.strip().startswith("#")).strip()
    credito = next((ln for ln in sem_tags.splitlines() if ln.lower().startswith("créditos")), "")
    tiktok_tags = [t for t in tags if t.lower() != "#shorts"] or ["#GTA6"]
    tiktok = "\n\n".join(x for x in (titulo, credito, " ".join(dict.fromkeys(tiktok_tags))) if x)
    if meta.get("legenda_tiktok"):   # texto no padrão viral (postprocess/viral.py); o título aprovado vai na 1ª linha
        linhas = str(meta["legenda_tiktok"]).splitlines()
        tiktok = "\n".join([titulo] + linhas[1:])
    from clipper.postprocess.viral import youtube_title

    nome = re.sub(r"\s*\([^)]*\)\s*$", "", str(meta.get("streamer") or "")).strip()
    return {
        "youtube": {"titulo": _clean_title(youtube_title(titulo, nome)), "descricao": yt_desc[:YT_DESC_MAX]},
        "tiktok": {"legenda": tiktok[:TIKTOK_MAX]},
    }


def texts_for(meta: dict) -> dict:
    """Sugestão com as edições que o operador já salvou por cima."""
    out = default_texts(meta)
    for rede, campos in (meta.get("textos_post") or {}).items():
        if rede in out:
            out[rede].update({k: v for k, v in campos.items() if k in out[rede]})
    return out


def validate_texts(rede: str, campos: dict) -> dict:
    if rede == "youtube":
        titulo = " ".join(str(campos.get("titulo", "")).split())
        if not titulo:
            raise ValueError("o título do YouTube não pode ficar vazio")
        if len(titulo) > YT_TITLE_MAX:
            raise ValueError(f"o título do YouTube tem {len(titulo)} caracteres; o máximo é {YT_TITLE_MAX}")
        if re.search(r"[<>]", titulo):
            raise ValueError("o YouTube não aceita < ou > no título")
        desc = str(campos.get("descricao", ""))
        if len(desc) > YT_DESC_MAX:
            raise ValueError(f"a descrição do YouTube passou de {YT_DESC_MAX} caracteres")
        return {"titulo": titulo, "descricao": desc}
    if rede == "tiktok":
        leg = str(campos.get("legenda", "")).strip()
        if not leg:
            raise ValueError("a legenda do TikTok não pode ficar vazia")
        if len(leg) > TIKTOK_MAX:
            raise ValueError(f"a legenda do TikTok tem {len(leg)} caracteres; o máximo é {TIKTOK_MAX}")
        return {"legenda": leg}
    raise ValueError("rede deve ser youtube ou tiktok")


def validate_link(rede: str, link: str) -> str:
    link = link.strip()
    if not link:
        return ""
    if not re.match(r"^https?://", link):
        raise ValueError("cole o link completo do post, começando com https://")
    host = re.sub(r"^https?://(www\.|m\.|vm\.)?", "", link).split("/")[0].lower()
    if not any(host == h or host.endswith("." + h) for h in LINK_HOSTS[rede]):
        raise ValueError(f"esse link não é do {'YouTube' if rede == 'youtube' else 'TikTok'}")
    return link


def reveal(path: Path) -> bool:
    """Abre o Explorer com o arquivo selecionado, para arrastar até a página de envio."""
    if sys.platform != "win32" or not path.exists():
        return False
    subprocess.Popen(["explorer", f"/select,{path}"])  # noqa: S603,S607
    return True
