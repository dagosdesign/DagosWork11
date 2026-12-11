const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const durumBilgi = {magazalar: []};
let urunler = [];
const secili = new Set();

async function api(yol, govde, yontem) {
  const r = await fetch(yol, {
    method: yontem || (govde ? "POST" : "GET"),
    headers: govde ? {"Content-Type": "application/json"} : {},
    body: govde ? JSON.stringify(govde) : undefined,
  });
  const v = await r.json().catch(() => ({}));
  if (r.status === 401) { location.href = "/giris"; throw new Error("Oturum kapandı"); }
  if (!r.ok) throw new Error(v.hata || `Hata ${r.status}`);
  return v;
}

/* ------------------------------------------------ onay kutusu (tarayici penceresi yerine) */
function onayla(mesaj, evet = "Evet", tehlike = false) {
  return new Promise(cozum => {
    const arka = document.createElement("div");
    arka.className = "onay-arka";
    arka.innerHTML = `<div class="onay-kutu" role="dialog" aria-modal="true">
      <p>${esc(mesaj)}</p>
      <div class="onay-alt">
        <button class="ikincil" data-c="0">Vazgeç</button>
        <button class="${tehlike ? "tehlike-dolu" : ""}" data-c="1">${esc(evet)}</button>
      </div></div>`;
    const bitir = c => { arka.remove(); document.removeEventListener("keydown", tus); cozum(c); };
    const tus = e => { if (e.key === "Escape") bitir(false); if (e.key === "Enter") bitir(true); };
    arka.addEventListener("click", e => {
      if (e.target === arka) bitir(false);
      if (e.target.dataset.c) bitir(e.target.dataset.c === "1");
    });
    document.addEventListener("keydown", tus);
    document.body.appendChild(arka);
    arka.querySelector('[data-c="1"]').focus();
  });
}

let bildirimZaman;
function bildir(mesaj, hata) {
  const b = $("#bildirim");
  b.textContent = mesaj; b.className = "bildirim goster" + (hata ? " hata" : "");
  clearTimeout(bildirimZaman);
  bildirimZaman = setTimeout(() => b.className = "bildirim", hata ? 6000 : 2600);
}

/* ------------------------------------------------ yönlendirme */
function git() {
  const [sayfa, sorgu] = (location.hash.slice(1) || "yukle").split("?");
  document.querySelectorAll(".sayfa").forEach(s => s.classList.toggle("gizli", s.id !== "s-" + sayfa));
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("aktif", a.dataset.sayfa === sayfa));
  if (sayfa === "instagram" && durumBilgi.magazalar.length) igYukle();
  if (sorgu) {
    const p = new URLSearchParams(sorgu);
    if (p.get("baglandi")) bildir(`${p.get("baglandi")} Etsy'ye bağlandı.`);
    if (p.get("hata")) bildir(p.get("hata"), true);
    history.replaceState(null, "", "#" + sayfa);
  }
}
window.addEventListener("hashchange", git);

/* ------------------------------------------------ durum */
async function durumYukle() {
  Object.assign(durumBilgi, await api("/api/durum"));
  const sec = $("#magazaSec"), onceki = sec.value || localStorage.getItem("magaza") || "";
  sec.innerHTML = durumBilgi.magazalar.length
    ? durumBilgi.magazalar.map(m => `<option value="${esc(m.ad)}">${esc(m.ad)}${m.bagli ? "" : " (bağlı değil)"}</option>`).join("")
    : `<option value="">Önce mağaza ekle</option>`;
  if (durumBilgi.magazalar.some(m => m.ad === onceki)) sec.value = onceki;
  const ig = $("#igMagaza"), igOnceki = ig.value || localStorage.getItem("igMagaza") || onceki;
  ig.innerHTML = sec.innerHTML;
  if (durumBilgi.magazalar.some(m => m.ad === igOnceki)) ig.value = igOnceki;

  $("#yanDurum").innerHTML =
    durumBilgi.magazalar.map(m => `<div class="satir"><span class="nokta ${m.bagli ? "ok" : ""}"></span>${esc(m.ad)}</div>`).join("") +
    (durumBilgi.openai_var ? `<div class="satir"><span class="nokta ok"></span>OpenAI</div>` : "");

  $("#callbackAdres").textContent = durumBilgi.callback || "";
  $("#openaiDurum").textContent = durumBilgi.openai_var ? `· kayıtlı (${durumBilgi.openai_anahtar})` : "· girilmemiş";
  $("#ayarForm").openai_model.value = durumBilgi.openai_model || "gpt-4o";
  magazalariCiz();
}

