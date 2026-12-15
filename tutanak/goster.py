"""izle.html: kayıt klasöründe tek dosyalık oynatıcı — ses + eşzamanlı döküm + ekran kareleri.

Satıra tıkla → o ana atlar. Konuşmacı süzgeci, arama, işaretler, konuşma süresi çubukları.
Dış bağlantı yok; veri sayfaya gömülü, ses ve kareler klasördeki dosyalardan okunur.
"""
from __future__ import annotations

import html
import json
import os
from .ayar import oku_json

SABLON = r"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__BASLIK__</title>
<style>
:root{--z:#fafaf7;--k:#fff;--y:#1d1d1b;--s:#6b6b66;--c:#e6e4dd;--v:#2f6fdd;--sec:#fff6d6}
@media(prefers-color-scheme:dark){:root{--z:#141413;--k:#1e1e1c;--y:#ecebe6;--s:#9c9a93;--c:#33322f;--v:#7aa7ff;--sec:#3a3420}}
*{box-sizing:border-box}body{margin:0;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--z);color:var(--y)}
header{position:sticky;top:0;z-index:5;background:var(--k);border-bottom:1px solid var(--c);padding:12px 20px}
h1{font-size:17px;margin:0 0 6px}.ust{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
audio{flex:1;min-width:260px;height:36px}input[type=search]{padding:7px 10px;border:1px solid var(--c);border-radius:8px;background:var(--z);color:var(--y);min-width:200px}
select,button{padding:6px 9px;border:1px solid var(--c);border-radius:8px;background:var(--z);color:var(--y);cursor:pointer}
.kisiler{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.kisi{display:flex;align-items:center;gap:6px;padding:3px 9px;border:1px solid var(--c);border-radius:99px;font-size:13px;cursor:pointer;user-select:none}
.kisi.kapali{opacity:.35}.kisi i{width:9px;height:9px;border-radius:50%;display:inline-block}
.kisi b{font-weight:500}.kisi small{color:var(--s)}
main{max-width:980px;margin:0 auto;padding:12px 20px 80px}
.s{display:grid;grid-template-columns:70px 1fr;gap:10px;padding:6px 8px;border-radius:8px;cursor:pointer}
.s:hover{background:var(--k)}.s.simdi{background:var(--sec)}
.z{color:var(--s);font-variant-numeric:tabular-nums;font-size:13px;padding-top:2px}
.kim{font-weight:600;margin-right:6px}.supheli{opacity:.6}
.kare img{max-width:320px;border-radius:8px;border:1px solid var(--c);display:block}
.isaret{font-weight:600}mark{background:#ffe06680;color:inherit;border-radius:3px}
.bos{color:var(--s);padding:30px;text-align:center}
#buyuk{position:fixed;inset:0;background:#000c;display:none;align-items:center;justify-content:center;z-index:9}
#buyuk img{max-width:95vw;max-height:95vh}
</style></head><body>
<header>
 <h1>__BASLIK__</h1>
 <div class="ust">
  <audio id="ses" controls preload="metadata" src="kayit.m4a"></audio>
  <select id="hiz" title="Oynatma hızı"><option>1</option><option>1.25</option><option selected>1.5</option><option>1.75</option><option>2</option></select>
  <input id="ara" type="search" placeholder="Dökümde ara…">
  <label style="font-size:13px"><input id="takip" type="checkbox" checked> takip et</label>
  <label style="font-size:13px"><input id="karegizle" type="checkbox"> kareleri gizle</label>
 </div>
 <div class="kisiler" id="kisiler"></div>
</header>
<main id="liste"></main>
<div id="buyuk"><img alt=""></div>
<script>
const V=__VERI__;
const RENK=["#2f6fdd","#d9480f","#2b8a3e","#ae3ec9","#e8590c","#0c8599","#c2255c","#5c940d","#1864ab","#a61e4d"];
const ses=document.getElementById("ses"),liste=document.getElementById("liste");
const kapali=new Set();const renk={};
V.konusmacilar.forEach((k,i)=>renk[k.kim]=RENK[i%RENK.length]);
const sure=s=>{s=Math.max(0,Math.floor(s));const h=Math.floor(s/3600),m=Math.floor(s%3600/60),n=s%60;return(h?h+":"+String(m).padStart(2,"0"):String(m).padStart(2,"0"))+":"+String(n).padStart(2,"0")};
const kac=t=>t.replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const kd=document.getElementById("kisiler");
V.konusmacilar.forEach(k=>{const e=document.createElement("span");e.className="kisi";
 e.innerHTML=`<i style="background:${renk[k.kim]}"></i><b>${kac(k.kim)}</b><small>%${k.pay} · ${sure(k.sure)}</small>`;
 e.onclick=()=>{kapali.has(k.kim)?kapali.delete(k.kim):kapali.add(k.kim);e.classList.toggle("kapali");ciz()};kd.appendChild(e)});
let satirlar=[];
function ciz(){
 const q=document.getElementById("ara").value.trim().toLocaleLowerCase("tr");const kg=document.getElementById("karegizle").checked;
 liste.innerHTML="";satirlar=[];
 for(const o of V.olaylar){
  if(o.tur==="soz"&&kapali.has(o.kim))continue;if(o.tur==="kare"&&(kg||q))continue;
  if(q&&!(o.metin||"").toLocaleLowerCase("tr").includes(q))continue;
  const d=document.createElement("div");d.className="s";d.dataset.t=o.t;
  let ic;
  if(o.tur==="soz"){let m=kac(o.metin);if(q){m=m.replace(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"),"gi"),x=>"<mark>"+x+"</mark>")}
   ic=`<span class="kim" style="color:${renk[o.kim]||"inherit"}">${kac(o.kim)}</span><span class="${o.guven<0.55?"supheli":""}">${m}</span>`;d.dataset.son=o.son}
  else if(o.tur==="kare")ic=`<div class="kare"><img loading="lazy" src="${o.dosya}" alt="ekran ${sure(o.t)}"></div>`;
  else ic=`<span class="isaret">⭐ ${kac(o.metin)}</span>`;
  d.innerHTML=`<span class="z">${sure(o.t)}</span><div>${ic}</div>`;
  d.onclick=ev=>{if(ev.target.tagName==="IMG"){buyut(ev.target.src);return}ses.currentTime=o.t;ses.play()};
  liste.appendChild(d);if(o.tur==="soz")satirlar.push(d)}
 if(!liste.children.length)liste.innerHTML='<div class="bos">Eşleşen satır yok.</div>'}
let simdiki=null;
ses.addEventListener("timeupdate",()=>{const t=ses.currentTime;let bul=null;
 for(const d of satirlar){if(+d.dataset.t<=t+0.15)bul=d;else break}
 if(bul!==simdiki){simdiki&&simdiki.classList.remove("simdi");simdiki=bul;
  if(bul){bul.classList.add("simdi");if(document.getElementById("takip").checked)bul.scrollIntoView({block:"center",behavior:"smooth"})}}});
document.getElementById("hiz").onchange=e=>ses.playbackRate=+e.target.value;ses.playbackRate=1.5;
document.getElementById("ara").oninput=ciz;document.getElementById("karegizle").onchange=ciz;
const by=document.getElementById("buyuk");function buyut(s){by.querySelector("img").src=s;by.style.display="flex"}by.onclick=()=>by.style.display="none";
document.addEventListener("keydown",e=>{if(e.target.tagName==="INPUT")return;
 if(e.code==="Space"){e.preventDefault();ses.paused?ses.play():ses.pause()}
 if(e.code==="ArrowRight")ses.currentTime+=5;if(e.code==="ArrowLeft")ses.currentTime-=5;if(e.key==="Escape")by.style.display="none"});
ciz();
</script></body></html>
"""


def olustur(klasor: str) -> str:
    yol = os.path.join(klasor, "dokum.json")
    if not os.path.exists(yol):
        raise SystemExit("Önce işle: tutanak isle")
    veri = oku_json(yol)
    veri.pop("kelimeler", None)
    baslik = html.escape(f"{veri.get('ad', '')} · Tutanak")
    gomulu = json.dumps(veri, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    sayfa = SABLON.replace("__BASLIK__", baslik).replace("__VERI__", gomulu)
    hedef = os.path.join(klasor, "izle.html")
    with open(hedef, "w", encoding="utf-8") as f:
        f.write(sayfa)
    return hedef
