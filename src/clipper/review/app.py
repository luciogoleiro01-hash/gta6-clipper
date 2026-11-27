"""Página local de aprovação (US4, US5, FR-012, FR-013). Só em 127.0.0.1.

Lê os `<clipe>.json` em data/clipes/**. Aprovar copia o vertical para data/aprovados/<data>/ com um
`postar.txt` (título, descrição com crédito e link, hashtags). Nada é publicado automaticamente (Art. II).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from clipper import posting
from clipper.postprocess.job import (
    LAYOUTS,
    apply_caption_edits,
    apply_edits,
    clip_files,
    purge_clip,
    read_meta,
    variant_path,
    write_meta,
)


class Senha(BaseModel):
    senha: str


class NuvemLogin(BaseModel):
    email: str
    senha: str
    codigo: str = ""


class NuvemOpcoes(BaseModel):
    auto: bool | None = None
    apagar: bool | None = None


class Approve(BaseModel):
    titulo: str
    versao: str = "principal"   # principal | blur | ambas (US18)


class CaptionEdit(BaseModel):
    linhas: list[str]


class ClipEdit(BaseModel):
    """Editor (spec 002, FR-032). Só o que vier preenchido muda."""
    inicio: float | None = None
    fim: float | None = None
    gancho: str | None = None
    linhas: list[str] | None = None
    blocos: list[tuple[float, float, str]] | None = None   # legenda com tempo (segundos do clipe original)
    layout: str | None = None
    emojis: bool | None = None
    pausas: bool | None = None
    legenda: bool | None = None
    subtitulo: str | None = None   # linha entre parênteses embaixo do título
    capa: str | None = None        # texto da capa (vazio = o gancho)
    chat: bool | None = None       # chat da live por cima do jogo


def _run_edit(mp4: Path, edits: dict) -> None:
    try:
        apply_edits(mp4, edits)
    except Exception as e:  # noqa: BLE001 — o cartão não pode ficar preso em "renderizando"
        m = read_meta(mp4)
        m.update({"estado": "erro", "erro": f"edição falhou: {e}"[:400]})
        write_meta(mp4, m)


def _safe(name: str) -> str:
    return re.sub(r"[^\w\-. ]+", "", name).strip()[:80] or "clipe"


class LiveStart(BaseModel):
    modo: str = "vigia"              # vigia | links | brasil (os mais assistidos do Brasil agora)
    links: list[str] = []
    limiar: float = 0.40
    max_lives: int | None = None
    qualquer_jogo: bool = False
    escolhidos: list[str] = []      # nomes da lista de vigia; vazio = os mais assistidos
    ranking: str = "mundo"          # modo brasil: mundo (os mais assistidos de todos) | brasil


class ReceitaNova(BaseModel):
    nome: str
    desc: str = ""


class Threshold(BaseModel):
    limiar: float


class Choose(BaseModel):
    nomes: list[str] = []


class CutNow(BaseModel):
    indice: int


class PostPrep(BaseModel):
    rede: str
    textos: dict | None = None
    mostrar_arquivo: bool = True


class PostDone(BaseModel):
    rede: str
    link: str = ""
    desfazer: bool = False


LOGIN_HTML = """<!doctype html><html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Entrar · GTA6 Clipper</title>
<link rel="icon" href="/favicon.ico">
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;font:15px/1.4 Inter,system-ui,sans-serif;color:#121212;
 background:#EEEEE9 radial-gradient(circle,#D6D6CE 1px,transparent 1.2px) 0 0/22px 22px}