/* ------------------------------------------------ mağazalar */
function magazalariCiz() {
  const l = $("#magazaListe");
  if (!durumBilgi.magazalar.length) {
    l.innerHTML = `<div class="bos" style="grid-column:1/-1;margin:0"><div class="bos-isaret">◇</div><p>Henüz mağaza yok. <b>+ Mağaza ekle</b> ile başla.</p></div>`;
    return;
  }
  l.innerHTML = durumBilgi.magazalar.map(m => `
    <div class="kart magaza">
      <div class="m-ust">
        <div><div class="m-ad">${esc(m.ad)}</div><div class="m-shop">${m.shop_adi ? "Etsy: " + esc(m.shop_adi) : "Etsy hesabı bağlanmadı"}</div></div>
        <span class="rozet ${m.bagli ? "ok" : "kotu"}">${m.bagli ? "Bağlı" : "Bağlı değil"}</span>
      </div>
      <dl>
        <dt>Fiyat</dt><dd>$${Number(m.fiyat).toFixed(2)}</dd>
        <dt>Adet</dt><dd>${m.adet}</dd>
        <dt>Kategori</dt><dd>${esc(m.kategori)}</dd>
        <dt>Instagram</dt><dd>${m.instagram ? "@" + esc(m.instagram) : "—"}</dd>
        <dt>Kapanış görseli</dt><dd>${{"3dgs": "3Dgs", "hudarus": "Hudarus"}[m.kapanis] || "Yok"}</dd>
        <dt>Ana görsel etiketi</dt><dd>${{"3dgs": "Teknik kart (lacivert-mercan)", "hudarus": "Köşe hapları (turuncu)"}[m.etiket] || "Yok"}</dd>
        <dt>Keystring</dt><dd>${esc(m.keystring)}</dd>
      </dl>
      <div class="m-alt">
        <a href="/baglan/${encodeURIComponent(m.ad)}"><button class="${m.bagli ? "ikincil" : ""} kucuk">${m.bagli ? "Yeniden bağla" : "Etsy'ye bağla"}</button></a>
        <button class="ikincil kucuk" data-duzenle="${esc(m.ad)}">Düzenle</button>
        <button class="tehlike kucuk" data-sil="${esc(m.ad)}">Sil</button>
      </div>
    </div>`).join("");
}

function magazaFormAc(m) {
  const f = $("#magazaForm");
  f.reset();
  f.classList.remove("gizli");
  $("#magazaFormBaslik").textContent = m ? `${m.ad} · düzenle` : "Yeni mağaza";
  f.ad.readOnly = !!m;
  if (m) {
    f.ad.value = m.ad; f.kategori.value = m.kategori; f.fiyat.value = m.fiyat; f.adet.value = m.adet;
    f.otomatik_yenile.checked = m.otomatik_yenile; f.aciklama.value = m.aciklama; f.etiket.value = m.etiket || ""; f.kapanis.value = m.kapanis || ""; f.instagram.value = m.instagram || ""; f.hashtag.value = m.hashtag || "";
  }
  f.keystring.placeholder = f.shared_secret.placeholder = m ? "Değiştirmeyeceksen boş bırak" : "";
  aciklamaSay();
  f.scrollIntoView({behavior: "smooth", block: "start"});
}
function aciklamaSay() {
  const n = $("#magazaForm").aciklama.value.length;
  $("#aciklamaSayac").textContent = `${n} / 5000`;
}
$("#magazaForm").aciklama.addEventListener("input", aciklamaSay);
$("#yeniMagazaBtn").onclick = () => magazaFormAc(null);
$("#magazaIptal").onclick = () => $("#magazaForm").classList.add("gizli");
$("#magazaListe").onclick = async e => {
  const d = e.target.dataset;
  if (d.duzenle) magazaFormAc(durumBilgi.magazalar.find(m => m.ad === d.duzenle));
  if (d.sil && await onayla(`${d.sil} siteden silinsin mi? (Etsy'deki ürünlere dokunulmaz)`, "Sil", true)) {
    await api("/api/magaza/" + encodeURIComponent(d.sil), null, "DELETE");
    bildir("Mağaza silindi."); durumYukle();
  }
};
$("#magazaForm").onsubmit = async e => {
  e.preventDefault();
  const f = e.target;
  try {
    await api("/api/magaza", {
      ad: f.ad.value, kategori: f.kategori.value, keystring: f.keystring.value, shared_secret: f.shared_secret.value,
      fiyat: f.fiyat.value, adet: f.adet.value, otomatik_yenile: f.otomatik_yenile.checked, aciklama: f.aciklama.value, etiket: f.etiket.value, kapanis: f.kapanis.value, instagram: f.instagram.value, hashtag: f.hashtag.value,
    });
    f.classList.add("gizli");
    bildir("Kaydedildi. Şimdi 'Etsy'ye bağla'ya bas.");
    durumYukle();
  } catch (err) { bildir(err.message, true); }
};

/* ------------------------------------------------ ayarlar */
$("#ayarForm").onsubmit = async e => {
  e.preventDefault();
  try {
    await api("/api/ayarlar", {openai_api_key: e.target.openai_api_key.value, openai_model: e.target.openai_model.value});
    e.target.openai_api_key.value = "";
    bildir("Ayarlar kaydedildi."); durumYukle();
  } catch (err) { bildir(err.message, true); }
};

