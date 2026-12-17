#!/usr/bin/env node
/*
 * Tests for the static reader in web/ (M2): index.html, app.js, style.css. Runs the real page in jsdom against
 * hand-made JSON (no export needed, no network) and checks the colour contrast of style.css.
 *
 * Usage, from the package root (once: npm install --no-save jsdom):   node testkit/test_web.js
 */
const fs = require("fs");
const os = require("os");
const path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");

const WEB = path.resolve(__dirname, "..", "web");
const html = fs.readFileSync(path.join(WEB, "index.html"), "utf8");
const js = fs.readFileSync(path.join(WEB, "app.js"), "utf8");
const css = fs.readFileSync(path.join(WEB, "style.css"), "utf8");
const results = [];
const check = (name, cond) => { results.push(!!cond); console.log((cond ? "PASS " : "FAIL ") + name); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 1500) { for (let t = 0; t < ms; t += 10) { if (fn()) return true; await wait(10); } return false; }

// ---- hand-made data: GEN has 3 chapters, EXO 1 (chapter 2 has no text), MAT 3 (chapters 1-2 have no text) ----
const root = fs.mkdtempSync(path.join(os.tmpdir(), "va-"));
const put = (rel, obj) => { const p = path.join(root, "data/v1", rel); fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, JSON.stringify(obj)); };
put("manifest.json", { schema: 1, build: "abc1234567", license: "CC BY-NC-SA 4.0", attribution: ["Sumber A.", "Sumber B."], counts: { verses: 9 } });
put("books.json", [
  { code: "GEN", name: "Kejadian", abbr: "Kej", testament: "OT", chapters: 3, verses: [4, 2, 1] },
  { code: "EXO", name: "Keluaran", abbr: "Kel", testament: "OT", chapters: 2, verses: [1, 0] },
  { code: "MAT", name: "Matius", abbr: "Mat", testament: "NT", chapters: 3, verses: [0, 0, 1] }]);
put("text/GEN/1.json", { book: "GEN", chapter: 1, verses: {
  1: "¶ Pada mula{H7225} Allah{H430} menciptakan{H1254}{H853} langit",
  2: "Bumi belum berbentuk",
  3: "¶ Berbahagialah orang itu{H3068} | yang tidak berjalan | dalam nasihat",
  4: "<img src=x onerror=\"window.__pwned=1\"> ucapan TUHAN" }, gloss: [4] });
put("text/GEN/2.json", { book: "GEN", chapter: 2, verses: { 1: "¶ satu", 2: "dua" }, gloss: [1, 2] });
put("text/GEN/3.json", { book: "GEN", chapter: 3, verses: { 0: "Untuk pemimpin | pujian{H4210}", 1: "¶ Mengapa bangsa-bangsa ribut" } });
put("text/EXO/1.json", { book: "EXO", chapter: 1, verses: { 1: "¶ Inilah nama" } });
put("text/MAT/3.json", { book: "MAT", chapter: 3, verses: { 1: "¶ Pada mulanya{G3056}" } });

function open({ delay = {}, hash = "", scroll = [] } = {}) {
  const urls = [];
  const dom = new JSDOM(html.replace(/<script[^>]*><\/script>/, ""), { url: "http://localhost/" + hash, runScripts: "outside-only", pretendToBeVisual: true, virtualConsole: new VirtualConsole() });   // page console.error stays quiet
  const w = dom.window;
  w.fetch = async (url) => {
    urls.push(String(url));
    const rel = String(url).split("?")[0];
    await wait(delay[rel] || 0);
    const file = path.join(root, rel);
    return fs.existsSync(file) ? { ok: true, status: 200, json: async () => JSON.parse(fs.readFileSync(file, "utf8")) } : { ok: false, status: 404 };
  };
  w.HTMLElement.prototype.scrollIntoView = function () { scroll.push(this.id); };
  w.scrollTo = () => {};
  w.eval(js);
  return { w, d: w.document, urls, q: (s) => w.document.querySelector(s), qa: (s) => [...w.document.querySelectorAll(s)] };
}
const nav = async (p, hash) => { p.w.location.hash = hash; p.w.dispatchEvent(new p.w.HashChangeEvent("hashchange")); await wait(30); };

