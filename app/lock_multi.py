"""
Candado MULTIUSUARIO para la app compartida (una sola web para varias personas).

A diferencia de lock.py (una web = un cifrado inline), aquí:
  - cada persona tiene su propio cifrado en  d/<route_id(email)>.json  (payload AES-256-GCM),
  - index.html es una página de ACCESO sin datos: al entrar, calcula el hash de tu email,
    busca tu archivo y lo descifra con tu contraseña.

Sal DETERMINISTA derivada SOLO del email (no de la contraseña): así la sal es estable entre
las actualizaciones horarias —«Recordar» sobrevive— y nunca se publica un oráculo rápido de
la contraseña (la contraseña solo se puede atacar a través de los 600 000 PBKDF2 del cifrado).
El route_id (nombre de archivo) y la sal son hashes del email: solo permiten confirmar que un
email está dado de alta, nunca leer sus datos.
"""
import base64
import gzip
import hashlib
import json
import os

from lock import ITER, _material


def _salt_email(usuario):
    # sal estable y única por persona; depende solo del email, nunca de la contraseña
    return hashlib.sha256(b"panel-salt\n" + usuario.strip().lower().encode("utf-8")).digest()[:16]


def route_id(usuario):
    # nombre del archivo cifrado de esa persona (hash del email; no reversible)
    return hashlib.sha256(("route\n" + usuario.strip().lower()).encode("utf-8")).hexdigest()[:32]


