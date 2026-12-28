/* Vox Veritatis: the license and sources page. Everything shown comes from manifest.json of the data in use,
   so it always matches the data. Text is inserted as text, never as HTML. */
(async () => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  try {
    const m = await window.VoxData.json("manifest.json", true);
    $("license").textContent = m.license;
    $("sources").replaceChildren(...m.attribution.map((line) => {
      const li = document.createElement("li");
      li.textContent = line;
      return li;
    }));
    $("data").textContent = `Dimuat dari ${window.VoxData.base.href}. Versi data ${m.build}, ${m.counts.verses} ayat (${m.scope}).`;
    $("info").hidden = false;
  } catch (e) {
    console.error(e);
    $("error").textContent = "Data tidak dapat dimuat, jadi lisensi tidak dapat ditampilkan. Periksa koneksi, lalu muat ulang halaman.";
    $("error").hidden = false;
  }
})();
