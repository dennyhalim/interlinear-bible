/* Vox Veritatis: where the JSON data comes from, shared by every page. Sets window.VoxData.
   Order: ?data=URL in the address, <meta name="vox-data" content="URL"> in the page, then data/v1/ next to the page.
   A URL must be on the same site or https; anything else is ignored. The page's Content-Security-Policy (connect-src)
   is the real allow-list: to use another host, add it there. Example (jsDelivr, pinned to a tag):
   https://cdn.jsdelivr.net/gh/USER/REPO@v1.0.0/web/data/v1/ */
(() => {
  "use strict";

  function resolve() {
    const meta = document.querySelector('meta[name="vox-data"]');
    for (const raw of [new URLSearchParams(location.search).get("data"), meta && meta.content, "data/v1/"]) {
      if (!raw) continue;
      try {
        const u = new URL(raw, location.href);
        if (u.origin === location.origin || u.protocol === "https:") {
          if (!u.pathname.endsWith("/")) u.pathname += "/";
          u.search = u.hash = "";
          return u;
        }
      } catch (e) { /* not a URL: fall through */ }
      console.warn("Data URL ignored:", raw);
    }
  }

  const cache = new Map();
  const data = {
    base: resolve(),
    build: "",                                   // set by the page once manifest.json is read; added to every other URL
    once(path) {                                 // a data file loaded one time, kept for later calls
      if (!cache.has(path)) cache.set(path, data.json(path).catch((e) => { cache.delete(path); throw e; }));
      return cache.get(path);
    },
    el(tag, cls, text) {                         // a new element, text set as text (never as HTML)
      const e = document.createElement(tag);
      if (cls) e.className = cls;
      if (text) e.textContent = text;
      return e;
    },
    async json(path, fresh) {
      const url = new URL(path, data.base).href + (fresh ? "" : "?v=" + data.build);
      const res = await fetch(url, fresh ? { cache: "no-cache" } : undefined);
      if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
      return res.json();
    },
  };
  window.VoxData = data;
})();