def payload(html, usuario, contrasena):
    """Devuelve el JSON cifrado ({s,i,n,c}) del panel de esa persona."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    salt, iv = _salt_email(usuario), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(
        _material(usuario, contrasena))
    ct = AESGCM(key).encrypt(iv, gzip.compress(html.encode("utf-8"), 9), None)
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return json.dumps({"s": b64(salt), "i": b64(iv), "n": ITER, "c": b64(ct)})


# Página de acceso. No lleva datos de nadie: los cifrados están en d/<id>.json y se piden al entrar.
MULTI_LOGIN_PAGE = r"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Panel solar</title>
<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="#e8a317">
<link rel="apple-touch-icon" href="apple-touch-180.png">
<script>if('serviceWorker' in navigator){addEventListener('load',function(){navigator.serviceWorker.register('sw.js').catch(function(){});});}</script>
<style>
:root{--bg:#f4f5f7;--card:#fff;--fg:#1d2433;--muted:#667085;--line:#d9dde5;--acc:#e8a317;--bad:#c0392b}
@media (prefers-color-scheme:dark){:root[data-theme="dark"]{--bg:#11151c;--card:#1a2029;--fg:#e8ebf0;--muted:#98a2b3;--line:#2d3542;--bad:#ef6b5b}}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
  font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;padding:16px}
form{width:100%;max-width:340px;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:28px 24px}
h1{margin:0 0 4px;font-size:1.375rem;letter-spacing:-.02em}
p{margin:0 0 20px;color:var(--muted);font-size:.875rem}
label{display:block;font-size:.75rem;color:var(--muted);margin:12px 0 4px}
input[type=text],input[type=password]{width:100%;padding:11px 12px;border:1px solid var(--line);border-radius:8px;
  background:transparent;color:var(--fg);font-size:1rem}
input:focus{outline:2px solid var(--acc);outline-offset:1px}
.rem{display:flex;gap:8px;align-items:center;margin:14px 0 0;font-size:.875rem;color:var(--muted)}
button{width:100%;margin-top:18px;padding:12px;border:0;border-radius:8px;background:var(--acc);color:#1d1d1d;
  font-weight:600;font-size:1rem;cursor:pointer}
button:disabled{opacity:.6;cursor:wait}
.err{color:var(--bad);font-size:.875rem;min-height:1.3em;margin-top:10px}
#mot{position:fixed;inset:0;z-index:0;pointer-events:none;opacity:.5}
form{position:relative;z-index:2;animation:cardin .6s cubic-bezier(.2,.7,.2,1) both}
@keyframes cardin{from{opacity:0;transform:translateY(10px) scale(.98);filter:blur(10px)}to{opacity:1;transform:none;filter:blur(0)}}
#telon{position:fixed;inset:0;z-index:5;pointer-events:none}
#telon .tl{position:absolute;top:0;bottom:0;width:51%;background:var(--card);transition:transform .7s cubic-bezier(.8,0,.2,1)}
#telon .tl.l{left:0;border-right:1px solid var(--line)}
#telon .tl.r{right:0}
#telon.open .tl.l{transform:translateX(-100%)}
#telon.open .tl.r{transform:translateX(100%)}
#telon .brand{position:absolute;inset:0;display:grid;place-items:center;font:700 1.7rem/1 system-ui,sans-serif;color:var(--acc);transition:opacity .4s}
#telon.open .brand{opacity:0}
@media (prefers-reduced-motion:reduce){#telon{display:none}form{animation:none}}
</style></head><body>
<canvas id="mot"></canvas>
<div id="telon"><div class="tl l"></div><div class="tl r"></div><div class="brand">☀ Panel</div></div>
<form id="f" autocomplete="on">
  <h1>☀ Panel solar</h1>
  <p>Acceso privado</p>
  <label for="u">Usuario (email de Deye)</label><input id="u" type="text" autocomplete="username" autocapitalize="none" required>
  <label for="p">Contraseña</label><input id="p" type="password" autocomplete="current-password" required>
  <label class="rem"><input id="r" type="checkbox"> Recordar en este dispositivo</label>
  <button id="b">Entrar</button>
  <div class="err" id="e" role="alert"></div>
</form>
<script>
// clave de almacenamiento separada por ruta: así esta app no choca con otra del mismo dominio
const KEY="panelsolar.k:"+location.pathname.replace(/[^/]*$/,"");
const d64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function routeId(u){
  const h=await crypto.subtle.digest("SHA-256",new TextEncoder().encode("route\n"+u.trim().toLowerCase()));
  return Array.from(new Uint8Array(h)).map(b=>b.toString(16).padStart(2,"0")).join("").slice(0,32);
}
async function fetchPayload(id){
  try{const r=await fetch("d/"+id+".json",{cache:"no-store"});if(r.ok)return await r.json();}catch(e){}
  return null;   // 404 o sin conexión: null (no borra el recordatorio)
}
async function derive(u,p,P){
  const m=new TextEncoder().encode(u.trim().toLowerCase()+"\n"+p);
  const base=await crypto.subtle.importKey("raw",m,"PBKDF2",false,["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({name:"PBKDF2",hash:"SHA-256",salt:d64(P.s),iterations:P.n},base,256));
}
async function unlock(P,raw){
  const key=await crypto.subtle.importKey("raw",raw,"AES-GCM",false,["decrypt"]);
  const gz=await crypto.subtle.decrypt({name:"AES-GCM",iv:d64(P.i)},key,d64(P.c));
  return await new Response(new Blob([gz]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
}
function show(html){document.open();document.write(html);document.close();}
const st=w=>({get(){try{return window[w].getItem(KEY)}catch(e){return null}},
  set(v){try{window[w].setItem(KEY,v)}catch(e){}},del(){try{window[w].removeItem(KEY)}catch(e){}}});
const ss=st("sessionStorage"),lsL=st("localStorage");
const ls={get(){return ss.get()||lsL.get()},set(v,rem){ss.set(v);if(rem)lsL.set(v)},del(){ss.del();lsL.del()}};
if(!(window.crypto&&crypto.subtle&&window.DecompressionStream)){
  document.getElementById("e").textContent="Este navegador no permite descifrar el panel (ábrelo por https y en un navegador actualizado).";
  document.getElementById("b").disabled=true;
}
// sesión recordada (guardamos id + sal + clave derivada, nunca la contraseña)
(async()=>{const s=ls.get();if(!s)return;
  let o;try{o=JSON.parse(s);}catch(e){ls.del();return;}
  const P=await fetchPayload(o.id);
  if(!P)return;                         // sin conexión / 404: conservar y mostrar formulario
  if(o.s!==P.s){ls.del();return;}        // (la sal por email no cambia; por si acaso)
  try{show(await unlock(P,d64(o.k)));}catch(e){ls.del();}   // clave inválida (cambió la contraseña)
})();
document.getElementById("f").addEventListener("submit",async ev=>{
  ev.preventDefault();const b=document.getElementById("b"),e=document.getElementById("e");
  b.disabled=true;b.textContent="Comprobando…";e.textContent="";
  const u=document.getElementById("u").value,p=document.getElementById("p").value;
  let P=null,html=null,k=null;
  try{ P=await fetchPayload(await routeId(u)); }catch(x){}
  if(P){ try{ k=await derive(u,p,P); html=await unlock(P,k); }catch(x){} }
  if(html===null){e.textContent="Usuario o contraseña incorrectos.";b.disabled=false;b.textContent="Entrar";return;}
  ls.set(JSON.stringify({id:await routeId(u),s:P.s,k:btoa(String.fromCharCode(...k))}),document.getElementById("r").checked);
  show(html);
});
/* telón + motas (acceso) */
(function(){var red=matchMedia("(prefers-reduced-motion:reduce)").matches;
  var t=document.getElementById("telon");
  if(t&&!red){requestAnimationFrame(function(){setTimeout(function(){t.classList.add("open");},140);});setTimeout(function(){t.style.display="none";},1050);}
  else if(t){t.style.display="none";}
  var cv=document.getElementById("mot");
  if(cv&&!red){var ctx=cv.getContext("2d"),W,H,ps;
    function sz(){W=cv.width=innerWidth;H=cv.height=innerHeight;ps=Array.from({length:Math.min(60,W/26|0)},function(){return{x:Math.random()*W,y:Math.random()*H,r:Math.random()*1.6+.4,v:Math.random()*.3+.05};});}
    sz();addEventListener("resize",sz);
    var col=(getComputedStyle(document.documentElement).getPropertyValue("--acc")||"#e8a317").trim();
    (function f(){ctx.clearRect(0,0,W,H);ctx.fillStyle=col;ctx.globalAlpha=.3;
      ps.forEach(function(p){p.y-=p.v;if(p.y<-2){p.y=H+2;p.x=Math.random()*W;}ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,7);ctx.fill();});
      requestAnimationFrame(f);})();}
})();
</script></body></html>"""