.c{box-sizing:border-box;background:#fff;border-radius:28px;padding:30px;width:min(380px,92vw);box-shadow:0 20px 50px -25px rgba(0,0,0,.35)}
.l{width:44px;height:44px;border-radius:12px;background:#121212;color:#D4F53C;display:grid;place-items:center;font-weight:800}
h1{font-size:24px;margin:16px 0 4px;letter-spacing:-.02em}p{color:#62625C;margin:0 0 18px;font-size:14px}
input{width:100%;box-sizing:border-box;border:1px solid #DADAD2;border-radius:14px;padding:12px 14px;font:inherit}
input:focus{outline:none;border-color:#7FB800;box-shadow:0 0 0 3px rgba(196,236,40,.35)}
button{margin-top:12px;width:100%;border:0;border-radius:99px;padding:12px;font:600 15px Inter,sans-serif;background:#D4F53C}
.e{color:#C0392B;font-size:13px;min-height:18px;margin-top:10px}
</style></head><body><form class="c" onsubmit="entrar(event)"><div class="l">▶</div><h1>GTA6 Clipper</h1>
<p>Entre com a senha que você definiu no PC.</p><label for="s" style="font-size:13px;font-weight:600">Senha</label>
<input id="s" type="password" autocomplete="current-password" autofocus required><button>Entrar</button><div class="e" id="e"></div></form>
<script>async function entrar(ev){ev.preventDefault();const e=document.getElementById('e');e.textContent='';
const r=await fetch('/api/entrar',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({senha:document.getElementById('s').value})});
if(r.ok){location.href='/'}else{const d=await r.json().catch(()=>({}));e.textContent=d.detail||'Não deu para entrar.'}}</script>
</body></html>"""


def create_app(data_dir: Path, panel: bool = True) -> FastAPI:
    data_dir = data_dir.resolve()
    clips_dir = data_dir / "clipes"
    approved_dir = data_dir / "aprovados"
    from clipper.cloud import Cloud

    cloud = Cloud(data_dir)                 # spec 012: aprovados no MEGA do operador
    app = FastAPI(title="GTA6 Clipper — revisão")
    from clipper.remote import COOKIE, SESSAO_S, Access, Tunnel, is_remote

    access = Access(data_dir)               # spec 017: o painel como site, com senha para quem vem de fora
    tunnel = Tunnel(data_dir)
    app.state.access, app.state.tunnel = access, tunnel
    LIVRES = {"/entrar", "/api/entrar", "/favicon.ico"}

    @app.middleware("http")
    async def _login_de_fora(request: Request, call_next):  # noqa: ANN202
        if is_remote(request.headers) and request.url.path not in LIVRES \
                and not access.valid(request.cookies.get(COOKIE)):
            if request.url.path.startswith(("/api/", "/media/", "/thumb/")):
                return JSONResponse({"detail": "entre com a senha"}, status_code=401)
            return RedirectResponse("/entrar", status_code=303)
        return await call_next(request)

    @app.get("/entrar", response_class=HTMLResponse)
    def login_page() -> str:
        return LOGIN_HTML

    @app.post("/api/entrar")
    def do_login(body: Senha, request: Request) -> JSONResponse:
        if not access.has_password():
            raise HTTPException(403, "defina uma senha no PC, em Sistema → Acesso pela internet")
        ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
        if access.locked(ip):
            raise HTTPException(429, "muitas tentativas erradas; espere 5 minutos")
        if not access.login(body.senha, ip):
            raise HTTPException(401, "senha errada")
        r = JSONResponse({"ok": True})
        r.set_cookie(COOKIE, access.new_session(), max_age=SESSAO_S, httponly=True, secure=True, samesite="lax")
        return r

    @app.post("/api/sair-conta")
    def do_logout() -> JSONResponse:
        r = JSONResponse({"ok": True})
        r.delete_cookie(COOKIE)
        return r

    @app.get("/api/painel/acesso")
    def access_status(request: Request) -> dict:
        return {"senha_definida": access.has_password(), "remoto": is_remote(request.headers),
                **access.options(), "tunel": tunnel.status()}

    @app.put("/api/painel/acesso/senha")
    def access_password(body: Senha, request: Request) -> dict:
        if is_remote(request.headers):
            raise HTTPException(403, "a senha só pode ser trocada no próprio PC")
        try:
            access.set_password(body.senha)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return {"ok": True}

    @app.post("/api/painel/acesso/ligar", status_code=202)
    def access_on(request: Request) -> dict:
        if is_remote(request.headers):
            raise HTTPException(403, "ligue o túnel no próprio PC")
        if not access.has_password():
            raise HTTPException(409, "defina a senha antes de abrir o painel na internet")
        access.set_auto(True)
        tunnel.start_background(request.url.port or 8787)
        return {"ok": True}

    @app.post("/api/painel/acesso/desligar")
    def access_off(request: Request) -> dict:
        if is_remote(request.headers):
            raise HTTPException(403, "desligue o túnel no próprio PC")
        access.set_auto(False)
        tunnel.stop()
        return tunnel.status()

    @app.on_event("shutdown")
    def _stop_tunnel() -> None:
        tunnel.stop()

    @app.on_event("startup")
    async def _quiet_windows_resets() -> None:
        """No Windows o navegador fecha a conexão do vídeo ao pular/trocar de clipe e o asyncio imprime
        ConnectionResetError (WinError 10054). É inofensivo: ignoramos só esse caso."""
        import asyncio

        loop = asyncio.get_running_loop()
        default = loop.get_exception_handler()

        def handler(lp: asyncio.AbstractEventLoop, ctx: dict) -> None:
            if isinstance(ctx.get("exception"), ConnectionResetError | ConnectionAbortedError):
                return
            if default:
                default(lp, ctx)
            else:
                lp.default_exception_handler(ctx)

        loop.set_exception_handler(handler)

    cache: dict[Path, tuple[float, float, dict]] = {}   # 26/11: o painel relia centenas de fichas a cada 3 s

    def all_clips() -> list[dict]:
        out = []
        vistos = set()
        for meta_file in clips_dir.rglob("*.json"):
            if meta_file.name.endswith((".tmp",)) or meta_file.stem.endswith("_vertical"):
                continue
            mp4 = meta_file.with_suffix(".mp4")
            try:
                mt_mp4, mt_meta = mp4.stat().st_mtime, meta_file.stat().st_mtime
            except OSError:
                continue                      # descartado: o vídeo já foi apagado
            vistos.add(meta_file)
            hit = cache.get(meta_file)
            if hit and hit[0] == mt_meta and hit[1] == mt_mp4:
                m = dict(hit[2])
            else:
                m = read_meta(mp4)
                m["id"] = str(mp4.relative_to(clips_dir).with_suffix("").as_posix())
                m["_mtime"] = mt_mp4
                cache[meta_file] = (mt_meta, mt_mp4, m)
                m = dict(m)
            out.append(m)
        for k in set(cache) - vistos:
            cache.pop(k, None)
        return sorted(out, key=lambda m: m["_mtime"], reverse=True)

    PESADOS = ("chat", "palavras", "sinais")      # a lista da tela não usa; o editor pede o corte inteiro

    def find(clip_id: str) -> Path:
        mp4 = (clips_dir / f"{clip_id}.mp4").resolve()
        if clips_dir not in mp4.parents or not mp4.exists():
            raise HTTPException(404, "clipe não encontrado")
        return mp4

    @app.get("/api/clips")
    def list_clips(estado: str = "pendentes") -> list[dict]:
        clips = all_clips()
        if estado == "pendentes":
            clips = [c for c in clips if not c.get("decisao")]
            # prontos primeiro, pela nota de viralidade; depois os que ainda estão sendo feitos
            clips.sort(key=lambda c: (c.get("estado") != "pronto", -(c.get("nota_viral") or 0), -c["_mtime"]))
        return [{k: v for k, v in c.items() if k not in PESADOS} for c in clips]

    @app.get("/media/{clip_id:path}")
    def media(clip_id: str, tipo: str = "vertical") -> FileResponse:
        mp4 = find(clip_id)
        if tipo in ("vertical", "principal"):
            v = variant_path(mp4, "principal")
        elif tipo == "blur":
            v = variant_path(mp4, "blur")
        else:
            v = mp4
        return FileResponse(v if v.exists() else mp4, media_type="video/mp4")

    @app.get("/capa/{clip_id:path}")
    def cover(clip_id: str, rede: str = "youtube") -> FileResponse:
        """Capa gerada para o YouTube (1280×720) ou o TikTok (1080×1920)."""
        mp4 = find(clip_id)
        caminho = (read_meta(mp4).get("capas") or {}).get("tiktok" if rede == "tiktok" else "youtube")
        if not caminho or not Path(caminho).exists():
            raise HTTPException(404, "este corte ainda não tem capa; refaça o vídeo para gerar")
        nome = f"capa-{'tiktok' if rede == 'tiktok' else 'youtube'}-{mp4.stem}.jpg"
        return FileResponse(caminho, media_type="image/jpeg", filename=nome, headers={"Cache-Control": "no-cache"})

    @app.get("/thumb/{clip_id:path}")
    def thumb(clip_id: str) -> FileResponse:
        """Miniatura JPEG do corte (vertical se pronto, senão o original), gerada uma vez e guardada ao lado."""
        mp4 = find(clip_id)
        src = variant_path(mp4, "principal")
        src = src if src.exists() else mp4
        jpg = src.with_suffix(".thumb.jpg")
        if not jpg.exists() or jpg.stat().st_mtime < src.stat().st_mtime:
            from clipper.tools import ffmpeg_path

            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run([ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "2", "-i", str(src),
                            "-frames:v", "1", "-vf", "scale=180:-2", "-q:v", "5", str(jpg)],
                           capture_output=True, timeout=30, creationflags=flags)
        if not jpg.exists():
            raise HTTPException(404, "sem miniatura")
        return FileResponse(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})

    @app.post("/api/clips/{clip_id:path}/aprovar")
    def approve(clip_id: str, body: Approve) -> dict:
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao"):
            raise HTTPException(409, f"já {m['decisao']}")
        if m.get("estado") != "pronto" or not m.get("vertical") or not Path(m["vertical"]).exists():
            raise HTTPException(409, "o vertical ainda não está pronto")
        nomes = {v["nome"] for v in (m.get("versoes") or [])} or {"principal"}
        escolhidas = [n for n in ("principal", "blur") if n in nomes] if body.versao == "ambas" else [body.versao]
        if any(n not in nomes or not variant_path(mp4, n).exists() for n in escolhidas):
            raise HTTPException(409, f"versão '{body.versao}' não existe para este clipe")
        day = time.strftime("%Y-%m-%d")
        dest = approved_dir / day
        dest.mkdir(parents=True, exist_ok=True)
        texto = f"{body.titulo}\n\n{m.get('descricao', '')}\n"
        arquivos = []
        for n in escolhidas:
            sufixo = "" if n == "principal" else f" ({'desfocado' if n == 'blur' else n})"
            base = _safe(f"{mp4.stem} - {body.titulo}{sufixo}")
            video = dest / f"{base}.mp4"
            shutil.copy2(variant_path(mp4, n), video)
            (dest / f"{base}.postar.txt").write_text(texto, encoding="utf-8")
            arquivos.append(video)
        video = arquivos[0]
        m.update({"decisao": "aprovado", "titulo": body.titulo, "aprovado_em": video.as_posix(),
                  "aprovados": [a.as_posix() for a in arquivos], "decidido_ms": int(time.time() * 1000)})
        write_meta(mp4, m)
        (dest / f"{video.stem}.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        nuvem = cloud.connected() and cloud.options()["auto"]
        if nuvem:
            cloud.enqueue(mp4)              # aprovado por uma pessoa: pode ir para a nuvem dela (Art. II)
        return {"ok": True, "arquivo": str(video), "nuvem": nuvem}

    @app.post("/api/clips/{clip_id:path}/remover")
    def remove_approved(clip_id: str) -> dict:
        """Desistiu de postar um aprovado: apaga a cópia aprovada e os arquivos do corte (spec 014/T1405)."""
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao") != "aprovado":
            raise HTTPException(409, "só dá para remover daqui um corte aprovado")
        freed = 0
        for a in m.get("aprovados") or [m.get("aprovado_em")]:
            if not a:
                continue
            v = Path(a)
            for f in (v, v.with_name(v.stem + ".postar.txt"), v.with_suffix(".json")):
                if f.exists():
                    freed += f.stat().st_size
                    f.unlink(missing_ok=True)
        m.update({"decisao": "descartado", "removido_de_postar": True, "decidido_ms": int(time.time() * 1000)})
        write_meta(mp4, m)
        freed += purge_clip(mp4)
        m["arquivos_apagados"] = not mp4.exists()
        write_meta(mp4, m)
        return {"ok": True, "liberado_mb": round(freed / 1e6, 1)}

    @app.post("/api/clips/{clip_id:path}/nuvem", status_code=202)
    def send_to_cloud(clip_id: str) -> dict:
        mp4 = find(clip_id)
        if read_meta(mp4).get("decisao") != "aprovado":
            raise HTTPException(409, "só sobe para a nuvem um corte aprovado")
        if not cloud.connected():
            raise HTTPException(409, "conecte o MEGA em Sistema")
        cloud.enqueue(mp4)
        return {"ok": True}

    @app.get("/api/painel/nuvem")
    def cloud_status() -> dict:
        return cloud.status()

    @app.post("/api/painel/nuvem/conectar", status_code=202)
    def cloud_connect(body: NuvemLogin) -> dict:
        if not body.email.strip() or not body.senha:
            raise HTTPException(422, "preencha o e-mail e a senha do MEGA")
        if cloud.status()["estado"] in ("instalando", "conectando"):
            raise HTTPException(409, "já estou conectando")
        cloud.connect_background(body.email, body.senha, body.codigo)
        return {"ok": True}

    @app.post("/api/painel/nuvem/desconectar")
    def cloud_disconnect() -> dict:
        cloud.disconnect()
        return cloud.status()

    @app.put("/api/painel/nuvem/opcoes")
    def cloud_options(body: NuvemOpcoes) -> dict:
        return cloud.set_options(auto=body.auto, apagar=body.apagar)

    @app.post("/api/clips/{clip_id:path}/legenda", status_code=202)
    def edit_captions(clip_id: str, body: CaptionEdit) -> dict:
        """Corrige o texto da legenda e refaz o vertical em segundo plano."""
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao"):
            raise HTTPException(409, f"já {m['decisao']}")
        if m.get("estado") != "pronto":
            raise HTTPException(409, "espere o vertical atual terminar")
        linhas = [ln.strip()[:120] for ln in body.linhas if ln.strip()][:200]
        m["estado"] = "renderizando"
        write_meta(mp4, m)
        threading.Thread(target=apply_caption_edits, args=(mp4, linhas), daemon=True,
                         name="legenda-editada").start()
        return {"ok": True, "linhas": len(linhas)}

    @app.post("/api/clips/{clip_id:path}/editar", status_code=202)
    def edit_clip(clip_id: str, body: ClipEdit) -> dict:
        """Refaz o vertical com as escolhas do editor, em segundo plano."""
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao"):
            raise HTTPException(409, f"já {m['decisao']}")
        if m.get("estado") not in ("pronto", "erro"):
            raise HTTPException(409, "espere o vertical atual terminar")
        edits = {k: v for k, v in body.model_dump().items() if v is not None}
        if not edits:
            raise HTTPException(422, "nada para mudar")
        if "layout" in edits and edits["layout"] not in LAYOUTS:
            raise HTTPException(422, f"layout deve ser um de {', '.join(LAYOUTS)}")
        plano = m.get("plano") or {}
        ini = edits.get("inicio", plano.get("inicio", 0.0))
        fim = edits.get("fim", plano.get("fim", m.get("duracao_original_s") or 1e9))
        if fim - ini < 1.0:
            raise HTTPException(422, "o fim precisa ser pelo menos 1 s depois do início")
        if "linhas" in edits:
            edits["linhas"] = [ln.strip()[:120] for ln in edits["linhas"] if ln.strip()][:200]
        if "blocos" in edits:
            bl = [[float(a), float(b), str(t).strip()[:120]] for a, b, t in edits["blocos"] if str(t).strip()][:300]
            if any(b < a for a, b, _ in bl):
                raise HTTPException(422, "em alguma linha da legenda o fim está antes do início")
            edits["blocos"] = bl
        if "gancho" in edits:
            edits["gancho"] = edits["gancho"].strip()[:80]
        for k, n in (("subtitulo", 40), ("capa", 80)):
            if k in edits:
                edits[k] = edits[k].strip()[:n]
        m["estado"] = "renderizando"
        write_meta(mp4, m)
        threading.Thread(target=_run_edit, args=(mp4, edits), daemon=True, name="edicao").start()
        return {"ok": True, "mudou": sorted(edits)}

    @app.post("/api/clips/{clip_id:path}/descartar")
    def reject(clip_id: str) -> dict:
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao"):
            raise HTTPException(409, f"já {m['decisao']}")
        m.update({"decisao": "descartado", "decidido_ms": int(time.time() * 1000)})
        write_meta(mp4, m)
        freed = purge_clip(mp4)                 # spec 011/T1107: descartado não ocupa disco
        m["arquivos_apagados"] = not mp4.exists()
        write_meta(mp4, m)
        return {"ok": True, "liberado_mb": round(freed / 1e6, 1)}

    def rejected_with_files() -> list[Path]:
        out = []
        for meta_file in clips_dir.rglob("*.json"):
            if meta_file.stem.endswith("_vertical") or meta_file.name.endswith(".tmp"):
                continue
            mp4 = meta_file.with_suffix(".mp4")
            if read_meta(mp4).get("decisao") == "descartado" and clip_files(mp4):
                out.append(mp4)
        return out

    @app.get("/api/painel/espaco")
    def space() -> dict:
        import shutil

        old = rejected_with_files()
        size = sum(p.stat().st_size for c in old for p in clip_files(c))
        total = sum(p.stat().st_size for p in clips_dir.rglob("*") if p.is_file()) if clips_dir.exists() else 0
        free = shutil.disk_usage(data_dir if data_dir.exists() else data_dir.parent).free
        return {"descartados": len(old), "descartados_mb": round(size / 1e6, 1),
                "clipes_gb": round(total / 1e9, 2), "livre_gb": round(free / 1e9, 1)}

    @app.post("/api/painel/espaco/liberar")
    def free_space() -> dict:
        old = rejected_with_files()
        freed = 0
        for mp4 in old:
            freed += purge_clip(mp4)
            m = read_meta(mp4)
            m["arquivos_apagados"] = not mp4.exists()
            write_meta(mp4, m)
        return {"apagados": len(old), "liberado_mb": round(freed / 1e6, 1)}

    # ---------- painel único (spec 003) ----------
    from clipper import panel as pn

    controller = pn.LiveController(data_dir)
    ranking = pn.RankingCache()
    app.state.controller = controller
    app.state.cloud = cloud

    @app.on_event("shutdown")
    def _stop_live() -> None:
        controller.stop(wait=20)

    @app.get("/api/painel/status")
    def panel_status() -> dict:
        clips = all_clips()
        pend = [c for c in clips if not c.get("decisao")]
        lt = time.localtime()
        midnight_ms = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)) * 1000)
        return {**controller.status(),
                "clipes": {"prontos": sum(c.get("estado") == "pronto" for c in pend),
                           "gerando": sum(c.get("estado") in ("cortado", "renderizando") for c in pend),
                           "aprovados_hoje": sum(1 for c in clips if c.get("decisao") == "aprovado"
                                                 and (c.get("decidido_ms") or 0) >= midnight_ms),
                           "para_postar": sum(1 for c in clips if c.get("decisao") == "aprovado"
                                              and len(c.get("postagens") or {}) < len(posting.REDES)),
                           "total": len(clips)}}

    @app.get("/api/painel/log")
    def panel_log(desde: int = 0) -> list[dict]:
        return controller.log.since(desde)

    @app.post("/api/painel/ao-vivo/ligar")
    def live_start(body: LiveStart) -> dict:
        if body.modo not in ("vigia", "links", "brasil"):
            raise HTTPException(422, "modo deve ser vigia, links ou brasil")
        if body.modo == "links" and not [x for x in body.links if x.strip()]:
            raise HTTPException(422, "cole pelo menos um link de live")
        if not 0.1 <= body.limiar <= 0.95:
            raise HTTPException(422, "a nota mínima vai de 0,10 a 0,95")
        if body.max_lives is not None and not 1 <= body.max_lives <= 4:
            raise HTTPException(422, "grave de 1 a 4 lives ao mesmo tempo")
        nomes = {e["nome"] for e in pn.read_vigia()}
        fora = [n for n in body.escolhidos if n not in nomes]
        if fora:
            raise HTTPException(422, f"não está na lista de streamers: {', '.join(fora)}")
        try:
            controller.start(body.modo, [x.strip() for x in body.links if x.strip()], body.limiar, body.max_lives,
                             body.qualquer_jogo, body.escolhidos,
                             ranking="brasil" if body.ranking == "brasil" else "mundo")
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True}

    @app.post("/api/painel/ao-vivo/limiar")
    def live_threshold(body: Threshold) -> dict:
        if not 0.1 <= body.limiar <= 0.95:
            raise HTTPException(422, "a nota mínima vai de 0,10 a 0,95")
        try:
            controller.set_threshold(body.limiar)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True, "limiar": body.limiar}

    @app.post("/api/painel/ao-vivo/escolher")
    def live_choose(body: Choose) -> dict:
        nomes = {e["nome"] for e in pn.read_vigia()}
        fora = [n for n in body.nomes if n not in nomes]
        if fora:
            raise HTTPException(422, f"não está na lista de streamers: {', '.join(fora)}")
        try:
            controller.choose(body.nomes)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True}

    @app.post("/api/painel/ao-vivo/desligar")
    def live_stop() -> dict:
        if not controller.running:
            raise HTTPException(409, "o modo ao vivo já está desligado")
        threading.Thread(target=controller.stop, daemon=True).start()
        return {"ok": True}

    @app.post("/api/painel/ao-vivo/cortar")
    def live_cut(body: CutNow) -> dict:
        try:
            controller.cut(body.indice)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True}

    @app.get("/api/painel/ranking")
    async def panel_ranking(forcar: bool = False) -> dict:
        try:
            return await ranking.get(force=forcar)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"não foi possível buscar as lives: {e}") from e

    @app.get("/api/painel/vigia")
    def vigia_get() -> list[dict]:
        return pn.read_vigia()

    @app.put("/api/painel/vigia")
    def vigia_put(items: list[dict]) -> dict:
        try:
            pn.write_vigia(items)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return {"ok": True, "total": len(items)}

    @app.get("/api/painel/marca")
    def marca_get() -> dict:
        return pn.marca_values()

    @app.put("/api/painel/marca")
    def marca_put(values: dict) -> dict:
        try:
            pn.update_marca(values)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return pn.marca_values()

    # ---------- tela Criar: receitas e prévias de estilo (spec 011) ----------
    @app.get("/api/painel/receitas")
    def receitas_get() -> list[dict]:
        return pn.read_receitas()

    @app.post("/api/painel/receitas")
    def receitas_save(body: ReceitaNova) -> list[dict]:
        try:
            return pn.save_receita(body.nome, body.desc)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/api/painel/receitas/aplicar")
    def receitas_apply(body: ReceitaNova) -> dict:
        try:
            return pn.apply_receita(body.nome)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.delete("/api/painel/receitas/{nome}")
    def receitas_delete(nome: str) -> list[dict]:
        return pn.delete_receita(nome)

    @app.get("/api/painel/previas")
    def previas_status() -> dict:
        from clipper.review import previews

        st = previews.status(data_dir)
        if not st["motivo"]:
            previews.generate_all_background(data_dir)   # as que faltam, uma de cada vez
        return st

    @app.get("/api/painel/previas/{tipo}/{estilo}")
    def previa_file(tipo: str, estilo: str) -> FileResponse:
        from clipper.review import previews

        p, why = previews.preview_path(data_dir, tipo, estilo)
        if p is None:
            raise HTTPException(404, why)
        if not p.exists():
            raise HTTPException(425, "prévia ainda sendo gerada")
        return FileResponse(p, media_type="video/mp4")

    # ---------- postagem assistida (grátis; quem publica é o operador) ----------
    def approved_clip(clip_id: str) -> tuple[Path, dict]:
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao") != "aprovado":
            raise HTTPException(409, "só dá para postar um corte aprovado")
        return mp4, m

    def post_view(m: dict) -> dict:
        arq = [a for a in (m.get("aprovados") or [m.get("aprovado_em")]) if a]
        return {"id": m["id"], "streamer": m.get("streamer"), "titulo": m.get("titulo"),
                "decidido_ms": m.get("decidido_ms"), "nota_viral": m.get("nota_viral"),
                "arquivo": arq[0] if arq else None, "arquivo_existe": bool(arq) and Path(arq[0]).exists(),
                "textos": posting.texts_for(m), "postagens": m.get("postagens") or {}, "nuvem": m.get("nuvem"),
                # só as capas das redes: o meta também guarda "tempo_s" (momento do quadro), que não é arquivo
                "capas": {k: Path(v).exists() for k, v in (m.get("capas") or {}).items()
                          if k in posting.REDES and isinstance(v, str)},
                "duracao_s": (m.get("plano") or {}).get("fim", 0) - (m.get("plano") or {}).get("inicio", 0)}

    @app.get("/api/aprovados")
    def approved_list() -> list[dict]:
        out = [post_view(m) for m in all_clips() if m.get("decisao") == "aprovado"]
        out.sort(key=lambda c: (len(c["postagens"]) >= len(posting.REDES), -(c["decidido_ms"] or 0)))
        return out

    @app.post("/api/clips/{clip_id:path}/preparar-postagem")
    def post_prepare(clip_id: str, body: PostPrep) -> dict:
        if body.rede not in posting.REDES:
            raise HTTPException(422, "rede deve ser youtube ou tiktok")
        mp4, m = approved_clip(clip_id)
        if body.textos is not None:
            try:
                campos = posting.validate_texts(body.rede, body.textos)
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
            m.setdefault("textos_post", {})[body.rede] = campos
            write_meta(mp4, m)
        m["id"] = clip_id
        view = post_view(m)
        mostrou = posting.reveal(Path(view["arquivo"])) if body.mostrar_arquivo and view["arquivo"] else False
        return {"url": posting.UPLOAD_URLS[body.rede], "textos": view["textos"][body.rede],
                "arquivo": view["arquivo"], "mostrou_arquivo": mostrou}

    @app.post("/api/clips/{clip_id:path}/postado")
    def post_done(clip_id: str, body: PostDone) -> dict:
        if body.rede not in posting.REDES:
            raise HTTPException(422, "rede deve ser youtube ou tiktok")
        mp4, m = approved_clip(clip_id)
        posts = m.setdefault("postagens", {})
        if body.desfazer:
            posts.pop(body.rede, None)
        else:
            try:
                link = posting.validate_link(body.rede, body.link)
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
            posts[body.rede] = {"ms": int(time.time() * 1000), "link": link}
        write_meta(mp4, m)
        return {"ok": True, "postagens": posts}

    @app.get("/api/painel/sistema")
    def sistema() -> dict:
        return pn.system_report()

    # ---------- aplicativo de PC (spec 013) ----------
    @app.post("/api/painel/ping")
    def ping() -> dict:
        app.state.ultimo_ping = time.time()   # a janela está aberta
        return {"ok": True}

    @app.post("/api/painel/sair")
    def quit_app(request: Request) -> dict:
        if is_remote(request.headers):
            raise HTTPException(403, "pelo site não dá para fechar o programa; feche no PC")
        server = getattr(app.state, "server", None)
        if server is None:
            raise HTTPException(409, "aberto pelo .bat: feche a janela preta para desligar")
        server.should_exit = True
        return {"ok": True}

    @app.get("/favicon.ico")
    def favicon() -> FileResponse:
        ico = Path(__file__).resolve().parents[3] / "assets" / "app.ico"
        if not ico.exists():
            raise HTTPException(404, "sem ícone")
        return FileResponse(ico, media_type="image/x-icon")

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PANEL if panel else PAGE

    @app.get("/revisao-simples", response_class=HTMLResponse)
    def simple_page() -> str:
        return PAGE

    return app


PAGE = (Path(__file__).with_name("page.html")).read_text(encoding="utf-8")
PANEL = (Path(__file__).with_name("panel.html")).read_text(encoding="utf-8")