/* ------------------------------------------------ ürünler */
let filtre = "bekleyen";
$("#magazaSec").onchange = e => { localStorage.setItem("magaza", e.target.value); urunleriCiz(); };
const seciliEtiket = () => (durumBilgi.magazalar.find(m => m.ad === $("#magazaSec").value) || {}).etiket || "";

async function urunleriYukle() {
  const r = await api("/api/urunler");
  urunler = r.urunler;
  for (const id of [...secili]) if (!urunler.some(u => u.id === id && u.durum !== "tamam")) secili.delete(id);
  urunleriCiz();
}

/* --- klasör okuma (sürükle-bırak ve klasör seç) --- */
const UZANTI = /\.(jpe?g|png|gif)$/i, GORSEL = /\.(jpe?g|png|gif)$/i;
function girisDosyalari(entry, yol) {
  return new Promise(res => {
    if (entry.isFile) entry.file(f => res([{f, yol: yol + f.name}]), () => res([]));
    else if (entry.isDirectory) {
      const okuyucu = entry.createReader(), hepsi = [];
      const oku = () => okuyucu.readEntries(async parti => {
        if (!parti.length) {
          const alt = await Promise.all(hepsi.map(e => girisDosyalari(e, yol + entry.name + "/")));
          res(alt.flat());
        } else { hepsi.push(...parti); oku(); }
      }, () => res([]));
      oku();
    } else res([]);
  });
}
function grupla(liste) {
  const gruplar = new Map();
  for (const {f, yol} of liste) {
    if (!UZANTI.test(f.name)) continue;
    const parca = yol.split("/"); parca.pop();
    const anahtar = parca.join("/") || "(tek dosyalar)";
    if (!gruplar.has(anahtar)) gruplar.set(anahtar, {ad: parca[parca.length - 1] || f.name.replace(/\.[^.]+$/, ""), dosyalar: []});
    gruplar.get(anahtar).dosyalar.push(f);
  }
  return [...gruplar.values()].filter(g => g.dosyalar.some(f => GORSEL.test(f.name)));
}
async function gruplariGonder(gruplar) {
  if (!gruplar.length) return bildir("Bu klasörlerde görsel içeren ürün bulunamadı.", true);
  $("#aktarim").classList.remove("gizli");
  let tamam = 0;
  for (const [i, g] of gruplar.entries()) {
    $("#aktarimMetin").textContent = `Siteye yükleniyor ${i + 1}/${gruplar.length}: ${g.ad}`;
    $("#aktarimCubuk").style.width = `${(i / gruplar.length) * 100}%`;
    const fd = new FormData();
    fd.append("ad", g.ad);
    g.dosyalar.forEach(f => fd.append("dosya", f, f.name));
    try {
      const r = await fetch("/api/urun-ekle", {method: "POST", body: fd});
      const v = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(v.hata || `Hata ${r.status}`);
      if (v.durum !== "tamam") secili.add(v.id);
      tamam++;
    } catch (err) { bildir(`${g.ad}: ${err.message}`, true); }
  }
  $("#aktarimCubuk").style.width = "100%";
  $("#aktarimMetin").textContent = `${tamam} ürün siteye eklendi.`;
  setTimeout(() => $("#aktarim").classList.add("gizli"), 2500);
  filtre = "bekleyen"; sekmeGuncelle();
  await urunleriYukle();
}
const birak = $("#birak");
["dragenter", "dragover"].forEach(t => birak.addEventListener(t, e => { e.preventDefault(); birak.classList.add("ustunde"); }));
["dragleave", "drop"].forEach(t => birak.addEventListener(t, () => birak.classList.remove("ustunde")));
birak.addEventListener("drop", async e => {
  e.preventDefault();
  const girisler = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  const liste = (await Promise.all(girisler.map(g => girisDosyalari(g, "")))).flat();
  gruplariGonder(grupla(liste));
});
$("#klasorSecBtn").onclick = () => $("#klasorInput").click();
$("#klasorInput").onchange = e => {
  const liste = [...e.target.files].map(f => ({f, yol: f.webkitRelativePath || f.name}));
  e.target.value = "";
  gruplariGonder(grupla(liste));
};

/* --- liste --- */
function sekmeGuncelle() {
  document.querySelectorAll(".sekme").forEach(b => b.classList.toggle("aktif", b.dataset.filtre === filtre));
}
document.querySelectorAll(".sekme").forEach(b => b.onclick = () => { filtre = b.dataset.filtre; sekmeGuncelle(); urunleriCiz(); });
const gorunen = () => urunler.filter(u => filtre === "yuklenen" ? u.durum === "tamam" : u.durum !== "tamam");
function urunGorselNotu(u) {
  const m = durumBilgi.magazalar.find(x => x.ad === $("#magazaSec").value) || {};
  const sinir = m.kapanis ? 9 : 10;
  let t = `${u.gorsel_sayisi} görsel`;
  if (u.gorsel_sayisi > sinir) t += ` · ilk ${sinir}'u yüklenir`;
  if (m.kapanis) t += " · sona kapanış görseli eklenir";
  return t;
}
const gorselUrl = (u, ad) => `/api/gorsel/${u.id}/${encodeURIComponent(ad)}`;

