/* Vox Veritatis search (M4). One box, four kinds of query:
     Yoh 3:16, Kejadian 1        a reference                      -> a link
     G3056, H430                 a Strong's number                -> its entry and the verses where it occurs
     ἀρχή, ראשית, logos, firman    original word, transliteration, gloss -> matching Strong's numbers
     pada mula, "pada mula"      Indonesian words (all of them) or an exact phrase -> verses
   Options (the "Pencarian lanjutan" box): whole words only (benam does not match membenamkan or dibenam), the typed
   words as one exact phrase, and a scope: the Old or New Testament or a single book.
   Everything runs in the browser over the JSON files (lemma.json, occ/*.json, search/ot.json and nt.json); each file
   is loaded once, when first needed. Results are built as DOM text, the matched words in <mark>.
   VoxSearch.run(query, books, {word, phrase, scope}) resolves to an array of nodes. */
(() => {
  "use strict";
  const data = window.VoxData;
  const { el } = data;
  const SCRIPT = /[\u0370-\u03ff\u1f00-\u1fff\u0590-\u05ff]/;            // Greek or Hebrew letters
  const PAGE = 50;                                                       // verses shown at a time
  const REFS_SHOWN = 200;                                                // occurrences shown before "show all"
  const MAX_ROWS = 15;                                                   // Strong's numbers shown for a word

  /* Without accents, vowel points and case: ἀρχή -> αρχη, רֵאשִׁית -> ראשית. */
  const fold = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").replace(/[\u05be\u05c3]/g, "").toLowerCase().replace(/ς/g, "σ");
  const latin = (s) => fold(s).replace(/[^a-z0-9]/g, "");                // e.lo.him -> elohim
  const num = (n) => n.toLocaleString("id-ID");                            // 31218 -> 31.218
  const terms = (q) => [...q.matchAll(/"([^"]+)"|(\S+)/g)].map((m) => (m[1] || m[2]).trim()).filter(Boolean);

  const letter = (c) => c !== undefined && /[\p{L}\p{N}]/u.test(c);
  const SCOPE = { OT: "Perjanjian Lama", NT: "Perjanjian Baru" };

  /* Index of `term` in `text` (both lowercase) from `from`, or -1. With whole = true a match must not touch a letter or
     digit on either side, so benam is found in "benam di air" and "benam, lalu" but not in membenamkan or dibenam
     (a hyphen or punctuation is a boundary: bangsa is found in bangsa-bangsa). */
  function find(text, term, whole, from = 0) {
    const atStart = whole && letter(term[0]);
    const atEnd = whole && letter(term[term.length - 1]);
    for (let i = text.indexOf(term, from); i >= 0; i = text.indexOf(term, i + 1)) {
      if (atStart && letter(text[i - 1])) continue;
      if (atEnd && letter(text[i + term.length])) continue;
      return i;
    }
    return -1;
  }

  /* code -> true when a book is inside the scope: "" (all), "OT", "NT" or one book code. */
  function inScope(scope, books) {
    if (!scope) return () => true;
    if (SCOPE[scope]) {
      const codes = new Set(books.filter((b) => b.testament === scope).map((b) => b.code));
      return (code) => codes.has(code);
    }
    return (code) => code === scope;
  }

  const scopeLabel = (scope, books) => SCOPE[scope] || (books.find((b) => b.code === scope) || { name: scope }).name;

  const optional = (path) => data.once(path).catch((e) => { if (/HTTP 404/.test(e.message)) return []; throw e; });
  const section = (title, ...nodes) => [el("h2", "", title), ...nodes];

  /* ---- reference: "Yoh 3:16", "1 Korintus 13", "kej 1" ---- */
  function reference(q, books) {
    const m = /^(.+?)\s*(\d+)(?:\s*[:.]\s*(\d+))?$/.exec(q);
    if (!m) return null;
    const name = latin(m[1]);
    if (name.length < 2) return null;
    const exact = books.filter((b) => [b.name, b.abbr, b.code].some((x) => latin(x) === name));
    const near = exact.length ? exact : books.filter((b) => latin(b.name).startsWith(name));
    if (near.length !== 1) return null;                                  // unknown or ambiguous: not a reference
    const [book, ch, verse] = [near[0], +m[2], m[3] === undefined ? null : +m[3]];
    const ok = ch >= 1 && ch <= book.chapters && book.verses[ch - 1] > 0 && (verse === null || verse <= book.verses[ch - 1]);
    return { book, ch, verse, ok };
  }

  function referenceNodes(r) {
    const label = `${r.book.name} ${r.ch}${r.verse === null ? "" : ":" + r.verse}`;
    if (!r.ok) return section("Rujukan", el("p", "", `${label} tidak ada.`));
    const a = el("a", "", `Buka ${label} ›`);
    a.href = `#${r.book.code}.${r.ch}${r.verse === null ? "" : "." + r.verse}`;
    const p = el("p");
    p.append(a);
    return section("Rujukan", p);
  }

  /* ---- Strong's numbers ---- */
  let lemmaP = null;
  function lemmas() {
    lemmaP = lemmaP || data.once("search/lemma.json").then((raw) => Object.entries(raw).map(([key, [w, t, g, n]]) => ({ key, w, t, g, n })));
    return lemmaP;                                                       // folded forms (wf, tl, gl, gw) are added when a query first needs them
  }

  function lemmaRow(r) {
    const li = el("li", "lm");
    const b = el("button", "sbtn", r.key);
    b.type = "button";
    b.addEventListener("click", () => window.VoxPanel.word([r.key]));
    const orig = el("span", "orig", r.w);
    orig.lang = r.key[0] === "H" ? "he" : "grc";
    if (r.key[0] === "H") orig.dir = "rtl";
    const n = el("a", "", `${num(r.n)} ayat`);
    n.href = `#q=${r.key}`;
    li.append(b, " ", orig, " ", el("i", "", r.t), ` ${r.g} · `, n);
    return li;
  }

  /* "Kej 1:1, 1:2; Kel 3:1" with every verse a link; the first REFS_SHOWN, then a button for the rest. */
  function refsNode(refs, books) {
    const abbr = Object.fromEntries(books.map((b) => [b.code, b.abbr]));
    const p = el("p", "refs");
    const fill = (list) => {
      let book = null;
      p.replaceChildren();
      for (const ref of list) {
        const [code, ch, v] = ref.split(".");
        if (code !== book) { p.append(book ? "; " : "", `${abbr[code] || code} `); book = code; } else p.append(", ");
        const a = el("a", "", `${ch}:${v}`);
        a.href = "#" + ref;
        p.append(a);
      }
      if (list.length < refs.length) {
        const more = el("button", "more", `Tampilkan semua ${num(refs.length)} ayat`);
        more.type = "button";
        more.addEventListener("click", () => fill(refs));
        p.append(" ", more);
      }
    };
    fill(refs.slice(0, REFS_SHOWN));
    return p;
  }

  async function strongsNodes(key, books, opts) {
    const row = (await lemmas()).find((r) => r.key === key);
    if (!row) return section(key, el("p", "", `${key} tidak ditemukan dalam teks ini.`));
    const ok = inScope(opts.scope, books);
    const refs = ((await data.once(`occ/${key[0]}${Math.floor(+key.slice(1) / 100)}.json`))[key] || []).filter((r) => ok(r.split(".")[0]));
    const ul = el("ul", "res");
    ul.append(lemmaRow(row));
    const where = opts.scope ? ` di ${scopeLabel(opts.scope, books)}` : "";
    return section("Nomor Strong", ul, el("p", "", `Muncul di ${num(refs.length)} ayat${where}${refs.length ? ":" : "."}`), ...(refs.length ? [refsNode(refs, books)] : []));
  }

  /* ---- original word, transliteration or gloss -> Strong's numbers ---- */
  function lemmaHits(index, q, whole) {
    let score;
    if (SCRIPT.test(q)) {
      const f = fold(q).replace(/\s+/g, "");
      score = (r) => { const w = (r.wf ??= fold(r.w)); return w === f ? 3 : w.startsWith(f) ? 2 : w.includes(f) ? 1 : 0; };
    } else {
      const ts = terms(q).filter((t) => fold(t).length >= 3);            // shorter words match too much
      if (!ts.length || q.includes('"')) return [];
      score = (r) => {
        r.tl ??= latin(r.t);
        r.gl ??= fold(r.g);
        r.gw ??= new Set(r.gl.split(/[^\p{L}\p{N}]+/u));
        let s = 3;
        for (const t of ts) {
          const l = latin(t), g = fold(t);
          if (r.tl === l || r.gw.has(g)) continue;
          if (whole) return 0;                                           // whole words only: the word itself, not a part of one
          if ((l && r.tl.includes(l)) || r.gl.includes(g)) s = Math.min(s, 1); else return 0;
        }
        return s;
      };
    }
    return index.map((r) => [score(r), r]).filter(([s]) => s).sort((a, b) => b[0] - a[0] || b[1].n - a[1].n).map(([, r]) => r);
  }

  /* ---- Indonesian text ---- */
  let rowsP = null;
  function verses() {
    rowsP = rowsP || Promise.all([optional("search/ot.json"), optional("search/nt.json")]).then(([ot, nt]) => {
      const rows = [...ot, ...nt];
      return { rows, lower: rows.map((r) => r[3].toLowerCase()) };            // lowercased once
    });
    return rowsP;
  }

  function marked(text, ts, whole) {
    const lower = text.toLowerCase();
    const found = [];
    if (lower.length === text.length) for (const t of ts) for (let i = find(lower, t, whole); i >= 0; i = find(lower, t, whole, i + t.length)) found.push([i, i + t.length]);
    found.sort((a, b) => a[0] - b[0]);
    const spans = [];                                                   // overlapping matches become one
    for (const f of found) { const last = spans[spans.length - 1]; if (last && f[0] <= last[1]) last[1] = Math.max(last[1], f[1]); else spans.push([...f]); }
    const out = document.createDocumentFragment();
    let pos = 0;
    for (const [s, e] of spans) {
      out.append(text.slice(pos, s), el("mark", "", text.slice(s, e)));
      pos = e;
    }
    out.append(text.slice(pos));
    return out;
  }

  async function textNodes(q, books, opts) {
    const ts = (opts.phrase ? [q.replace(/^"|"$/g, "").replace(/\s+/g, " ").trim()] : terms(q)).map((t) => t.toLowerCase());
    if (!ts.length || ts.every((t) => t.length < 2)) return section("Ayat", el("p", "", "Ketik minimal dua huruf."));
    const { rows, lower } = await verses();
    const ok = inScope(opts.scope, books);
    const hits = [];
    let pool = 0;                                                        // verses inside the scope
    for (let i = 0; i < rows.length; i++) {
      if (!ok(rows[i][0])) continue;
      pool++;
      if (ts.every((t) => find(lower[i], t, opts.word) >= 0)) hits.push(i);
    }
    const name = Object.fromEntries(books.map((b) => [b.code, b.name]));
    const ul = el("ul", "res");
    let shown = 0;
    const more = el("button", "more", "");
    more.type = "button";
    const next = () => {
      for (const i of hits.slice(shown, shown + PAGE)) {
        const [code, ch, v, text] = rows[i];
        const a = el("a", "", `${name[code] || code} ${ch}:${v}`);
        a.href = `#${code}.${ch}.${v}`;
        const li = el("li");
        li.append(a, " ", marked(text, ts, opts.word));
        ul.append(li);
      }
      shown = Math.min(hits.length, shown + PAGE);
      more.hidden = shown >= hits.length;
      more.textContent = `Tampilkan ${Math.min(PAGE, hits.length - shown)} berikutnya`;
    };
    more.addEventListener("click", next);
    next();
    const filters = [opts.word && "kata utuh", opts.phrase && "frasa tepat", opts.scope && scopeLabel(opts.scope, books)].filter(Boolean);
    const how = filters.length ? ` (${filters.join(", ")})` : "";
    const status = el("p", "", `${hits.length ? num(hits.length) + " ayat cocok" : "Tidak ada ayat yang cocok"}${how}, dari ${num(pool)} ayat yang sudah diterjemahkan.`);
    status.setAttribute("role", "status");
    return section("Ayat", status, ul, more);
  }

  /* ---- the whole query ---- */
  function help() {
    const p = el("p", "", "Ketik kata atau frasa Indonesia, rujukan seperti Yoh 3:16, nomor Strong seperti G3056 atau H430, atau kata Ibrani atau Yunani seperti ἀρχή. Beri tanda kutip untuk frasa tepat. Di \"Pencarian lanjutan\" Anda dapat mencari kata utuh saja, frasa tepat, atau hanya di satu kitab, Perjanjian Lama, atau Perjanjian Baru.");
    return [p];
  }

  /* Start loading the files a text search needs; called when the search box gets focus, so they arrive while the user types. */
  function warm() {
    lemmas().catch(() => {});
    verses().catch(() => {});
  }

  async function run(query, books, options) {
    const opts = { word: false, phrase: false, scope: "", ...options };
    const q = query.trim();
    if (!q) return help();
    const out = [];
    const ref = opts.phrase ? null : reference(q, books);                // an exact phrase is always a text search
    const sn = opts.phrase ? null : /^([hg])\s*0*(\d+)[a-z]?$/i.exec(q);
    if (!ref && !sn) {                                                   // the files for a word search are fetched side by side
      if (q.length >= 2 && !opts.phrase) lemmas().catch(() => {});
      if (!SCRIPT.test(q)) verses().catch(() => {});
    }
    if (ref) out.push(...referenceNodes(ref));
    if (sn) out.push(...await strongsNodes(sn[1].toUpperCase() + sn[2], books, opts));
    if (!ref && !sn) {
      if (q.length >= 2 && !opts.phrase) {
        const hits = lemmaHits(await lemmas(), q, opts.word);
        if (hits.length) {
          const ul = el("ul", "res");
          hits.slice(0, MAX_ROWS).forEach((r) => ul.append(lemmaRow(r)));
          out.push(...section("Kata Ibrani dan Yunani", ul, ...(hits.length > MAX_ROWS ? [el("p", "", `dan ${hits.length - MAX_ROWS} lainnya; persempit pencarian.`)] : [])));
        }
      }
      if (!SCRIPT.test(q)) out.push(...await textNodes(q, books, opts));
      else if (!out.length) out.push(el("p", "", "Tidak ada kata yang cocok."));
    }
    return out;
  }

  window.VoxSearch = { run, warm };
})();
