"""Página local de aprovação (US4, US5, FR-012, FR-013). Só em 127.0.0.1.

Lê os `<clipe>.json` em data/clipes/**. Aprovar copia o vertical para data/aprovados/<data>/ com um
`postar.txt` (título, descrição com crédito e link, hashtags). Nada é publicado automaticamente (Art. II).
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from clipper.postprocess.job import apply_caption_edits, read_meta, write_meta


class Approve(BaseModel):
    titulo: str


class CaptionEdit(BaseModel):
    linhas: list[str]


def _safe(name: str) -> str:
    return re.sub(r"[^\w\-. ]+", "", name).strip()[:80] or "clipe"


def create_app(data_dir: Path) -> FastAPI:
    data_dir = data_dir.resolve()
    clips_dir = data_dir / "clipes"
    approved_dir = data_dir / "aprovados"
    app = FastAPI(title="GTA6 Clipper — revisão")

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

    def all_clips() -> list[dict]:
        out = []
        for meta_file in clips_dir.rglob("*.json"):
            if meta_file.name.endswith((".tmp",)) or meta_file.stem.endswith("_vertical"):
                continue
            mp4 = meta_file.with_suffix(".mp4")
            if not mp4.exists():
                continue
            m = read_meta(mp4)
            m["id"] = str(mp4.relative_to(clips_dir).with_suffix("").as_posix())
            m["_mtime"] = mp4.stat().st_mtime
            out.append(m)
        return sorted(out, key=lambda m: m["_mtime"], reverse=True)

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
        return clips

    @app.get("/media/{clip_id:path}")
    def media(clip_id: str, tipo: str = "vertical") -> FileResponse:
        mp4 = find(clip_id)
        if tipo == "vertical":
            v = mp4.with_name(mp4.stem + "_vertical.mp4")
            if v.exists():
                return FileResponse(v, media_type="video/mp4")
        return FileResponse(mp4, media_type="video/mp4")

    @app.post("/api/clips/{clip_id:path}/aprovar")
    def approve(clip_id: str, body: Approve) -> dict:
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao"):
            raise HTTPException(409, f"já {m['decisao']}")
        if m.get("estado") != "pronto" or not m.get("vertical") or not Path(m["vertical"]).exists():
            raise HTTPException(409, "o vertical ainda não está pronto")
        day = time.strftime("%Y-%m-%d")
        dest = approved_dir / day
        dest.mkdir(parents=True, exist_ok=True)
        base = _safe(f"{mp4.stem} - {body.titulo}")
        video = dest / f"{base}.mp4"
        shutil.copy2(m["vertical"], video)
        texto = f"{body.titulo}\n\n{m.get('descricao', '')}\n"
        (dest / f"{base}.postar.txt").write_text(texto, encoding="utf-8")
        m.update({"decisao": "aprovado", "titulo": body.titulo, "aprovado_em": video.as_posix(),
                  "decidido_ms": int(time.time() * 1000)})
        write_meta(mp4, m)
        (dest / f"{base}.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "arquivo": str(video)}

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

    @app.post("/api/clips/{clip_id:path}/descartar")
    def reject(clip_id: str) -> dict:
        mp4 = find(clip_id)
        m = read_meta(mp4)
        if m.get("decisao"):
            raise HTTPException(409, f"já {m['decisao']}")
        m.update({"decisao": "descartado", "decidido_ms": int(time.time() * 1000)})
        write_meta(mp4, m)
        return {"ok": True}

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE

    return app


PAGE = """<!doctype html><html lang="pt-br"><head><meta charset="utf-8">
<title>GTA6 Clipper — aprovar clipes</title>
<style>
 body{font-family:system-ui,Segoe UI,sans-serif;background:#111;color:#eee;margin:0}
 header{padding:14px 20px;background:#1b1b1b;display:flex;gap:16px;align-items:center;position:sticky;top:0}
 header b{font-size:18px} header span{color:#aaa;font-size:14px}
 main{display:flex;flex-wrap:wrap;gap:18px;padding:18px}
 .card{background:#1d1d1d;border-radius:12px;padding:12px;width:330px;outline:3px solid transparent}
 .card.sel{outline-color:#4f8cff}
 video{width:100%;border-radius:8px;background:#000;aspect-ratio:9/16}
 .meta{font-size:13px;color:#bbb;margin:8px 0}
 .badge{display:inline-block;padding:2px 8px;border-radius:99px;font-size:12px;background:#333;margin-right:4px}
 .auto{background:#2d4a1f}.manual{background:#4a3a1f}
 select,input{width:100%;box-sizing:border-box;background:#111;color:#eee;border:1px solid #444;border-radius:6px;
  padding:6px;margin:4px 0}
 .btns{display:flex;gap:8px;margin-top:8px} button{flex:1;padding:10px;border:0;border-radius:8px;font-weight:700;
  cursor:pointer} .ok{background:#2e7d32;color:#fff}.no{background:#6b2222;color:#fff}
 textarea{width:100%;box-sizing:border-box;background:#111;color:#ffe600;border:1px solid #444;border-radius:6px;
  padding:6px;font:600 13px/1.5 system-ui;text-transform:uppercase;min-height:140px}
 details{margin:6px 0;font-size:13px} summary{cursor:pointer;color:#9bb8ff}
 .sec{background:#2a3550;color:#fff;margin-top:6px;width:100%}
 .wait{color:#e0b84f}.err{color:#ff7b7b} .empty{padding:40px;color:#888}
</style></head><body>
<header><b>Aprovar clipes</b><span id="count"></span>
<span>Atalhos: <b>J/K</b> próximo/anterior · <b>A</b> aprovar · <b>D</b> descartar · <b>Espaço</b> play</span></header>
<main id="list"></main>
<script>
let clips=[], sel=0;
const fmt=ms=>new Date(ms).toLocaleTimeString('pt-BR');
async function load(){
  const r=await fetch('/api/clips'); const novos=await r.json();
  const sig=l=>l.map(c=>c.id+':'+c.estado).join();
  const editando=['TEXTAREA','INPUT','SELECT'].includes(document.activeElement?.tagName);
  /* só redesenha quando algo mudou e você não está digitando: não reinicia o vídeo nem apaga a edição */
  if(sig(clips)!==sig(novos)&&!editando){clips=novos; render()}
  document.getElementById('count').textContent=clips.length+' pendente(s)';
}
function render(){
  const el=document.getElementById('list');
  if(!clips.length){el.innerHTML='<div class="empty">Nenhum clipe pendente. Eles aparecem aqui sozinhos.</div>';return}
  el.innerHTML=clips.map((c,i)=>{
    const pronto=c.estado==='pronto';
    const sinais=c.sinais?Object.entries(c.sinais).map(([k,v])=>k.replace('chat_velocity','chat')
      .replace('chat_reaction','reações').replace('audio_peak','volume')+' '+v.z+'σ').join(' · '):'';
    const titulos=(c.titulos||[]).map(t=>`<option>${t.replace(/</g,'&lt;')}</option>`).join('');
    return `<div class="card ${i===sel?'sel':''}" id="c${i}">
      ${pronto?`<video src="/media/${encodeURI(c.id)}?tipo=vertical" controls preload="metadata"></video>`:
        `<video src="/media/${encodeURI(c.id)}?tipo=original" controls preload="metadata"></video>`}
      <div class="meta"><span class="badge ${c.gatilho}">${c.gatilho==='auto'?'automático':'manual'}</span>
      ${c.nota?`<span class="badge">nota ${c.nota}</span>`:''}<br><b>${c.streamer||''}</b> · ${fmt(c.inicio_ms||0)}
      ${sinais?`<br>${sinais}`:''}
      ${pronto?'':(c.estado==='erro'?`<br><span class="err">erro: ${c.erro}</span>`:
        '<br><span class="wait">gerando vertical e legenda…</span>')}
      ${c.aviso_legenda?`<br><span class="wait">${c.aviso_legenda}</span>`:''}</div>
      ${pronto?`<select onchange="this.nextElementSibling.value=this.value">${titulos}</select>
      <input value="${(c.titulos||[''])[0].replace(/"/g,'&quot;')}">
      <details><summary>Corrigir legenda${c.legenda_editada?' (já corrigida)':''}</summary>
      <div class="meta">Uma frase por linha, na ordem em que aparecem. Mantendo o mesmo número de linhas,
      cada uma fica no tempo original.</div>
      <textarea id="leg${i}">${(c.legenda_blocos||[]).map(b=>b[2]).join('\\n').replace(/</g,'&lt;')}</textarea>
      <button class="sec" onclick="fixCaptions(${i})">Refazer vídeo com esta legenda</button></details>`:''}
      <div class="btns"><button class="ok" ${pronto?'':'disabled'} onclick="decide(${i},'aprovar')">Aprovar (A)</button>
      <button class="no" onclick="decide(${i},'descartar')">Descartar (D)</button></div></div>`}).join('');
}
async function fixCaptions(i){
  const c=clips[i]; const t=document.getElementById('leg'+i); if(!c||!t) return;
  const r=await fetch(`/api/clips/${encodeURI(c.id)}/legenda`,{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({linhas:t.value.split('\\n')})});
  if(!r.ok){alert((await r.json()).detail);return}
  c.estado='renderizando'; render();
}
async function decide(i,acao){
  const c=clips[i]; if(!c) return;
  const card=document.getElementById('c'+i); const input=card.querySelector('input');
  const opt={method:'POST',headers:{'Content-Type':'application/json'}};
  if(acao==='aprovar') opt.body=JSON.stringify({titulo:input?input.value:'clipe'});
  const r=await fetch(`/api/clips/${encodeURI(c.id)}/${acao}`,opt);
  if(!r.ok){alert((await r.json()).detail);return}
  clips.splice(i,1); sel=Math.min(sel,clips.length-1); render();
}
document.addEventListener('keydown',e=>{
  if(['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)) return;
  if(e.key==='j'){sel=Math.min(sel+1,clips.length-1);render();document.getElementById('c'+sel)?.scrollIntoView({block:'center'})}
  if(e.key==='k'){sel=Math.max(sel-1,0);render();document.getElementById('c'+sel)?.scrollIntoView({block:'center'})}
  if(e.key==='a') decide(sel,'aprovar'); if(e.key==='d') decide(sel,'descartar');
  if(e.key===' '){e.preventDefault();const v=document.querySelector('#c'+sel+' video');if(v)v.paused?v.play():v.pause()}
});
load(); setInterval(load,4000);
</script></body></html>"""