function urunKarti(u) {
  const bl = u.baslik.length, tn = u.etiketler.length;
  const rozet = [];
  if (u.durum === "tamam") rozet.push(`<span class="rozet ok">Etsy'de draft</span>`);
  else if (u.durum === "yukleniyor") rozet.push(`<span class="rozet isle">Yarıda kaldı</span>`);
  rozet.push(`<span class="rozet ${u.gorsel_sayisi ? "ok" : "kotu"}">${u.gorsel_sayisi} görsel${u.gorsel_sayisi > 10 ? " (ilk 10)" : ""}</span>`);
  rozet.push(u.baslik && u.etiketler.length >= 5 ? `<span class="rozet ok">Başlık + etiket hazır</span>` : `<span class="rozet kotu">Başlık/etiket bekleniyor</span>`);
  const ana = u.gorseller[0];
  const kilitli = u.durum === "tamam";
  const stil = seciliEtiket();
  const anaSrc = ana ? (stil && !kilitli ? `/api/etiket-onizleme/${u.id}/${stil}?v=${encodeURIComponent(ana)}` : gorselUrl(u, ana)) : "";
  return `
  <article class="urun ${secili.has(u.id) ? "secili" : ""} ${kilitli ? "tamam" : ""}" data-id="${u.id}">
    <label class="sec tik">${kilitli ? "" : `<input type="checkbox" class="secim" ${secili.has(u.id) ? "checked" : ""}>`}</label>
    <div class="medya">
      ${ana ? `<img class="gorsel-ana" loading="lazy" src="${anaSrc}">` : `<div class="gorsel-ana"></div>`}
      ${stil && !kilitli && ana ? `<div class="etiket-not">${u.numarali ? `${u.numarali} numaralı görsel etiketli gider` : "Numaralı görsel yok, etiket basılmaz"}</div>` : ""}
      <div class="seri">${u.gorseller.slice(0, 6).map((g, i) =>
        `<img loading="lazy" class="${i === 0 ? "on" : ""}" data-g="1" data-tam="${i === 0 ? anaSrc : gorselUrl(u, g)}" src="${gorselUrl(u, g)}">`).join("")}</div>
    </div>
    <div class="govde">
      <div class="ust">
        <div><div class="urun-ad">${esc(u.ad)}</div><div class="urun-yol">${urunGorselNotu(u)}</div></div>
        <div class="rozetler">${rozet.join("")}</div>
      </div>
      <label class="alan"><span>Başlık <em class="sayac ${bl > 140 ? "asim" : ""}" data-s="baslik">${bl} / 140</em></span>
        <textarea rows="2" class="f-baslik" placeholder="Etsy başlığı (en fazla 140 karakter)">${esc(u.baslik)}</textarea></label>
      <div class="satir2">
        <label class="alan"><span>Etiketler (virgülle) <em class="sayac ${tn > 13 ? "asim" : ""}" data-s="etiket">${tn} / 13</em></span>
          <textarea rows="3" class="f-etiket" placeholder="İsteğe bağlı, virgülle ayır (en fazla 13)">${esc(u.etiketler.join(", "))}</textarea></label>
        <label class="alan"><span>Fiyat $</span><input class="f-fiyat" type="number" step="0.01" value="${u.fiyat}" ${kilitli ? "readonly" : ""}></label>
        <label class="alan"><span>Adet</span><input class="f-adet" type="number" value="${u.adet}" ${kilitli ? "readonly" : ""}></label>
      </div>
      <div class="etiketler">${u.etiketler.map(t => `<span class="etiket ${t.length > 20 ? "uzun" : ""}">${esc(t)}<i>${t.length}</i></span>`).join("")}</div>
      ${u.sorunlar.length ? `<div class="sorunlar">${u.sorunlar.map(esc).join(" · ")}</div>` : ""}
      <div class="alt">
        <div class="durum" data-durum>${kilitli ? `Listing #${u.listing_id}` : ""}</div>
        <div class="dugmeler">
          ${u.duzenle ? `<a href="${esc(u.duzenle)}" target="_blank" rel="noopener"><button class="ikincil kucuk">Etsy'de aç</button></a>` : ""}
          ${kilitli ? `<button class="kucuk" data-guncelle>Etsy'de güncelle</button>` : ""}
          ${kilitli || !durumBilgi.openai_var ? "" : `<button class="ikincil kucuk" data-metin>${u.baslik ? "Metni yeniden yaz" : "Metin üret"}</button>`}
          <button class="tehlike kucuk" data-sil>Sil</button>
        </div>
      </div>
    </div>
  </article>`;
}

function urunleriCiz() {
  const liste = gorunen();
  $("#bos").classList.toggle("gizli", urunler.length > 0);
  $("#ozetBar").classList.toggle("gizli", urunler.length === 0);
  $("#urunler").innerHTML = liste.length ? liste.map(urunKarti).join("")
    : (urunler.length ? `<div class="bos"><p>${filtre === "yuklenen" ? "Henüz yüklenmiş ürün yok." : "Bekleyen ürün yok."}</p></div>` : "");
  ozetGuncelle();
}
function ozetGuncelle() {
  const bekleyen = urunler.filter(u => u.durum !== "tamam").length, yuklu = urunler.length - bekleyen;
  $("#ozetMetin").innerHTML = `<b>${bekleyen}</b> bekleyen · <b>${secili.size}</b> seçili · ${yuklu} yüklenmiş`;
  const g = gorunen().filter(u => u.durum !== "tamam");
  $("#hepsiSec").checked = g.length > 0 && g.every(u => secili.has(u.id));
  $("#hepsiSec").disabled = !g.length;
  $("#yukleBtn").textContent = secili.size ? `Seçilenleri yükle (${secili.size})` : "Seçilenleri yükle";
  $("#yukleBtn").disabled = !secili.size;
  $("#temizleBtn").classList.toggle("gizli", !yuklu);
  $("#eksikMetinBtn").classList.toggle("gizli", !durumBilgi.openai_var);
}
function urunDegistir(yeni) {
  const i = urunler.findIndex(u => u.id === yeni.id);
  if (i < 0) return;
  urunler[i] = {...urunler[i], ...yeni};
  const el = document.querySelector(`.urun[data-id="${yeni.id}"]`);
  if (el) el.outerHTML = urunKarti(urunler[i]);
}

$("#hepsiSec").onchange = e => {
  gorunen().filter(u => u.durum !== "tamam").forEach(u => e.target.checked ? secili.add(u.id) : secili.delete(u.id));
  urunleriCiz();
};
$("#temizleBtn").onclick = async () => {
  if (!await onayla("Etsy'ye yüklenmiş ürünlerin dosyaları siteden silinsin mi? (Etsy'deki listing'lere dokunulmaz)", "Temizle", true)) return;
  const r = await api("/api/yuklenenleri-temizle", {});
  bildir(`${r.silinen} ürün siteden temizlendi.`);
  urunleriYukle();
};

const kartId = el => el.closest(".urun")?.dataset.id;
$("#urunler").addEventListener("change", e => {
  const id = kartId(e.target); if (!id) return;
  if (e.target.classList.contains("secim")) {
    e.target.checked ? secili.add(id) : secili.delete(id);
    e.target.closest(".urun").classList.toggle("secili", e.target.checked);
    ozetGuncelle();
  } else if (e.target.matches(".f-baslik,.f-etiket,.f-fiyat,.f-adet")) {
    urunKaydet(e.target.closest(".urun"));
  }
});
$("#urunler").addEventListener("input", e => {
  const kart = e.target.closest(".urun"); if (!kart) return;
  if (e.target.classList.contains("f-baslik")) {
    const n = e.target.value.length, s = kart.querySelector('[data-s="baslik"]');
    s.textContent = `${n} / 140`; s.classList.toggle("asim", n > 140);
  }
  if (e.target.classList.contains("f-etiket")) {
    const n = etiketAyir(e.target.value).length, s = kart.querySelector('[data-s="etiket"]');
    s.textContent = `${n} / 13`; s.classList.toggle("asim", n > 13);
  }
});
$("#urunler").addEventListener("click", async e => {
  const id = kartId(e.target);
  if (e.target.dataset.g) {
    const kart = e.target.closest(".urun");
    kart.querySelector(".gorsel-ana").src = e.target.dataset.tam || e.target.src;
    kart.querySelectorAll(".seri img").forEach(i => i.classList.toggle("on", i === e.target));
  }
  if (e.target.hasAttribute("data-metin")) metinUret(id, e.target);
  if (e.target.hasAttribute("data-guncelle")) {
    const b = e.target; b.disabled = true; b.textContent = "Güncelleniyor…";
    try {
      await urunKaydet(b.closest(".urun"));
      const r = await api("/api/etsy-guncelle", {id, magaza: $("#magazaSec").value});
      urunDegistir(r); bildir(`Etsy'de güncellendi (${r.magaza}).`);
    } catch (err) { bildir(err.message, true); b.disabled = false; b.textContent = "Etsy'de güncelle"; }
  }
  if (e.target.hasAttribute("data-sil")) {
    const u = urunler.find(x => x.id === id);
    if (!await onayla(`"${u.ad}" siteden silinsin mi?${u.durum === "tamam" ? " (Etsy'deki listing'e dokunulmaz)" : ""}`, "Sil", true)) return;
    await api("/api/urun/" + id, null, "DELETE");
    secili.delete(id);
    urunleriYukle();
  }
});

