/* Vox Veritatis word panel (M3): Strong's entries and a verse word by word, in a modal <dialog>.
   Reads lex/*.json, words/BOOK/N.json and morph.json through VoxData. Every value is inserted as text; a lexicon
   definition is copied node by node and only <b>, <i> and <br> are kept. Opened by app.js:
   VoxPanel.word(["H430", "H853"]) and VoxPanel.verse(book, chapter, verse). */
(() => {
  "use strict";
  const data = window.VoxData;
  const { el } = data;
  const $ = (id) => document.getElementById(id);
  const KEEP = new Set(["b", "i", "br"]);
  let current = null;                                         // the view on show; a slow answer for an old view is ignored

  const load = (path) => data.once(path);                     // each file is fetched once

  const baseOf = (s) => /^[HG]\d+/.exec(s)[0];                // H7225G -> H7225
  const shardOf = (base) => base[0] + Math.floor(+base.slice(1) / 100);
  const hebrew = (s) => s[0] === "H";

  /* The entries of a Strong's number; with a sense letter (H7225G) that sense comes first. */
  async function entries(key) {
    const base = baseOf(key);
    const list = (await load(`lex/${shardOf(base)}.json`))[base] || [];
    return [...list.filter((e) => e.d === key), ...list.filter((e) => e.d !== key)];
  }

  /* A definition. In a Greek entry, a Hebrew word that has Strong's numbers (e.h = [[word, [numbers]]]) is followed by
     (H7725) buttons, the first time it appears; they open that entry, and "Kembali" returns here. */
  function definition(html, hebrewWords, view) {
    const out = el("div", "def");
    const numbers = new Map(hebrewWords || []);
    const finder = numbers.size ? new RegExp([...numbers.keys()].sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g") : null;
    const text = (dest, s) => {
      let pos = 0;
      for (const m of finder ? s.matchAll(finder) : []) {
        if (!numbers.has(m[0])) continue;
        dest.append(s.slice(pos, m.index));
        const w = el("span", "", m[0]);
        w.lang = "he";
        dest.append(w, " (");
        numbers.get(m[0]).forEach((key, i) => {
          const b = el("button", "sbtn hb", key);
          b.type = "button";
          b.addEventListener("click", () => show(wordView([key], view)));
          dest.append(i ? ", " : "", b);
        });
        dest.append(")");
        numbers.delete(m[0]);                                 // only the first appearance gets numbers
        pos = m.index + m[0].length;
      }
      dest.append(s.slice(pos));
    };
    const copy = (src, dest) => {
      for (const n of src.childNodes) {
        if (n.nodeType === 3) text(dest, n.data);
        else if (n.nodeType === 1) {
          const tag = n.tagName.toLowerCase();
          if (KEEP.has(tag)) { const c = document.createElement(tag); copy(n, c); dest.append(c); }
          else copy(n, dest);                                 // any other tag: keep its text only
        }
      }
    };
    copy(new DOMParser().parseFromString(html, "text/html").body, out);   // parsing runs no script and loads nothing
    return out;
  }

  function original(text, key) {
    const s = el("span", "orig", text);
    s.lang = hebrew(key) ? "he" : "grc";
    if (hebrew(key)) s.dir = "rtl";
    return s;
  }

  function entryNode(e, open, view) {
    const sec = el("section", "entry");
    const head = el("h3");
    head.append(original(e.w || "", e.d), el("span", "num", " " + e.d));
    sec.append(head);
    if (e.t) sec.append(el("p", "tr", e.t));
    const gloss = el("p", "gl");
    gloss.append(el("strong", "", e.i || e.e || ""));
    if (e.i && e.e) gloss.append(` (${e.e})`);
    sec.append(gloss);
    if (e.m) {
      const d = el("details");
      d.open = open;
      d.append(el("summary", "", "Definisi (Inggris)"), definition(e.m, e.h, view));
      sec.append(d);
    }
    return sec;
  }

  function wordView(keys, back) {
    const view = { title: keys.join(", "), back, build: async () => {
      const lists = await Promise.all(keys.map(entries));
      return lists.flatMap((list, i) => list.length
        ? list.map((e, j) => entryNode(e, i === 0 && j === 0, view))
        : [el("p", "", `Tidak ada entri untuk ${keys[i]}.`)]);
    } };
    return view;
  }

  function verseView(book, chapter, verse) {
    const view = { title: `${book.name} ${chapter}:${verse}`, back: null, build: async () => {
      const [doc, morph] = await Promise.all([load(`words/${book.code}/${chapter}.json`), load("morph.json")]);
      const words = doc.verses[verse];
      if (!words) return [el("p", "", "Belum ada data kata untuk ayat ini.")];
      const list = el("ol", "iws");
      for (const [surface, translit, strongs, codes, gloss] of words) {
        const li = el("li", "iw");
        const key = strongs[strongs.length - 1] || strongs[0] || "G";
        li.append(original(surface.replaceAll("/", "·"), key));
        if (translit && translit !== surface) li.append(" ", el("i", "", translit));
        li.append(el("p", "gl", gloss));
        const row = el("p", "sn");
        for (const s of strongs) {
          const b = el("button", "sbtn", s);
          b.type = "button";
          b.addEventListener("click", () => show(wordView([s], view)));
          row.append(b, " ");
        }
        li.append(row);
        if (codes.length) li.append(el("p", "mo", codes.map((c) => morph[c] || c).join(" + ")));
        list.append(li);
      }
      return [list];
    } };
    return view;
  }

  async function show(view) {
    const dlg = $("panel");
    const body = $("panel-body");
    const wasOpen = dlg.open;
    current = view;
    $("panel-title").textContent = view.title;
    $("panel-back").hidden = !view.back;
    body.replaceChildren(el("p", "", "Memuat…"));
    if (!wasOpen) dlg.showModal ? dlg.showModal() : dlg.setAttribute("open", "");
    try {
      const nodes = await view.build();
      if (current !== view) return;
      body.replaceChildren(...nodes);
    } catch (e) {
      console.error(e);
      if (current === view) body.replaceChildren(el("p", "", "Data kata tidak dapat dimuat. Periksa koneksi, lalu coba lagi."));
    }
    if (wasOpen && current === view) $("panel-title").focus({ preventScroll: true });   // tells screen readers the view changed
  }

  function close() {
    const dlg = $("panel");
    if (dlg.close) dlg.close(); else dlg.removeAttribute("open");
  }

  $("panel-back").addEventListener("click", () => show(current.back));
  $("panel-close").addEventListener("click", close);
  $("panel").addEventListener("click", (e) => { if (e.target === $("panel")) close(); });   // a click on the backdrop
  $("panel").addEventListener("close", () => { current = null; });

  window.VoxPanel = { word: (keys) => show(wordView(keys, null)), verse: (book, chapter, verse) => show(verseView(book, chapter, verse)) };
})();
