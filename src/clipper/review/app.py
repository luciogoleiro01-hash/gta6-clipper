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

from clipper.postprocess.job import (
    LAYOUTS,
    apply_caption_edits,
    apply_edits,
    read_meta,
    variant_path,
    write_meta,
)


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


def _run_edit(mp4: Path, edits: dict) -> None:
    try:
        apply_edits(mp4, edits)
    except Exception as e:  # noqa: BLE001 — o cartão não pode ficar preso em "renderizando"
        m = read_meta(mp4)
        m.update({"estado": "erro", "erro": f"edição falhou: {e}"[:400]})
        write_meta(mp4, m)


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
            # prontos primeiro, pela nota de viralidade; depois os que ainda estão sendo feitos
            clips.sort(key=lambda c: (c.get("estado") != "pronto", -(c.get("nota_viral") or 0), -c["_mtime"]))
        return clips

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
        return {"ok": True}

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE

    return app


PAGE = r"""<!doctype html><html lang="pt-br"><head><meta charset="utf-8">
<title>GTA6 Clipper — aprovar clipes</title>
<style>
 body{font-family:system-ui,Segoe UI,sans-serif;background:#111;color:#eee;margin:0}
 header{padding:14px 20px;background:#1b1b1b;display:flex;gap:16px;align-items:center;position:sticky;top:0;z-index:2}
 header b{font-size:18px} header span{color:#aaa;font-size:14px}
 main{display:flex;flex-wrap:wrap;gap:18px;padding:18px}
 .card{background:#1d1d1d;border-radius:12px;padding:12px;width:340px;outline:3px solid transparent}
 .card.sel{outline-color:#4f8cff}
 video{width:100%;border-radius:8px;background:#000;aspect-ratio:9/16}
 .meta{font-size:13px;color:#bbb;margin:8px 0}
 .badge{display:inline-block;padding:2px 8px;border-radius:99px;font-size:12px;background:#333;margin-right:4px}
 .auto{background:#2d4a1f}.manual{background:#4a3a1f}
 .nota{font-weight:800;color:#111} .n-alta{background:#5ee07a}.n-media{background:#f2c84b}.n-baixa{background:#e57373}
 .why{font-size:12px;color:#999;margin-top:4px}
 select,input,textarea{width:100%;box-sizing:border-box;background:#111;color:#eee;border:1px solid #444;border-radius:6px;
  padding:6px;margin:3px 0;font:inherit}
 textarea{color:#ffe600;font:600 13px/1.5 system-ui;text-transform:uppercase;min-height:120px}
 label{font-size:12px;color:#aaa;display:block;margin-top:6px}
 .row{display:flex;gap:6px;align-items:center} .row>*{flex:1}
 .mini{flex:0 0 auto;padding:6px 8px;background:#333;color:#ddd;border:0;border-radius:6px;cursor:pointer;font-size:12px}
 .check{display:flex;gap:14px;font-size:13px;margin:8px 0} .check input{width:auto;margin-right:4px}
 details{margin:6px 0;font-size:13px} summary{cursor:pointer;color:#9bb8ff;font-weight:600}
 .btns{display:flex;gap:8px;margin-top:8px} button{flex:1;padding:10px;border:0;border-radius:8px;font-weight:700;
  cursor:pointer} .ok{background:#2e7d32;color:#fff}.no{background:#6b2222;color:#fff}
 .sec{background:#2a3550;color:#fff;margin-top:8px;width:100%}
 .wait{color:#e0b84f}.err{color:#ff7b7b} .empty{padding:40px;color:#888}
 .card{width:380px}
 .tabs{display:flex;gap:6px;margin-bottom:6px} .tab{flex:1;padding:6px;border:0;border-radius:6px;background:#2a2a2a;
  color:#bbb;font-size:12px;font-weight:600;cursor:pointer} .tab.on{background:#4f8cff;color:#fff}
 .ttl{font-size:17px;font-weight:800;margin:10px 0 2px;color:#fff} .when{font-size:12px;color:#999}
 .score{display:flex;gap:12px;align-items:center;border:1px solid #333;border-radius:12px;padding:12px;margin-top:10px}
 .ring{--p:0;--c:#5ee07a;width:58px;height:58px;border-radius:50%;flex:0 0 58px;display:grid;place-items:center;
  background:conic-gradient(var(--c) calc(var(--p)*1%),#333 0)} .ring b{width:46px;height:46px;border-radius:50%;
  background:#1d1d1d;display:grid;place-items:center;font-size:19px;color:#fff}
 .sc-t{font-weight:700;color:#fff} .sc-s{font-size:12px;color:#aaa}
 .bars{display:grid;grid-template-columns:1fr 1fr;gap:10px 16px;margin-top:12px;font-size:12px;color:#ccc}
 .bar-h{display:flex;justify-content:space-between} .bar{height:6px;background:#333;border-radius:3px;margin-top:4px}
 .bar i{display:block;height:100%;border-radius:3px;background:#e8e8e8}
 .tr{background:#161616;border:1px solid #2a2a2a;border-radius:10px;padding:10px;margin-top:10px;font-size:13px;
  color:#ddd;line-height:1.5} .tr p{margin:0;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;
  overflow:hidden} .tr.full p{display:block} .tr a{color:#9bb8ff;font-size:12px;cursor:pointer;display:inline-block;margin-top:4px}
 .leg{max-height:260px;overflow:auto;border:1px solid #333;border-radius:8px;padding:4px;margin-top:4px}
 .lr{display:grid;grid-template-columns:56px 50px 50px 1fr 22px;gap:4px;align-items:center;padding:2px;border-radius:6px}
 .lr.on{background:#2a3550} .lr input{margin:0;padding:4px;font-size:12px}
 .lr .tx{color:#ffe600;font-weight:600;text-transform:uppercase}
 .lr button{padding:2px;background:none;color:#888;border:0;cursor:pointer;font-size:14px}
 .tm{font:600 11px ui-monospace,monospace;color:#9bb8ff;cursor:pointer;background:#222;border:0;border-radius:5px;padding:4px 2px}
 .addl{margin-top:4px;background:#2a2a2a;color:#ccc;border:0;border-radius:6px;padding:5px;font-size:12px;cursor:pointer;width:100%}
 .apv{display:flex;gap:6px;align-items:center;font-size:12px;color:#aaa;margin-top:8px} .apv select{flex:1}
</style></head><body>
<header><b>Aprovar clipes</b><span id="count"></span>
<span>Atalhos: <b>J/K</b> próximo/anterior · <b>A</b> aprovar · <b>D</b> descartar · <b>Espaço</b> play</span></header>
<main id="list"></main>
<script>
let clips=[], sel=0;
const fmt=ms=>new Date(ms).toLocaleTimeString('pt-BR');
const esc=s=>String(s??'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
const sig=l=>l.map(c=>c.id+':'+c.estado+':'+(c.render_s||'')).join();
async function load(){
  const r=await fetch('/api/clips'); const novos=await r.json();
  const editando=['TEXTAREA','INPUT','SELECT'].includes(document.activeElement?.tagName);
  /* só redesenha quando algo mudou e você não está digitando: não reinicia o vídeo nem apaga a edição */
  if(sig(clips)!==sig(novos)&&!editando){clips=novos; render()}
  document.getElementById('count').textContent=novos.length+' pendente(s)';
}
function notaBadge(c){
  if(c.nota_viral==null) return '';
  const n=c.nota_viral, k=n>=70?'n-alta':(n>=50?'n-media':'n-baixa');
  return `<span class="badge nota ${k}" title="nota de viralidade">${n}</span>`;
}
function editor(c,i){
  const p=c.plano||{}, dur=c.duracao_original_s||'';
  const ini0=p.inicio||0;
  const lay=['auto','stack','follow','blur','center'];
  const nomes={auto:'automático',stack:'câmera em cima, jogo embaixo',follow:'tela cheia seguindo o rosto',
    blur:'jogo inteiro com fundo borrado',center:'centro da tela'};
  return `<details><summary>Editar corte</summary>
    <label>Trecho (segundos do clipe original de ${dur} s)</label>
    <div class="row"><input id="ini${i}" type="number" step="0.1" min="0" value="${p.inicio??0}">
      <button class="mini" onclick="marca(${i},'ini')" title="usa o ponto atual do vídeo">agora</button>
      <input id="fim${i}" type="number" step="0.1" min="0" value="${p.fim??dur}">
      <button class="mini" onclick="marca(${i},'fim')" title="usa o ponto atual do vídeo">agora</button></div>
    <div class="row"><button class="mini" onclick="original(${i})">ver o clipe original</button></div>
    <label>Gancho (aparece nos primeiros segundos; vazio = sem gancho)</label>
    <input id="gan${i}" value="${esc(p.gancho)}" maxlength="80">
    <label>Layout</label>
    <select id="lay${i}">${lay.map(l=>`<option value="${l}" ${l===(p.layout||'auto')?'selected':''}>${nomes[l]}</option>`).join('')}</select>
    <div class="check"><label><input type="checkbox" id="lgd${i}" ${p.legenda!==false?'checked':''}>legenda</label>
      <label><input type="checkbox" id="emo${i}" ${p.emojis!==false?'checked':''}>emojis</label>
      <label><input type="checkbox" id="pau${i}" ${p.pausas?'checked':''}>tirar pausas</label></div>
    <label>Legenda — tempos no vídeo vertical (clique no tempo para ir até ele; ajuste início/fim em segundos)</label>
    <div class="leg" id="leg${i}">${(c.legenda_blocos||[]).map(b=>linhaLeg(i,b[0]-ini0,b[1]-ini0,b[2])).join('')}</div>
    <button class="addl" onclick="addLinha(${i})">+ adicionar linha</button>
    <button class="sec" onclick="refazer(${i})">Refazer vídeo com estas escolhas</button></details>`;
}
const NOMES_DIM={gancho:'Gancho',engajamento:'Engajamento',valor:'Valor',compartilhamento:'Compartilhamento'};
const ICON={gancho:'💬',engajamento:'📈',valor:'⭐',compartilhamento:'🔗'};
const hhmm=ms=>new Date(ms).toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
const mmss=s=>{s=Math.max(0,Math.round(s));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
let versao={};  /* versão que está na tela de cada cartão */
function painel(c){
  const cur=c.curadoria||{}, p=c.plano||{}, n=c.nota_viral;
  if(n==null) return '';
  const cor=n>=70?'#5ee07a':(n>=50?'#f2c84b':'#e57373');
  const notas=cur.notas||{};
  const tipo=cur.tipo_gancho?`Gancho de ${esc(cur.tipo_gancho)}`:'Gancho';
  const rel=cur.relevancia!=null?` · ${cur.relevancia}% de relevância`:'';
  const bars=Object.keys(NOMES_DIM).filter(k=>notas[k]!=null).map(k=>`<div><div class="bar-h"><span>${ICON[k]} ${NOMES_DIM[k]}</span>
    <b>${notas[k]}/25</b></div><div class="bar"><i style="width:${notas[k]*4}%"></i></div></div>`).join('');
  return `<div class="score"><div class="ring" style="--p:${n};--c:${cor}"><b>${n}</b></div>
    <div><div class="sc-t">Pontuação de viralidade</div><div class="sc-s">${tipo}${rel}${cur.fonte&&cur.fonte!=='regras'?' · IA: '+esc(cur.fonte):''}</div></div></div>
    ${bars?`<div class="bars">${bars}</div>`:''}`;
}
function quando(c){
  const p=c.plano||{};
  if(!c.inicio_ms||p.inicio==null) return '';
  const a=c.inicio_ms+p.inicio*1000, b=c.inicio_ms+p.fim*1000;
  return `${hhmm(a)} – ${hhmm(b)} · ${mmss(p.fim-p.inicio)}`;
}
const seg=t=>{t=Math.max(0,t);return Math.floor(t/60)+':'+(t%60).toFixed(1).padStart(4,'0')};
function linhaLeg(i,a,b,txt){
  return `<div class="lr" data-a="${a.toFixed(2)}" data-b="${b.toFixed(2)}">
    <button class="tm" title="ir para este momento" onclick="irPara(${i},this)">${seg(a)}</button>
    <input type="number" step="0.1" min="0" value="${a.toFixed(1)}" class="ia" title="início (s)">
    <input type="number" step="0.1" min="0" value="${b.toFixed(1)}" class="ib" title="fim (s)">
    <input class="tx" value="${esc(txt)}"><button title="apagar linha" onclick="this.parentElement.remove()">×</button></div>`;
}
function addLinha(i){
  const box=document.getElementById('leg'+i), v=document.getElementById('v'+i);
  const t=v&&!v.dataset.orig?v.currentTime:0;
  box.insertAdjacentHTML('beforeend',linhaLeg(i,t,t+1.5,''));
  box.lastElementChild.querySelector('.tx').focus();
}
function irPara(i,btn){
  const v=document.getElementById('v'+i); if(!v) return;
  if(v.dataset.orig){trocar(i,versao[clips[i].id]||'principal')}
  v.currentTime=parseFloat(btn.parentElement.querySelector('.ia').value)||0; v.play();
}
function lerLegenda(i){
  const ini0=(clips[i].plano||{}).inicio||0;
  return [...document.querySelectorAll('#leg'+i+' .lr')].map(r=>[
    ini0+(parseFloat(r.querySelector('.ia').value)||0), ini0+(parseFloat(r.querySelector('.ib').value)||0),
    r.querySelector('.tx').value.trim()]).filter(b=>b[2]);
}
function destacarLegenda(){
  document.querySelectorAll('video').forEach(v=>{
    const i=v.id.slice(1), box=document.getElementById('leg'+i); if(!box||v.dataset.orig) return;
    const t=v.currentTime;
    box.querySelectorAll('.lr').forEach(r=>{
      const a=parseFloat(r.querySelector('.ia').value), b=parseFloat(r.querySelector('.ib').value);
      const on=t>=a&&t<b; if(on!==r.classList.contains('on')){r.classList.toggle('on',on); if(on&&!box.matches(':focus-within')) r.scrollIntoView({block:'nearest'})}
    });
  });
}
setInterval(destacarLegenda,250);
function render(){
  const el=document.getElementById('list');
  if(!clips.length){el.innerHTML='<div class="empty">Nenhum clipe pendente. Eles aparecem aqui sozinhos.</div>';return}
  el.innerHTML=clips.map((c,i)=>{
    const pronto=c.estado==='pronto';
    const titulos=(c.titulos||[]).map(t=>`<option>${esc(t)}</option>`).join('');
    const cur=c.curadoria||{};
    const why=(cur.motivos||[]).slice(0,5).join(' · ');
    const vs=c.versoes||[{nome:'principal',rotulo:'Vertical'}];
    const atual=versao[c.id]||'principal';
    const tabs=pronto&&vs.length>1?`<div class="tabs">${vs.map(v=>`<button class="tab ${v.nome===atual?'on':''}"
      onclick="trocar(${i},'${v.nome}')">${esc(v.rotulo)}</button>`).join('')}</div>`:'';
    const src=pronto?`/media/${encodeURI(c.id)}?tipo=${atual}&r=${c.render_s||0}`:`/media/${encodeURI(c.id)}?tipo=original`;
    const titulo=cur.titulo||(c.titulos||[])[0]||c.streamer||'';
    const trans=c.transcricao||'';
    return `<div class="card ${i===sel?'sel':''}" id="c${i}">
      ${tabs}<video id="v${i}" src="${src}" controls preload="metadata"></video>
      <div class="ttl">${esc(titulo)}</div>
      <div class="when">${quando(c)||fmt(c.inicio_ms||0)} · <b>${esc(c.streamer)}</b>
        · <span class="badge ${c.gatilho}">${c.gatilho==='auto'?'automático':'manual'}</span></div>
      ${painel(c)}
      ${trans?`<div class="tr" id="tr${i}"><b>Transcrição</b><p>${esc(trans)}</p>
        <a onclick="document.getElementById('tr${i}').classList.toggle('full');this.textContent=this.textContent==='Ver mais'?'Ver menos':'Ver mais'">Ver mais</a></div>`:''}
      <div class="meta">${why?`<div class="why">${esc(why)}</div>`:''}
      ${pronto?'':(c.estado==='erro'?`<span class="err">erro: ${esc(c.erro)}</span>`:
        '<span class="wait">gerando vertical e legenda…</span>')}
      ${c.aviso_legenda?`<br><span class="wait">${esc(c.aviso_legenda)}</span>`:''}</div>
      ${pronto?`<label>Título do post</label><select onchange="this.nextElementSibling.value=this.value">${titulos}</select>
      <input class="titulo" value="${esc((c.titulos||[''])[0])}">`:''}
      ${pronto||c.estado==='erro'?editor(c,i):''}
      ${pronto&&vs.length>1?`<div class="apv">Aprovar: <select id="apv${i}"><option value="tela">a versão na tela</option>
        <option value="ambas">as duas versões</option></select></div>`:''}
      <div class="btns"><button class="ok" ${pronto?'':'disabled'} onclick="decide(${i},'aprovar')">Aprovar (A)</button>
      <button class="no" onclick="decide(${i},'descartar')">Descartar (D)</button></div></div>`}).join('');
}
function trocar(i,nome){
  const c=clips[i]; versao[c.id]=nome; const v=document.getElementById('v'+i); delete v.dataset.orig;
  v.src=`/media/${encodeURI(c.id)}?tipo=${nome}&r=${c.render_s||0}`;
  document.querySelectorAll('#c'+i+' .tab').forEach(t=>t.classList.toggle('on',t.getAttribute('onclick').includes(`'${nome}'`)));
}
function original(i){const v=document.getElementById('v'+i); const c=clips[i];
  v.dataset.orig='1'; v.src=`/media/${encodeURI(c.id)}?tipo=original`; v.play();}
function marca(i,qual){
  const v=document.getElementById('v'+i), c=clips[i], p=c.plano||{};
  const t=v.dataset.orig?v.currentTime:(p.inicio||0)+v.currentTime;
  document.getElementById(qual+i).value=t.toFixed(1);
}
async function refazer(i){
  const c=clips[i]; if(!c) return; const p=c.plano||{}; const g=id=>document.getElementById(id+i);
  const body={};
  const ini=parseFloat(g('ini').value), fim=parseFloat(g('fim').value);
  if(ini!==p.inicio) body.inicio=ini; if(fim!==p.fim) body.fim=fim;
  if(g('gan').value!==(p.gancho||'')) body.gancho=g('gan').value;
  if(g('lay').value!==(p.layout||'auto')) body.layout=g('lay').value;
  if(g('emo').checked!==(p.emojis!==false)) body.emojis=g('emo').checked;
  if(g('lgd').checked!==(p.legenda!==false)) body.legenda=g('lgd').checked;
  if(g('pau').checked!==!!p.pausas) body.pausas=g('pau').checked;
  const novos=lerLegenda(i), velhos=(c.legenda_blocos||[]).map(b=>[b[0],b[1],b[2]]);
  const igual=novos.length===velhos.length&&novos.every((b,k)=>Math.abs(b[0]-velhos[k][0])<0.05&&
    Math.abs(b[1]-velhos[k][1])<0.05&&b[2]===velhos[k][2]);
  if(!igual) body.blocos=novos;
  if(!Object.keys(body).length){alert('Nada mudou.');return}
  const r=await fetch(`/api/clips/${encodeURI(c.id)}/editar`,{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok){alert((await r.json()).detail);return}
  document.activeElement?.blur(); c.estado='renderizando'; render();
}
async function decide(i,acao){
  const c=clips[i]; if(!c) return;
  const card=document.getElementById('c'+i); const input=card.querySelector('input.titulo');
  const opt={method:'POST',headers:{'Content-Type':'application/json'}};
  const apv=document.getElementById('apv'+i);
  const ver=apv&&apv.value==='ambas'?'ambas':(versao[c.id]||'principal');
  if(acao==='aprovar') opt.body=JSON.stringify({titulo:input?input.value:'clipe',versao:ver});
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