const etiketAyir = s => s.split(",").map(t => t.trim()).filter(Boolean);
async function urunKaydet(kart) {
  try {
    const r = await api("/api/urun-kaydet", {
      id: kart.dataset.id, baslik: kart.querySelector(".f-baslik").value, etiketler: etiketAyir(kart.querySelector(".f-etiket").value),
      fiyat: kart.querySelector(".f-fiyat").value, adet: kart.querySelector(".f-adet").value,
    });
    urunDegistir(r);
    bildir("Kaydedildi.");
  } catch (err) { bildir(err.message, true); }
}
async function metinUret(id, btn) {
  if (btn) { btn.disabled = true; btn.textContent = "Yazılıyor…"; }
  try {
    urunDegistir(await api("/api/metin-uret", {id, magaza: $("#magazaSec").value}));
    return true;
  } catch (err) {
    bildir(err.message, true);
    if (btn) { btn.disabled = false; btn.textContent = "Metin üret"; }
    return false;
  }
}
$("#eksikMetinBtn").onclick = async e => {
  const eksik = urunler.filter(u => !u.baslik && u.durum !== "tamam");
  if (!eksik.length) return bildir("Tüm ürünlerin metni hazır.");
  e.target.disabled = true;
  for (let i = 0; i < eksik.length; i++) {
    e.target.textContent = `Yazılıyor ${i + 1}/${eksik.length}…`;
    if (!await metinUret(eksik[i].id)) break;
  }
  e.target.disabled = false; e.target.textContent = "Eksik metinleri üret";
};

