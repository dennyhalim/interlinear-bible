/* Vox Veritatis service worker: offline reading and install.
   Page files (html, js, css, icons): network first, the cached copy when offline, so an update arrives when online
   and nothing needs a version bump. Data files carry ?v=build in their URL and never change: cache first.
   manifest.json (the data's build id): network first; when the build changes the data cache is emptied. */
const SHELL = "vv-shell";
const DATA = "vv-data";
const PRECACHE = ["./", "index.html", "license.html", "base.js", "panel.js", "search.js", "app.js", "license.js", "style.css", "icons/icon.svg", "icons/icon-192.png"];

self.addEventListener("install", (e) => e.waitUntil(caches.open(SHELL).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET") return;
  if (url.pathname.endsWith("/manifest.json")) e.respondWith(manifest(req));
  else if (url.searchParams.has("v")) e.respondWith(cacheFirst(e));
  else if (url.origin === self.location.origin) e.respondWith(networkFirst(e));
});

/* The copy goes into the cache while the page already gets its answer (waitUntil keeps the worker alive for it). */
async function cacheFirst(e) {
  const req = e.request;
  const cache = await caches.open(DATA);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) e.waitUntil(cache.put(req, res.clone()));
  return res;
}

async function networkFirst(e) {
  const req = e.request;
  const cache = await caches.open(SHELL);
  try {
    const res = await fetch(req);
    if (res.ok) e.waitUntil(cache.put(req, res.clone()));
    return res;
  } catch (err) {
    return (await cache.match(req, { ignoreSearch: true })) || (req.mode === "navigate" && (await cache.match("index.html"))) || Response.error();
  }
}

async function manifest(req) {
  const cache = await caches.open(DATA);
  try {
    const res = await fetch(req);
    if (!res.ok) throw new Error("HTTP " + res.status);
    const [old, now] = await Promise.all([cache.match(req).then((r) => r && r.json()).catch(() => null), res.clone().json()]);
    if (old && old.build !== now.build) for (const key of await cache.keys()) await cache.delete(key);
    await cache.put(req, res.clone());
    return res;
  } catch (err) {
    return (await cache.match(req)) || Response.error();
  }
}
