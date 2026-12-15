// Service worker de SignWEB: guarda en el navegador lo que la página baja una vez (Pyodide, librerías, motor,
// fuentes) para que la segunda visita no vuelva a bajar ~16 MB y para que ande sin conexión.
//
// Cómo no servir versiones viejas después de publicar:
// - Este archivo lleva la versión de la página (la arma herramientas/armar.py): cada publicación es un service worker
//   nuevo. Al instalarse baja la página y sus archivos «?v=versión»; al activarse borra los de otras versiones.
// - La página (navegación) va siempre primero a la red; la copia guardada se usa solo sin conexión.
// - Lo que tiene la versión en la dirección (Pyodide 314.0.8, Firebase 13.5.0, las ruedas, «?v=») nunca cambia: se
//   sirve de la caché. El resto (fuentes, miniaturas, ejemplos) se sirve de la caché y se actualiza por detrás.

const VERSION = "__VERSION__";
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const CACHE_SITIO = "signweb-sitio";
const CACHE_PYODIDE = "signweb-pyodide-314.0.8";
const BASE = new URL("./", self.location.href).href;
const CON_VERSION = ["estilos.css", "app.js", "worker.js", "motor.zip", "cuentas.js", "nube.js"];

self.addEventListener("install", (evento) => {
  evento.waitUntil((async () => {
    const cache = await caches.open(CACHE_SITIO);
    // «no-cache»: GitHub Pages deja la página 10 minutos en la caché HTTP; acá hace falta la recién publicada.
    const pagina = await fetch(BASE, { cache: "no-cache" });
    if (pagina.ok) await cache.put(BASE, pagina);
    await cache.addAll(CON_VERSION.map((nombre) => `${BASE}${nombre}?v=${VERSION}`));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil((async () => {
    for (const nombre of await caches.keys()) {
      if (nombre.startsWith("signweb-") && nombre !== CACHE_SITIO && nombre !== CACHE_PYODIDE) {
        await caches.delete(nombre);  // otra versión de Pyodide
      }
    }
    const cache = await caches.open(CACHE_SITIO);
    for (const pedido of await cache.keys()) {
      const v = new URL(pedido.url).searchParams.get("v");
      if (v && v !== VERSION) await cache.delete(pedido);  // archivos de una publicación anterior
    }
    await self.clients.claim();
  })());
});

function inmutable(url) {
  if (url.href.startsWith(PYODIDE)) return true;
  if (url.origin !== self.location.origin) return false;
  return url.searchParams.has("v") || url.pathname.includes("/firebase/") || url.pathname.includes("/ruedas/");
}

function guardable(url) {
  return url.href.startsWith(PYODIDE) || (url.origin === self.location.origin && url.href.startsWith(BASE));
}

function cacheDe(url) {
  return url.href.startsWith(PYODIDE) ? CACHE_PYODIDE : CACHE_SITIO;
}

async function guardar(pedido, respuesta) {
  if (!respuesta || !respuesta.ok || respuesta.status !== 200 || respuesta.type === "opaque") return;
  const url = new URL(pedido.url || pedido);
  const cache = await caches.open(cacheDe(url));
  await cache.put(pedido, respuesta);
}

async function primeroLaRed(pedido) {
  try {
    const respuesta = await fetch(pedido);
    // Solo la página sin parámetros de prueba (?emulador) se guarda como «la página».
    if (respuesta.ok) await guardar(BASE, respuesta.clone());
    return respuesta;
  } catch (error) {
    const guardada = await caches.match(BASE, { cacheName: CACHE_SITIO });
    if (guardada) return guardada;
    throw error;
  }
}

async function primeroLaCache(pedido) {
  const guardada = await caches.match(pedido, { cacheName: cacheDe(new URL(pedido.url)) });
  if (guardada) return guardada;
  const respuesta = await fetch(pedido);
  await guardar(pedido, respuesta.clone());
  return respuesta;
}

async function cacheYActualizar(evento, pedido) {
  const guardada = await caches.match(pedido, { cacheName: CACHE_SITIO });
  const deLaRed = fetch(pedido).then(async (respuesta) => {
    await guardar(pedido, respuesta.clone());
    return respuesta;
  });
  if (guardada) {
    evento.waitUntil(deLaRed.catch(() => {}));
    return guardada;
  }
  return deLaRed;
}

self.addEventListener("fetch", (evento) => {
  const pedido = evento.request;
  if (pedido.method !== "GET" || pedido.headers.has("range")) return;
  const url = new URL(pedido.url);
  if (!guardable(url)) return;  // Firebase (cuentas y Mis diseños), PyPI, etc.: como siempre
  if (pedido.mode === "navigate") {
    evento.respondWith(primeroLaRed(pedido));
  } else if (url.pathname.endsWith("/sw.js")) {
    return;
  } else if (inmutable(url)) {
    evento.respondWith(primeroLaCache(pedido));
  } else {
    evento.respondWith(cacheYActualizar(evento, pedido));
  }
});

// La primera visita empieza antes de que el service worker esté listo: la página le pasa lo que ya bajó (con la caché
// HTTP del navegador eso no se vuelve a bajar) para que la segunda visita lo tenga todo.
self.addEventListener("message", (evento) => {
  const { tipo, urls } = evento.data || {};
  if (tipo !== "guardar" || !Array.isArray(urls)) return;
  evento.waitUntil((async () => {
    for (const texto of urls) {
      let url;
      try { url = new URL(texto); } catch { continue; }
      if (!guardable(url) || url.pathname.endsWith("/sw.js")) continue;
      if (url.searchParams.has("v") && url.searchParams.get("v") !== VERSION) continue;
      if (await caches.match(url.href, { cacheName: cacheDe(url) })) continue;
      try {
        await guardar(url.href, await fetch(url.href));
      } catch { /* sin conexión: la próxima vez */ }
    }
  })());
});