/* ------------------------------------------------ yükleme */
$("#yukleBtn").onclick = async () => {
  const magaza = $("#magazaSec").value;
  const m = durumBilgi.magazalar.find(x => x.ad === magaza);
  if (!m) return bildir("Önce Mağazalar sayfasından bir mağaza ekle.", true);
  if (!m.bagli) return bildir(`${magaza} henüz Etsy'ye bağlı değil.`, true);
  const idler = urunler.filter(u => secili.has(u.id) && u.durum !== "tamam").map(u => u.id);
  const eksik = urunler.filter(u => idler.includes(u.id) && (!u.baslik || u.etiketler.length < 5));
  if (eksik.length) return bildir(`Önce başlık ve etiket yazılmalı: ${eksik.map(u => u.ad).join(", ")}`, true);
  if (!await onayla(`${idler.length} ürün ${magaza} mağazasında DRAFT olarak açılacak. Sadece görseller yüklenir, dosya yüklenmez.`, "Draft olarak aç")) return;
  try {
    const {is_id} = await api("/api/yukle", {magaza, idler});
    isIzle(is_id, idler.length);
  } catch (err) { bildir(err.message, true); }
};

function isIzle(id, toplam) {
  $("#isPanel").classList.remove("gizli");
  $("#isBaslik").textContent = "Etsy'ye yükleniyor";
  $("#yukleBtn").disabled = true;
  const t = setInterval(async () => {
    let j;
    try { j = await api("/api/is/" + id); } catch { return; }
    const biten = Object.values(j.urunler).filter(u => u.durum === "tamam" || u.durum === "hata").length;
    $("#isSayac").textContent = `${biten} / ${toplam}`;
    $("#isCubuk").style.width = `${(biten / toplam) * 100}%`;
    $("#isLog").textContent = j.log.join("\n");
    $("#isLog").scrollTop = 1e9;
    for (const [uid, u] of Object.entries(j.urunler)) {
      const el = document.querySelector(`.urun[data-id="${uid}"] [data-durum]`);
      if (el && u.durum !== "tamam") { el.textContent = u.durum === "hata" ? "Hata: " + u.mesaj : u.mesaj; el.style.color = u.durum === "hata" ? "var(--kirmizi)" : ""; }
    }
    if (j.durum === "bitti") {
      clearInterval(t);
      $("#isBaslik").textContent = j.ozet.hata ? "Bitti, hatalar var" : "Tamamlandı";
      bildir(`${j.ozet.tamam} ürün draft olarak açıldı${j.ozet.hata ? `, ${j.ozet.hata} hata` : ""}.`, !!j.ozet.hata);
      Object.entries(j.urunler).forEach(([uid, u]) => { if (u.durum === "tamam") secili.delete(uid); });
      const hatali = Object.entries(j.urunler).filter(([, u]) => u.durum === "hata");
      await urunleriYukle();
      for (const [uid, u] of hatali) {
        const el = document.querySelector(`.urun[data-id="${uid}"] [data-durum]`);
        if (el) { el.textContent = "Hata: " + u.mesaj; el.style.color = "var(--kirmizi)"; }
      }
    }
  }, 1000);
}
$("#isKapat").onclick = () => $("#isPanel").classList.add("gizli");