(async () => {
  // ---- first load ----
  const p = open();
  await until(() => p.q("#text p"));
  check("loads GEN 1 by default: title, document title, address", p.q("#title").textContent === "Kejadian 1" && p.d.title === "Kejadian 1 · Vox Antiqua" && p.w.location.hash === "#GEN.1");
  check("book list has Old and New Testament groups; the chapter list follows the book",
    p.qa("#book optgroup").map((g) => g.label).join() === "Perjanjian Lama,Perjanjian Baru" && p.q("#book").value === "GEN"
    && p.qa("#chapter option").length === 3 && p.q("#chapter").value === "1");
  check("data URLs carry ?v=build, the manifest does not",
    p.urls[0] === "data/v1/manifest.json" && p.urls.slice(1).every((u) => u.endsWith("?v=abc1234567")));
  const ps = p.qa("#text p");
  check("paragraphs: a ¶ starts one, verses 1-2 share the first, tags and the ¶ are not shown",
    ps.length === 3 && ps[0].textContent.replace(/\s+/g, " ").trim() === "ayat 1 Pada mula Allah menciptakan langit ayat 2 Bumi belum berbentuk"
    && !p.q("#text").textContent.includes("{") && !p.q("#text").textContent.includes("¶"));
  check("verse numbers are <sup> with an id and a hidden 'ayat' for screen readers", p.q("#v1").tagName === "SUP" && p.q("#v1 .sr").textContent === "ayat " && p.q("#v2"));
  check("poetry: lines split at ' | ' with <br>, class poetry", ps[1].classList.contains("poetry") && ps[1].querySelectorAll("br").length === 2 && ps[1].textContent.includes("yang tidak berjalan"));
  check("a verse without translation stands alone (class gl) and a note names it",
    ps[2].classList.contains("gl") && !p.q("#note").hidden && p.q("#note").textContent === "Ayat 4 belum diterjemahkan; ditampilkan sebagai glos kata demi kata.");
  check("HTML in the data is shown as text, never run", !p.q("#text img") && p.w.__pwned === undefined && ps[2].textContent.includes("<img src=x"));
  check("first chapter: no previous link; next skips nothing", p.q("#prev").hidden && p.q("#next").getAttribute("href") === "#GEN.2" && p.q("#next").textContent === "Kejadian 2 ›");
  check("footer shows license, sources and the data build", p.q("#foot").textContent.includes("CC BY-NC-SA 4.0") && p.qa("#foot li").length === 2 && p.q("#foot").textContent.includes("abc1234567"));

  // ---- navigation ----
  await nav(p, "#GEN.3");
  check("hashchange loads the chapter, moves focus to the heading, a title verse (0) is an italic paragraph without a number",
    p.q("#title").textContent === "Kejadian 3" && p.d.activeElement === p.q("#title") && p.q("#text p.st").id === "v0"
    && !p.q("#text p.st sup") && p.q("#chapter").value === "3" && p.q("#note").hidden);
  check("neighbours cross books and skip chapters with no text: GEN 3 -> EXO 1 -> MAT 3 and back",
    p.q("#next").getAttribute("href") === "#EXO.1" && (await nav(p, "#EXO.1"), p.q("#next").getAttribute("href")) === "#MAT.3"
    && p.q("#prev").getAttribute("href") === "#GEN.3" && (await nav(p, "#MAT.3"), p.q("#prev").getAttribute("href")) === "#EXO.1" && p.q("#next").hidden);
  p.q("#book").value = "GEN"; p.q("#book").dispatchEvent(new p.w.Event("change"));
  check("choosing a book goes to its chapter 1; choosing a chapter goes there", p.w.location.hash === "#GEN.1"
    && (p.q("#chapter").value = "2", p.q("#chapter").dispatchEvent(new p.w.Event("change")), p.w.location.hash === "#GEN.2"));

  // ---- errors and races ----
  await nav(p, "#ZZZ.9");
  check("an unknown book gives a message in the alert region and an empty text", !p.q("#error").hidden && p.q("#error").getAttribute("role") === "alert" && p.q("#text").children.length === 0 && p.q("#title").textContent === "Pasal tidak ditemukan");
  await nav(p, "#EXO.2");
  check("a chapter with no text is not requested and says so", !p.q("#error").hidden && !p.urls.some((u) => u.includes("EXO/2")));
  await nav(p, "#GEN.1");
  check("the error clears when a good chapter loads", p.q("#error").hidden && p.q("#title").textContent === "Kejadian 1");

  const slow = open({ delay: { "data/v1/text/GEN/2.json": 120 } });
  await until(() => slow.q("#text p"));
  await nav(slow, "#GEN.2"); await nav(slow, "#GEN.3"); await wait(200);
  check("a slow answer for a page already left is ignored", slow.q("#title").textContent === "Kejadian 3");

  const missing = open({ hash: "#GEN.1" });
  fs.renameSync(path.join(root, "data/v1/text/GEN/2.json"), path.join(root, "data/v1/text/GEN/2.off"));
  await until(() => missing.q("#text p")); await nav(missing, "#GEN.2");
  fs.renameSync(path.join(root, "data/v1/text/GEN/2.off"), path.join(root, "data/v1/text/GEN/2.json"));
  check("a failed download shows an error, not a blank page", !missing.q("#error").hidden && missing.q("#error").textContent.startsWith("Gagal memuat"));

  const scroll = [];
  const v = open({ hash: "#GEN.1.3", scroll });
  await until(() => v.q("#text p"));
  check("#GEN.1.3 scrolls to verse 3", scroll.join() === "v3");

  fs.renameSync(path.join(root, "data/v1/manifest.json"), path.join(root, "data/v1/manifest.off"));
  const nodata = open();
  await until(() => !nodata.q("#error").hidden);
  fs.renameSync(path.join(root, "data/v1/manifest.off"), path.join(root, "data/v1/manifest.json"));
  check("without data the page explains what to run", /export_json\.py/.test(nodata.q("#error").textContent) && nodata.q("#title").textContent === "Data tidak ditemukan");

  // ---- the files themselves ----
  check("index.html: lang id, viewport, a CSP without inline script or style, every select has a label, one h1",
    /<html lang="id">/.test(html) && /name="viewport"/.test(html) && /Content-Security-Policy[^>]*script-src 'self'; style-src 'self'/.test(html)
    && !/<style|\son\w+=|style=/.test(html) && /for="book"/.test(html) && /for="chapter"/.test(html) && (html.match(/<h1/g) || []).length === 1);
  check("app.js never builds HTML from data", !/innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(/.test(js));

  // ---- colour contrast (WCAG): text 7:1 (AAA), controls and footer 4.5:1, borders and focus 3:1 ----
  const lum = (hex) => { const n = parseInt(hex.slice(1), 16); return 0.2126 * ch(n >> 16) + 0.7152 * ch((n >> 8) & 255) + 0.0722 * ch(n & 255); };
  const ch = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
  const vars = (block) => Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1], m[2]]));
  const themes = { light: vars(css.match(/:root\s*{([^}]*)}/)[1]), dark: vars(css.match(/prefers-color-scheme:\s*dark\)\s*{\s*:root\s*{([^}]*)}/)[1]) };
  const pairs = [["fg", "bg", 7], ["fg", "panel", 7], ["muted", "bg", 7], ["muted", "panel", 4.5], ["link", "bg", 7], ["link", "panel", 4.5],
                 ["border", "bg", 3], ["border", "panel", 3], ["focus", "bg", 3], ["focus", "panel", 3]];
  for (const [name, t] of Object.entries(themes)) {
    const rows = pairs.map(([a, b, min]) => ({ a, b, min, r: ratio(t[a], t[b]) }));
    console.log("    " + name + ": " + rows.map((x) => `${x.a}/${x.b} ${x.r.toFixed(1)}`).join(", "));
    check(`contrast (${name}): every pair meets its minimum`, rows.every((x) => x.r >= x.min));
  }
  check("css: text in rem, line-height at least 1.5, paragraph gap at least 1.5 lines, measure at most 80 characters, no justified text",
    /font:\s*1\.125rem\/var\(--lh\)/.test(css) && +css.match(/--lh:\s*([\d.]+)/)[1] >= 1.5 && /margin:\s*0 0 calc\(var\(--lh\) \* 1\.5em\)/.test(css)
    && /max-width:\s*34rem/.test(css) && !/text-align:\s*justify/.test(css));
  check("css: controls are at least 44 px tall and focus is visible", /min-height:\s*2\.75rem/.test(css) && /:focus-visible[^}]*outline:\s*3px solid/.test(css));

  fs.rmSync(root, { recursive: true, force: true });
  console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
  process.exit(results.every(Boolean) ? 0 : 1);
})();
