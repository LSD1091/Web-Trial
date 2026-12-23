// Permite abrir la web sin conexión con los últimos datos descargados.
"use strict";
const WEB = "trial-web-__VERSION__"; // La publicación pone aquí una huella de los archivos.
const DATOS = "trial-datos";
const ARCHIVOS = ["index.html", "manifest.webmanifest", "leaflet/leaflet.js", "leaflet/leaflet.css", "iconos/192.png",
  "fuentes/barlow-condensed-latin-600-normal.woff2", "fuentes/barlow-condensed-latin-700-normal.woff2",
  "fuentes/barlow-latin-400-normal.woff2", "fuentes/barlow-latin-600-normal.woff2"];

async function guardarDatos() {
  const c = await caches.open(DATOS), r = await fetch("publicado/indice.json", { cache: "no-cache" });
  if (!r.ok) return;
  const { ediciones, mundial = [] } = await r.clone().json();
  await Promise.all([...ediciones, ...mundial].map(async e => {
    const x = await fetch("publicado/" + e.archivo, { cache: "no-cache" });
    if (x.ok) await c.put("publicado/" + e.archivo, x);
  }));
  await c.put("publicado/indice.json", r);
}

addEventListener("install", ev => ev.waitUntil((async () => {
  await (await caches.open(WEB)).addAll(ARCHIVOS.map(a => new Request(a, { cache: "reload" })));
  await guardarDatos().catch(() => {}); // Sin datos ahora, se guardarán al usar la web.
  await skipWaiting();
})()));

addEventListener("activate", ev => ev.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("trial-web-") && k !== WEB) await caches.delete(k);
  await clients.claim();
})()));

// Primero la red; si no responde a tiempo, la copia guardada.
async function red(peticion, cache, clave, espera) {
  const c = await caches.open(cache);
  const deRed = fetch(peticion).then(async r => {
    if (!r.ok) throw new Error(r.status);
    await c.put(clave, r.clone());
    return r;
  });
  deRed.catch(() => {});
  try {
    return await Promise.race([deRed, new Promise((_, no) => setTimeout(() => no(new Error("lento")), espera))]);
  } catch {
    const copia = await c.match(clave);
    if (!copia) return deRed;
    const h = new Headers(copia.headers);
    h.set("X-Copia", "1");
    return new Response(copia.body, { status: 200, headers: h });
  }
}

addEventListener("fetch", ev => {
  const u = new URL(ev.request.url);
  if (ev.request.method !== "GET" || !u.href.startsWith(registration.scope)) return; // El mapa de fondo no se guarda.
  if (u.pathname.includes("/publicado/")) ev.respondWith(red(ev.request, DATOS, u.origin + u.pathname, 8000));
  else if (ev.request.mode === "navigate") ev.respondWith(red(ev.request, WEB, new URL("index.html", registration.scope).href, 4000));
  else ev.respondWith(caches.open(WEB).then(c => c.match(ev.request)).then(r => r || fetch(ev.request)));
});