/* ------------------------------------------------ instagram */
let igGonderiler = [], igFiltre = "bekleyen";
$("#igMagaza").onchange = e => { localStorage.setItem("igMagaza", e.target.value); igYukle(); };
document.querySelectorAll("[data-igfiltre]").forEach(b => b.onclick = () => {
  igFiltre = b.dataset.igfiltre;
  document.querySelectorAll("[data-igfiltre]").forEach(x => x.classList.toggle("aktif", x === b));
  igCiz();
});
async function igYukle() {
  const magaza = $("#igMagaza").value; if (!magaza) return;
  try {
    const r = await api("/api/instagram?magaza=" + encodeURIComponent(magaza));
    igGonderiler = r.gonderiler;
    $("#igBilgi").innerHTML = r.instagram
      ? `Hesap: <b>@${esc(r.instagram)}</b>`
      : `Instagram kullanıcı adı girilmemiş. <a href="#magazalar">Mağazalar</a> sayfasından ekleyebilirsin.`;
    igCiz();
  } catch (err) { bildir(err.message, true); }
}
function igTarih(t) { return esc((t || "").slice(0, 16).replace("T", " ")); }
function igDurumRozet(d) {
  if (d.paylasildi) return `<span class="rozet ok">Paylaşıldı · ${igTarih(d.paylasildi)}</span>`;
  if (d.hazir) return `<span class="rozet isle">Paylaşım sırasında</span>`;
  return `<span class="rozet">Taslak</span>`;
}
function igDurumDugme(tur, d) {
  if (d.paylasildi) return `<button class="ikincil kucuk" data-igdurum="${tur}" data-alan="paylasildi" data-deger="0">Paylaşılmadı yap</button>`;
  if (d.hazir) return `<button class="ikincil kucuk" data-igdurum="${tur}" data-alan="hazir" data-deger="0">Sıradan çıkar</button>
    <button class="ikincil kucuk" data-igdurum="${tur}" data-alan="paylasildi" data-deger="1">Elle paylaştım</button>`;
  return `<button class="kucuk" data-igdurum="${tur}" data-alan="hazir" data-deger="1">Paylaşım sırasına ekle</button>`;
}
function igKart(g) {
  const magaza = encodeURIComponent($("#igMagaza").value);
  const v = encodeURIComponent((g.gorseller[0] || "") + (g.baslik || ""));
  const kare = `/api/instagram/gorsel/${g.id}?magaza=${magaza}&v=${v}`;
  const dikey = `/api/instagram/hikaye/${g.id}?magaza=${magaza}&v=${v}`;
  const kAsim = g.karakter > 2200, hAsim = g.hashtag > 30;
  return `<article class="urun ig" data-id="${g.id}">
    <div></div>
    <div class="ig-medyalar">
      <figure><a href="${kare}" target="_blank"><img loading="lazy" class="ig-kare" src="${kare}"></a><figcaption>Gönderi · 1080×1080</figcaption></figure>
      <figure><a href="${dikey}" target="_blank"><img loading="lazy" class="ig-dikey" src="${dikey}"></a><figcaption>Hikâye · 1080×1920</figcaption></figure>
    </div>
    <div class="govde">
      <div class="ust">
        <div><div class="urun-ad">${esc(g.ad)}</div><div class="urun-yol">Etsy listing #${g.listing_id}</div></div>
      </div>
      <div class="ig-turler">
        <div class="ig-tur">
          <div class="ig-tur-ust"><b>Gönderi</b>${igDurumRozet(g.gonderi)}</div>
          <label class="alan"><span>Açıklama <em class="sayac ${kAsim || hAsim ? "asim" : ""}" data-igs>${g.karakter} / 2200 · ${g.hashtag} / 30 hashtag</em></span>
            <textarea rows="9" class="ig-metin">${esc(g.metin)}</textarea></label>
          <div class="dugmeler">${igDurumDugme("gonderi", g.gonderi)}
            <button class="ikincil kucuk" data-igkopyala>Metni kopyala</button>
            <a href="${kare}&indir=1"><button class="ikincil kucuk">Görseli indir</button></a>
            <button class="ikincil kucuk" data-igsifirla>Metni yeniden oluştur</button>
          </div>
        </div>
        <div class="ig-tur">
          <div class="ig-tur-ust"><b>Hikâye</b>${igDurumRozet(g.hikaye)}</div>
          <p class="ig-not">Dikey görsel otomatik hazırlanır: bulanık arka plan, ortada etiketli ürün, altta ürün adı ve “Link in bio”. Hikâyede açıklama ve link sticker'ı kullanılamaz.</p>
          <div class="dugmeler">${igDurumDugme("hikaye", g.hikaye)}
            <a href="${dikey}&indir=1"><button class="ikincil kucuk">Hikâye görselini indir</button></a>
          </div>
        </div>
      </div>
    </div>
  </article>`;
}
function igSirada(g) { return ["gonderi", "hikaye"].some(t => g[t] && g[t].hazir && !g[t].paylasildi); }
function igCiz() {
  const liste = igGonderiler.filter(g => igFiltre === "sirada" ? igSirada(g)
    : igFiltre === "paylasildi" ? (g.gonderi.paylasildi || g.hikaye.paylasildi) : !g.gonderi.paylasildi);
  const sg = igGonderiler.filter(g => g.gonderi.hazir && !g.gonderi.paylasildi).length;
  const sh = igGonderiler.filter(g => g.hikaye.hazir && !g.hikaye.paylasildi).length;
  $("#igKuyruk").innerHTML = sg + sh
    ? `<b>Paylaşım sırasında ${sg} gönderi, ${sh} hikâye var.</b> Paylaşmak için sohbette Claude'a <q>Instagram sırasını paylaş</q> yaz. Önce sana gösterip onay alır, sonra paylaşır.`
    : `Paylaşmak istediğin gönderi ya da hikâyeyi <b>Paylaşım sırasına ekle</b>. Sonra sohbette Claude'a <q>Instagram sırasını paylaş</q> yaz.`;
  $("#igKuyruk").classList.toggle("dolu", !!(sg + sh));
  const bosMetin = !igGonderiler.length ? "Bu mağazada Etsy'ye yüklenmiş ürün yok. Önce Ürün Yükle sayfasından draft aç."
    : igFiltre === "sirada" ? "Paylaşım sırasında bir şey yok." : igFiltre === "paylasildi" ? "Henüz paylaşılan gönderi yok." : "Paylaşılmayı bekleyen gönderi yok.";
  $("#igListe").innerHTML = liste.length ? liste.map(igKart).join("") : `<div class="bos"><div class="bos-isaret">◇</div><p>${bosMetin}</p></div>`;
}
function igGuncelle(r, id) {
  const i = igGonderiler.findIndex(g => g.id === id);
  if (i >= 0) igGonderiler[i] = {...igGonderiler[i], ...r};
  igCiz();
}
$("#igListe").addEventListener("input", e => {
  if (!e.target.classList.contains("ig-metin")) return;
  const t = e.target.value, h = (t.match(/#\w+/g) || []).length, s = e.target.closest(".urun").querySelector("[data-igs]");
  s.textContent = `${t.length} / 2200 · ${h} / 30 hashtag`; s.classList.toggle("asim", t.length > 2200 || h > 30);
});
$("#igListe").addEventListener("change", async e => {
  if (!e.target.classList.contains("ig-metin")) return;
  const id = e.target.closest(".urun").dataset.id;
  try { await api("/api/instagram/kaydet", {id, metin: e.target.value, magaza: $("#igMagaza").value}); bildir("Kaydedildi."); }
  catch (err) { bildir(err.message, true); }
});
$("#igListe").addEventListener("click", async e => {
  const kart = e.target.closest(".urun"); if (!kart) return;
  const id = kart.dataset.id, magaza = $("#igMagaza").value;
  if (e.target.hasAttribute("data-igkopyala")) {
    const t = kart.querySelector(".ig-metin");
    try { await navigator.clipboard.writeText(t.value); } catch { t.select(); document.execCommand("copy"); }
    bildir("Açıklama kopyalandı.");
  }
  if (e.target.hasAttribute("data-igsifirla")) {
    if (!await onayla("Açıklama ürünün başlığı ve etiketlerinden yeniden oluşturulsun mu? Yaptığın düzenlemeler silinir.", "Yeniden oluştur")) return;
    try { igGuncelle(await api("/api/instagram/sifirla", {id, magaza}), id); } catch (err) { bildir(err.message, true); }
  }
  const dg = e.target.closest("[data-igdurum]");
  if (dg) {
    const tur = dg.dataset.igdurum, alan = dg.dataset.alan, deger = dg.dataset.deger === "1";
    if (tur === "gonderi" && alan === "hazir" && deger) {  // son metni kaydet
      try { await api("/api/instagram/kaydet", {id, magaza, metin: kart.querySelector(".ig-metin").value}); } catch {}
    }
    try {
      const r = await api("/api/instagram/durum", {id, magaza, tur, [alan]: deger});
      igGuncelle(r, id);
      if (alan === "hazir") bildir(deger ? (tur === "gonderi" ? "Gönderi" : "Hikâye") + " paylaşım sırasına eklendi." : "Sıradan çıkarıldı.");
    } catch (err) { bildir(err.message, true); }
  }
});

/* ------------------------------------------------ başlat */
git();
durumYukle().then(() => { urunleriYukle(); if (location.hash.startsWith("#instagram")) igYukle(); }).catch(err => bildir(err.message, true));
