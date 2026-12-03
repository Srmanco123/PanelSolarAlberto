/* Service worker del Panel Solar (PWA).
   - Caché y clave de navegación separadas POR RUTA (BASE), para que dos paneles del mismo
     dominio (p. ej. .../Panel_Solar/ y .../panel-compartida/) no se pisen.
   - Solo intercepta GET del mismo origen (el botón «Actualizar ahora» hace POST a api.github.com: pasa de largo).
   - Navegación: RED primero, caché solo como respaldo sin conexión.
   - Datos cifrados (d/*.json): RED primero (cambian cada hora); nunca servir una versión vieja.
   - Estáticos (iconos/manifest): caché primero, ignorando la query. */
const BASE = self.location.pathname.replace(/[^/]*$/, "");   // carpeta donde vive sw.js = ámbito de esta app
const CACHE = "panel-solar:" + BASE;
const NAV = "index:" + BASE;                                  // clave fija de la página de navegación

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", e => e.waitUntil((async () => {
  // borra solo cachés antiguas DE ESTA app (nunca las de otro panel del mismo dominio)
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => k.startsWith("panel-solar:" + BASE) && k !== CACHE).map(k => caches.delete(k)));
  await self.clients.claim();
})()));

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;                 // POST (GitHub API) y demás: sin tocar
  let url;
  try { url = new URL(req.url); } catch (_) { return; }
  if (url.origin !== self.location.origin) return;  // cross-origin: sin tocar

  // navegación: red primero, caché de respaldo
  if (req.mode === "navigate" || req.destination === "document") {
    e.respondWith((async () => {
      try {
        const net = await fetch(req);
        const c = await caches.open(CACHE);
        c.put(NAV, net.clone());
        return net;
      } catch (_) {
        const c = await caches.open(CACHE);
        return (await c.match(NAV)) || Response.error();
      }
    })());
    return;
  }

  // datos cifrados de cada usuario: red primero (no servir viejo); caché solo si no hay red
  if (url.pathname.startsWith(BASE + "d/")) {
    e.respondWith((async () => {
      const c = await caches.open(CACHE);
      try {
        const net = await fetch(req, { cache: "no-store" });
        if (net.ok) c.put(req, net.clone());
        return net;
      } catch (_) {
        return (await c.match(req, { ignoreSearch: true })) || Response.error();
      }
    })());
    return;
  }

  // estáticos: caché primero
  e.respondWith((async () => {
    const c = await caches.open(CACHE);
    const hit = await c.match(req, { ignoreSearch: true });
    if (hit) return hit;
    try {
      const net = await fetch(req);
      if (net.ok) c.put(req, net.clone());
      return net;
    } catch (_) {
      return hit || Response.error();
    }
  })());
});
