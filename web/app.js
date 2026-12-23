const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const durumBilgi = {magazalar: []};
let urunler = [];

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
  $("#windsorDurum").textContent = durumBilgi.windsor_var ? `· kayıtlı (${durumBilgi.windsor_anahtar})` : "· girilmemiş (otomatik paylaşım kapalı)";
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
        <dt>Pinterest</dt><dd>${m.pinterest ? esc(m.pinterest) : "—"}</dd>
        <dt>Cults3D</dt><dd>${m.cults_bagli ? esc(m.cults_kullanici) + " · " + esc(m.cults_kategori_adi || m.cults_kategori) + " · " + CULTS_GOR[m.cults_gorunurluk || "DEACTIVATED"] : (m.cults_kullanici ? "Kategori seçilmedi" : "—")}</dd>
        <dt>Kapanış görseli</dt><dd>${{"3dgs": "3Dgs", "hudarus": "Hudarus", "workshopco": "WorkshopCo"}[m.kapanis] || "Yok"}</dd>
        <dt>Ana görsel etiketi</dt><dd>${{"3dgs": "Teknik kart (lacivert-mercan)", "hudarus": "Köşe hapları (turuncu)", "maker": "Kemer · fildişi + altın (sadece ana görsel)"}[m.etiket] || "Yok"}</dd>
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
    f.cults_kullanici.value = m.cults_kullanici || "";
    f.cults_gorunurluk.value = m.cults_gorunurluk || "DEACTIVATED";
    f.cults_aciklama.value = m.cults_aciklama || "";
    f.pinterest.value = m.pinterest || "";
    f.modele_ozel_aciklama.checked = !!m.modele_ozel_aciklama;
  }
  f.cults_kategori.innerHTML = m && m.cults_kategori
    ? `<option value="${esc(m.cults_kategori)}">${esc(m.cults_kategori_adi || m.cults_kategori)}</option>` : `<option value="">Önce bağlan</option>`;
  f.cults_anahtar.placeholder = m && m.cults_anahtar ? `Kayıtlı (${m.cults_anahtar}) · değiştirmeyeceksen boş bırak` : "";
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
      cults_kullanici: f.cults_kullanici.value, cults_gorunurluk: f.cults_gorunurluk.value, cults_aciklama: f.cults_aciklama.value, pinterest: f.pinterest.value, modele_ozel_aciklama: f.modele_ozel_aciklama.checked, cults_anahtar: f.cults_anahtar.value, cults_kategori: f.cults_kategori.value,
      cults_kategori_adi: f.cults_kategori.value ? f.cults_kategori.selectedOptions[0].textContent.trim() : "",
    });
    f.classList.add("gizli");
    bildir("Kaydedildi. Şimdi 'Etsy'ye bağla'ya bas.");
    durumYukle();
  } catch (err) { bildir(err.message, true); }
};

$("#cultsTestBtn").onclick = async e => {
  const f = $("#magazaForm"), b = e.target, secili = f.cults_kategori.value;
  b.disabled = true; b.textContent = "Bağlanıyor…";
  try {
    const r = await api("/api/cults/test", {magaza: f.ad.value, cults_kullanici: f.cults_kullanici.value, cults_anahtar: f.cults_anahtar.value});
    const sec = id => String(id) === String(secili) ? " selected" : "";
    f.cults_kategori.innerHTML = `<option value="">Kategori seç</option>` + r.kategoriler.map(k =>
      (k.children && k.children.length)
        ? `<optgroup label="${esc(k.name)}"><option value="${esc(k.id)}"${sec(k.id)}>${esc(k.name)} (genel)</option>${k.children.map(c => `<option value="${esc(k.id + "|" + c.id)}"${sec(k.id + "|" + c.id)}>${esc(k.name)} › ${esc(c.name)}</option>`).join("")}</optgroup>`
        : `<option value="${esc(k.id)}"${sec(k.id)}>${esc(k.name)}</option>`).join("");
    bildir(`Cults3D bağlantısı tamam, ${r.kategoriler.length} kategori geldi. Kategoriyi seçip kaydet.`);
  } catch (err) { bildir(err.message, true); }
  b.disabled = false; b.textContent = "Bağlan ve kategorileri getir";
};

/* ------------------------------------------------ ayarlar */
$("#windsorTestBtn").onclick = async e => {
  const b = e.target; b.disabled = true; b.textContent = "Bağlanıyor…";
  try {
    const f = $("#ayarForm");
    if (f.windsor_api_key.value) { await api("/api/ayarlar", {windsor_api_key: f.windsor_api_key.value}); f.windsor_api_key.value = ""; durumYukle(); }
    const r = await api("/api/windsor/test", {});
    const ig = (r.hesaplar.instagram || []).join(", ") || "yok", pin = (r.hesaplar.pinterest_organic || []).join(", ") || "yok";
    bildir(`Windsor bağlantısı tamam · Instagram: ${ig} · Pinterest: ${pin}`);
  } catch (err) { bildir(err.message, true); }
  b.disabled = false; b.textContent = "Bağlantıyı test et";
};
$("#ayarForm").onsubmit = async e => {
  e.preventDefault();
  try {
    await api("/api/ayarlar", {openai_api_key: e.target.openai_api_key.value, openai_model: e.target.openai_model.value,
                               windsor_api_key: e.target.windsor_api_key.value});
    e.target.openai_api_key.value = ""; e.target.windsor_api_key.value = "";
    bildir("Ayarlar kaydedildi."); durumYukle();
  } catch (err) { bildir(err.message, true); }
};

/* ------------------------------------------------ ürünler */
$("#magazaSec").onchange = e => {
  localStorage.setItem("magaza", e.target.value); urunleriCiz();
  const idler = bekleyenler().map(u => u.id);
  if (idler.length) api("/api/hedefler", {idler, hedefler: seciliHedefler(), magaza: e.target.value}).catch(() => {});
};
const seciliEtiket = () => (durumBilgi.magazalar.find(m => m.ad === $("#magazaSec").value) || {}).etiket || "";

async function urunleriYukle() {
  const r = await api("/api/urunler");
  urunler = r.urunler;
  urunleriCiz();
}

/* --- klasör okuma (sürükle-bırak ve klasör seç) --- */
const UZANTI = /\.(jpe?g|png|gif|stl|3mf|zip|obj|step|stp)$/i, GORSEL = /\.(jpe?g|png|gif)$/i;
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
    const anahtar = parca.join("/") || ("tek:" + (GORSEL.test(f.name) ? f.name : "(dosyalar)"));
    if (!gruplar.has(anahtar)) gruplar.set(anahtar, {ad: parca[parca.length - 1] || f.name.replace(/\.[^.]+$/, ""), dosyalar: []});
    gruplar.get(anahtar).dosyalar.push(f);
  }
  for (const g of gruplar.values()) g.sadeceModel = !g.dosyalar.some(f => GORSEL.test(f.name));
  return [...gruplar.values()];
}
const adNormal = s => (s || "").toLocaleLowerCase("tr").replace(/[^a-z0-9ğüşöçı]+/g, "");
async function gruplariGonder(gruplar) {
  // sadece model dosyasi olan klasor: ayni adli mevcut urune eklenir
  for (const g of gruplar.filter(x => x.sadeceModel)) {
    const hedef = urunler.find(u => adNormal(u.ad) === adNormal(g.ad));
    if (!hedef) { bildir(`"${g.ad}" klasöründe görsel yok ve aynı adlı ürün bulunamadı.`, true); continue; }
    await dosyaEkle(hedef.id, g.dosyalar);
  }
  gruplar = gruplar.filter(x => !x.sadeceModel);
  if (!gruplar.length) return;
  $("#aktarim").classList.remove("gizli");
  let tamam = 0;
  for (const [i, g] of gruplar.entries()) {
    $("#aktarimMetin").textContent = `Siteye yükleniyor ${i + 1}/${gruplar.length}: ${g.ad}`;
    $("#aktarimCubuk").style.width = `${(i / gruplar.length) * 100}%`;
    const fd = new FormData();
    fd.append("ad", g.ad);
    fd.append("hedefler", seciliHedefler().join(","));
    fd.append("magaza", $("#magazaSec").value);
    g.dosyalar.forEach(f => fd.append("dosya", f, f.name));
    const toplamMB = g.dosyalar.reduce((t, f) => t + f.size, 0) / 1048576;
    try {
      await new Promise((coz, red) => {
        const x = new XMLHttpRequest();
        x.open("POST", "/api/urun-ekle");
        x.upload.onprogress = e => {
          if (!e.lengthComputable) return;
          const oran = e.loaded / e.total;
          $("#aktarimCubuk").style.width = `${((i + oran) / gruplar.length) * 100}%`;
          $("#aktarimMetin").textContent = oran < 1
            ? `Siteye yükleniyor ${i + 1}/${gruplar.length}: ${g.ad} · %${Math.round(oran * 100)} (${(e.loaded / 1048576).toFixed(1)} / ${toplamMB.toFixed(1)} MB)`
            : `${g.ad}: sunucuda kaydediliyor…`;
        };
        x.onload = () => {
          let v = {}; try { v = JSON.parse(x.responseText); } catch {}
          x.status < 300 ? coz(v) : red(new Error(v.hata || (x.status === 413 ? "Dosyalar çok büyük (en fazla 300 MB)" : `Hata ${x.status}`)));
        };
        x.onerror = () => red(new Error("Bağlantı koptu, tekrar dene."));
        x.send(fd);
      });
      tamam++;
    } catch (err) { bildir(`${g.ad}: ${err.message}`, true); }
  }
  $("#aktarimCubuk").style.width = "100%";
  $("#aktarimMetin").textContent = `${tamam} ürün siteye eklendi.`;
  setTimeout(() => $("#aktarim").classList.add("gizli"), 2500);
  await urunleriYukle();
}
async function dosyaEkle(uid, dosyalar) {
  const u = urunler.find(x => x.id === uid) || {ad: ""};
  const fd = new FormData();
  dosyalar.forEach(f => fd.append("dosya", f, f.name));
  $("#aktarim").classList.remove("gizli");
  const mb = dosyalar.reduce((t, f) => t + f.size, 0) / 1048576;
  try {
    await new Promise((coz, red) => {
      const x = new XMLHttpRequest();
      x.open("POST", `/api/urun/${uid}/dosya`);
      x.upload.onprogress = e => {
        if (!e.lengthComputable) return;
        $("#aktarimCubuk").style.width = `${(e.loaded / e.total) * 100}%`;
        $("#aktarimMetin").textContent = `${u.ad}: dosyalar yükleniyor · %${Math.round(e.loaded / e.total * 100)} (${mb.toFixed(1)} MB)`;
      };
      x.onload = () => { let v = {}; try { v = JSON.parse(x.responseText); } catch {}
        x.status < 300 ? coz(v) : red(new Error(v.hata || `Hata ${x.status}`)); };
      x.onerror = () => red(new Error("Bağlantı koptu, tekrar dene."));
      x.send(fd);
    }).then(v => bildir(`${u.ad}: ${v.eklenen.length} dosya eklendi.`));
  } catch (err) { bildir(`${u.ad}: ${err.message}`, true); }
  setTimeout(() => $("#aktarim").classList.add("gizli"), 2000);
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
$("#gorselSecBtn").onclick = () => $("#gorselInput").click();
$("#gorselInput").onchange = e => {
  const liste = [...e.target.files].map(f => ({f, yol: f.name}));
  e.target.value = "";
  gruplariGonder(grupla(liste));
};
$("#klasorInput").onchange = e => {
  const liste = [...e.target.files].map(f => ({f, yol: f.webkitRelativePath || f.name}));
  e.target.value = "";
  gruplariGonder(grupla(liste));
};

/* --- liste --- */
let yuklenenAcik = false;
const bekleyenler = () => urunler.filter(u => !u.islendi);
const islenenler = () => urunler.filter(u => u.islendi);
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
  const rozet = [];
  const md = (u.modeller || []).length;
  const kilitli = u.durum === "tamam";
  if (!u.islendi) {
    rozet.push(`<span class="rozet">${u.gorsel_sayisi} görsel</span>`);
    if (md) rozet.push(`<span class="rozet">${md} model dosyası</span>`);
    const h = (u.hedefler || []).map(x => HEDEF_ADI[x]).filter(Boolean);
    rozet.push(h.length ? `<span class="rozet isle">${h.join(" · ")}</span>` : `<span class="rozet kotu">Hedef seçilmedi</span>`);
  } else {
    if (kilitli) rozet.push(`<span class="rozet ok">Etsy'de draft</span>`);
    else if (u.durum === "yukleniyor") rozet.push(`<span class="rozet isle">Etsy yarıda kaldı</span>`);
    if (u.cults && u.cults.url) rozet.push(`<span class="rozet ok">Cults3D</span>`);
    for (const [t, ad] of [["gonderi", "Instagram"], ["hikaye", "Hikâye"], ["pinterest", "Pinterest"], ["tiktok", "TikTok"]]) {
      const d = (u.instagram || {})[t] || {};
      if (d.paylasildi) rozet.push(`<span class="rozet ok">${ad}</span>`);
      else if (d.hazir) rozet.push(`<span class="rozet isle">${ad} ${t === "tiktok" ? "videosu hazır" : "sırada"}</span>`);
    }
  }
  const ana = u.gorseller[0];
  const anaSrc = ana ? gorselUrl(u, ana) : "";
  return `
  <article class="urun yalin kompakt ${kilitli ? "tamam" : ""}" data-id="${u.id}">
    <label class="sec"></label>
    <div class="medya">
      ${ana ? `<img class="gorsel-ana" loading="lazy" src="${anaSrc}">` : `<div class="gorsel-ana"></div>`}
    </div>
    <div class="govde">
      <div class="ust">
        <div><div class="urun-ad">${esc(u.ad)}</div>
          ${u.baslik ? `<div class="urun-yol">${esc(u.baslik)}</div>` : `<div class="urun-yol">${u.islendi ? "" : "Başlık, etiket ve açıklamaları Claude yazacak"}</div>`}</div>
        <div class="rozetler">${rozet.join("")}</div>
      </div>
      <div class="alt">
        <div class="durum" data-durum></div>
        <div class="dugmeler">
          ${u.duzenle ? `<a href="${esc(u.duzenle)}" target="_blank" rel="noopener"><button class="ikincil kucuk">Etsy'de aç</button></a>` : ""}
          ${u.cults && u.cults.url ? `<a href="${esc(u.cults.url)}" target="_blank" rel="noopener"><button class="ikincil kucuk">Cults3D'de aç</button></a>`
            : (u.islendi && md ? `<button class="kucuk" data-cults>Cults3D'ye gönder</button>` : "")}
          <button class="ikincil kucuk" data-dosyaekle>Dosya ekle</button>
          <input type="file" class="dosya-ekle-input" accept=".stl,.3mf,.zip,.obj,.step,.stp" multiple hidden>
          <button class="tehlike kucuk" data-sil>Sil</button>
        </div>
      </div>
    </div>
  </article>`;
}

function urunleriCiz() {
  const bek = bekleyenler(), isl = islenenler();
  $("#urunler").innerHTML = bek.map(urunKarti).join("");
  $("#birak").classList.toggle("kucuk", bek.length > 0);
  $("#birakBaslik").textContent = bek.length ? "Başka klasör ya da görsel ekle" : "Ürün klasörünü ya da görselleri buraya sürükle";
  $("#gonderBar").classList.toggle("gizli", !bek.length);
  $("#gonderNot").innerHTML = bek.length ? `${bek.length} ürün hazır. Claude'a <b>“sende”</b> yaz; başlık, etiket ve açıklamaları yazıp seçtiğin yerlere gönderir.` : "";
  $("#yuklenenAc").textContent = isl.length ? `${yuklenenAcik ? "▾" : "▸"} Yüklenmiş ürünler (${isl.length})` : "";
  $("#temizleBtn").classList.toggle("gizli", !yuklenenAcik || !isl.some(u => u.durum === "tamam"));
  $("#yuklenenler").classList.toggle("gizli", !yuklenenAcik);
  $("#yuklenenler").innerHTML = yuklenenAcik ? isl.map(urunKarti).join("") : "";
  hedefGuncelle();
}
const CULTS_GOR = {DEACTIVATED: "kapalı açılır", SECRET: "gizli açılır", PUBLIC: "hemen yayında"};
const HEDEF_ADI = {etsy: "Etsy", cults: "Cults3D", gonderi: "Instagram", hikaye: "Instagram hikâye", pinterest: "Pinterest", tiktok: "TikTok"};
function cultsHedefGuncelle() {
  const m = durumBilgi.magazalar.find(x => x.ad === $("#magazaSec").value) || {};
  const i = $("#hedefCults input"), acik = !!m.cults_bagli;
  i.disabled = !acik; if (!acik) i.checked = false;
  $("#hedefCults").classList.toggle("kapali", !acik);
  $("#cultsNot").textContent = acik ? `${m.cults_kullanici} hesabında görseller ve STL/3MF dosyalarıyla ${CULTS_GOR[m.cults_gorunurluk || "DEACTIVATED"]}`
    : "Bu mağaza için Cults3D bağlı değil. Mağazalar sayfasından kullanıcı adı, API anahtarı ve kategori gir.";
}
const seciliHedefler = () => [...document.querySelectorAll("#hedefPanel .hedef input:checked")].map(i => i.value);
function pinHedefGuncelle() {
  const m = durumBilgi.magazalar.find(x => x.ad === $("#magazaSec").value) || {};
  const i = $("#hedefPin input"), acik = !!m.pinterest;
  i.disabled = !acik; if (!acik) i.checked = false;
  $("#hedefPin").classList.toggle("kapali", !acik);
  $("#pinNot").textContent = acik ? `${m.pinterest} hesabında dikey pin, uygun panoya pinlenir (Etsy'de yayındaysa ürün linki, değilse mağaza linki)`
    : "Bu mağaza için Pinterest bağlı değil.";
}
function hedefGuncelle() {
  cultsHedefGuncelle(); pinHedefGuncelle();
  const h = seciliHedefler(), n = bekleyenler().length;
  $("#yukleBtn").disabled = !h.length || !n;
  $("#yukleBtn").textContent = n ? `Gönder (${n} ürün)` : "Gönder";
  $("#hedefNot").textContent = h.length ? "Seçili: " + h.map(x => HEDEF_ADI[x]).join(" · ") : "En az bir yer seç.";

}
(() => {
  let kayitli; try { kayitli = JSON.parse(localStorage.getItem("hedefler") || '["etsy"]'); } catch { kayitli = ["etsy"]; }
  document.querySelectorAll("#hedefPanel .hedef input").forEach(i => {
    if (!i.disabled) i.checked = kayitli.includes(i.value);
    i.onchange = () => {
      localStorage.setItem("hedefler", JSON.stringify(seciliHedefler())); hedefGuncelle();
      const idler = bekleyenler().map(u => u.id);
      if (idler.length) api("/api/hedefler", {idler, hedefler: seciliHedefler(), magaza: $("#magazaSec").value}).catch(() => {});
    };
  });
})();
$("#yuklenenAc").onclick = () => { yuklenenAcik = !yuklenenAcik; urunleriCiz(); };
function urunDegistir(yeni) {
  const i = urunler.findIndex(u => u.id === yeni.id);
  if (i < 0) return;
  urunler[i] = {...urunler[i], ...yeni};
  document.querySelectorAll(`.urun[data-id="${yeni.id}"]`).forEach(el => el.outerHTML = urunKarti(urunler[i]));
}

$("#temizleBtn").onclick = async () => {
  if (!await onayla("Etsy'ye yüklenmiş ürünlerin dosyaları siteden silinsin mi? (Etsy'deki listing'lere dokunulmaz)", "Temizle", true)) return;
  const r = await api("/api/yuklenenleri-temizle", {});
  bildir(`${r.silinen} ürün siteden temizlendi.`);
  urunleriYukle();
};

const kartId = el => el.closest(".urun")?.dataset.id;
const listeler = [$("#urunler"), $("#yuklenenler")];
const herListe = (tur, fn) => listeler.forEach(l => l.addEventListener(tur, fn));
herListe("change", e => {
  const id = kartId(e.target); if (!id) return;
  if (e.target.matches(".f-baslik,.f-etiket,.f-fiyat,.f-adet")) urunKaydet(e.target.closest(".urun"));
});
herListe("input", e => {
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
herListe("click", async e => {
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
  if (e.target.hasAttribute("data-dosyaekle")) {
    const inp = e.target.closest(".urun").querySelector(".dosya-ekle-input");
    inp.onchange = () => { const f = [...inp.files]; inp.value = ""; if (f.length) dosyaEkle(id, f); };
    inp.click();
    return;
  }
  if (e.target.hasAttribute("data-cults")) {
    const u = urunler.find(x => x.id === id), mag = u.magaza || u.ig_magaza || $("#magazaSec").value;
    const m = durumBilgi.magazalar.find(x => x.ad === mag) || {};
    if (!m.cults_bagli) return bildir(`${mag} için Cults3D bağlı değil (Mağazalar sayfası).`, true);
    if (!await onayla(`"${u.ad}" Cults3D'de ${m.cults_kullanici} hesabında ${m.cults_gorunurluk === "PUBLIC" ? "HEMEN YAYINLANACAK" : (m.cults_gorunurluk === "SECRET" ? "gizli olarak oluşturulacak" : "kapalı (taslak gibi) olarak oluşturulacak")}.`, "Gönder")) return;
    const b = e.target; b.disabled = true; b.textContent = "Gönderiliyor…";
    try { urunDegistir(await api("/api/cults-gonder", {id, magaza: mag})); bildir("Cults3D'de oluşturuldu."); }
    catch (err) { bildir(err.message, true); b.disabled = false; b.textContent = "Cults3D'ye gönder"; }
  }
  if (e.target.hasAttribute("data-sil")) {
    const u = urunler.find(x => x.id === id);
    if (!await onayla(`"${u.ad}" siteden silinsin mi?${u.durum === "tamam" ? " (Etsy'deki listing'e dokunulmaz)" : ""}`, "Sil", true)) return;
    await api("/api/urun/" + id, null, "DELETE");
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
/* ------------------------------------------------ yükleme */
$("#yukleBtn").onclick = async () => {
  const magaza = $("#magazaSec").value, hedefler = seciliHedefler();
  const m = durumBilgi.magazalar.find(x => x.ad === magaza);
  if (!m) return bildir("Önce Mağazalar sayfasından bir mağaza ekle.", true);
  if (hedefler.includes("etsy") && !m.bagli) return bildir(`${magaza} henüz Etsy'ye bağlı değil.`, true);
  const liste = bekleyenler(), idler = liste.map(u => u.id);
  if (hedefler.includes("cults")) {
    const dosyasiz = liste.filter(u => !(u.modeller || []).length);
    if (dosyasiz.length) return bildir(`Cults3D için STL/3MF dosyası yok: ${dosyasiz.map(u => u.ad).join(", ")}`, true);
  }
  if (hedefler.includes("etsy")) {
    const eksik = liste.filter(u => !u.baslik || u.etiketler.length < 5);
    if (eksik.length) return bildir(`Etsy için önce başlık ve etiket yazılmalı: ${eksik.map(u => u.ad).join(", ")}`, true);
  }
  const satir = [];
  if (hedefler.includes("etsy")) satir.push(`Etsy'de ${magaza} mağazasında DRAFT olarak açılacak (dosya yüklenmez).`);
  if (hedefler.includes("cults")) satir.push(m.cults_gorunurluk === "PUBLIC"
    ? `Cults3D'de ${m.cults_kullanici} hesabında görseller ve model dosyalarıyla HEMEN YAYINLANACAK.`
    : `Cults3D'de ${m.cults_kullanici} hesabında ${m.cults_gorunurluk === "SECRET" ? "gizli" : "kapalı (taslak gibi)"} olarak oluşturulacak.`);
  const ig = hedefler.filter(h => ["gonderi", "hikaye", "pinterest"].includes(h)).map(h => HEDEF_ADI[h]);
  if (hedefler.includes("tiktok")) satir.push("TikTok videosu hazırlanacak (Sosyal Medya sayfasından indirip paylaşırsın).");
  if (ig.length) satir.push(durumBilgi.windsor_var ? `${ig.join(", ")} hemen paylaşılacak.` : `${ig.join(", ")} paylaşım sırasına eklenecek; Claude paylaşır.`);
  if (!await onayla(`${idler.length} ürün: ${satir.join(" ")}`, "Gönder")) return;
  try {
    const {is_id} = await api("/api/yukle", {magaza, idler, hedefler});
    isIzle(is_id, idler.length, hedefler);
  } catch (err) { bildir(err.message, true); }
};

function isIzle(id, toplam, hedefler = ["etsy"]) {
  $("#isPanel").classList.remove("gizli");
  $("#isBaslik").textContent = hedefler.includes("etsy") ? "Etsy'ye yükleniyor" : hedefler.includes("cults") ? "Cults3D'ye yükleniyor" : hedefler.includes("sosyal") ? "Paylaşılıyor" : "Hazırlanıyor";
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
      const igVar = (j.ozet.instagram || []).length;
      bildir(`${j.ozet.tamam} ürün ${hedefler.includes("etsy") ? "draft olarak açıldı" : hedefler.includes("cults") ? "Cults3D'de oluşturuldu" : hedefler.includes("sosyal") ? "paylaşıldı" : "hazırlandı"}${igVar ? ", paylaşıldı/sıraya eklendi" : ""}${j.ozet.hata ? ` · ${j.ozet.hata} hata` : ""}.`, !!j.ozet.hata);
      const hatali = Object.entries(j.urunler).filter(([, u]) => u.durum === "hata");
      await urunleriYukle();
      if (hedefler.includes("sosyal")) { try { await igYukle(); } catch {} }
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
function igDurumRozet(d, elle) {
  d = d || {};
  if (d.paylasildi) return `<span class="rozet ok">Paylaşıldı · ${igTarih(d.paylasildi)}</span>`;
  if (d.hazir) return `<span class="rozet isle">${elle ? "Video hazır · elle paylaş" : "Paylaşım sırasında"}</span>`;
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
      <figure><a href="/api/instagram/pin/${g.id}?magaza=${magaza}&v=${v}" target="_blank"><img loading="lazy" class="ig-dikey" style="height:180px" src="/api/instagram/pin/${g.id}?magaza=${magaza}&v=${v}"></a><figcaption>Pin · 1000×1500</figcaption></figure>
    </div>
    <div class="govde">
      <div class="ust">
        <div><div class="urun-ad">${esc(g.ad)}</div><div class="urun-yol">${g.listing_id ? `Etsy listing #${g.listing_id}` : "Etsy'de yok"}</div></div>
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
        <div class="ig-tur">
          <div class="ig-tur-ust"><b>Pinterest</b>${igDurumRozet(g.pinterest)}</div>
          <p class="ig-not"><b>${esc(g.pin.baslik)}</b><br>${esc(g.pin.aciklama)}</p>
          <p class="ig-not">Dikey pin (1000×1500) + ürünün Etsy linki. Panoyu Claude seçer. Ürün Etsy'de yayında değilse mağaza linki kullanılır.</p>
          <div class="dugmeler">${igDurumDugme("pinterest", g.pinterest)}</div>
        </div>
        <div class="ig-tur">
          <div class="ig-tur-ust"><b>TikTok</b>${igDurumRozet(g.tiktok, true)}</div>
          <label class="alan"><span>Açıklama</span><textarea rows="4" class="tt-metin" readonly>${esc(g.tiktok_metin)}</textarea></label>
          <p class="ig-not">TikTok otomatik paylaşıma izin vermiyor: videoyu indirip telefondan paylaş, sonra "Paylaştım" de. Video ilk açılışta birkaç saniyede hazırlanır.</p>
          <div class="dugmeler">
            <a href="/api/instagram/tiktok/${g.id}?magaza=${magaza}&v=${v}" target="_blank"><button class="ikincil kucuk">Videoyu aç</button></a>
            <a href="/api/instagram/tiktok/${g.id}?magaza=${magaza}&v=${v}&indir=1"><button class="ikincil kucuk">Videoyu indir</button></a>
            <button class="ikincil kucuk" data-ttkopyala>Açıklamayı kopyala</button>
            ${g.tiktok.paylasildi ? `<button class="ikincil kucuk" data-igdurum="tiktok" data-alan="paylasildi" data-deger="0">Paylaşılmadı yap</button>`
              : `<button class="kucuk" data-igdurum="tiktok" data-alan="paylasildi" data-deger="1">Paylaştım</button>`}
          </div>
        </div>
      </div>
    </div>
  </article>`;
}
function igSirada(g) { return ["gonderi", "hikaye", "pinterest", "tiktok"].some(t => g[t] && g[t].hazir && !g[t].paylasildi); }
function igCiz() {
  const liste = igGonderiler.filter(g => igFiltre === "sirada" ? igSirada(g)
    : igFiltre === "paylasildi" ? (g.gonderi.paylasildi || g.hikaye.paylasildi) : !g.gonderi.paylasildi);
  const sg = igGonderiler.filter(g => g.gonderi.hazir && !g.gonderi.paylasildi).length;
  const sh = igGonderiler.filter(g => g.hikaye.hazir && !g.hikaye.paylasildi).length;
  const sp = igGonderiler.filter(g => g.pinterest.hazir && !g.pinterest.paylasildi).length;
  $("#igKuyruk").innerHTML = sg + sh + sp
    ? `<b>Paylaşım sırasında ${sg} gönderi, ${sh} hikâye, ${sp} pin var.</b> ${durumBilgi.windsor_var ? "“Sırayı şimdi paylaş”a bas." : "Claude'a yazman yeterli, o paylaşır."}`
    : `Ürün Yükle'de seçtiğin Instagram, hikâye ve Pinterest paylaşımlarını Claude yapar.`;
  $("#igKuyruk").classList.toggle("dolu", !!(sg + sh + sp));
  $("#siraPaylasBtn").classList.toggle("gizli", !(sg + sh + sp) || !durumBilgi.windsor_var);
  const bosMetin = !igGonderiler.length ? "Bu mağazada Etsy'ye yüklenmiş ürün yok. Önce Ürün Yükle sayfasından draft aç."
    : igFiltre === "sirada" ? "Paylaşım sırasında bir şey yok." : igFiltre === "paylasildi" ? "Henüz paylaşılan gönderi yok." : "Paylaşılmayı bekleyen gönderi yok.";
  $("#igListe").innerHTML = liste.length ? liste.map(igKart).join("") : `<div class="bos"><div class="bos-isaret">◇</div><p>${bosMetin}</p></div>`;
}
function igGuncelle(r, id) {
  const i = igGonderiler.findIndex(g => g.id === id);
  if (i >= 0) igGonderiler[i] = {...igGonderiler[i], ...r};
  igCiz();
}
$("#siraPaylasBtn").onclick = async () => {
  if (!await onayla("Paylaşım sırasındaki tüm Instagram gönderi/hikâyeleri ve Pinterest pinleri şimdi paylaşılacak.", "Paylaş")) return;
  try {
    const r = await api("/api/sira-paylas", {});
    isIzle(r.is_id, r.adet, ["sosyal"]);
  } catch (err) { bildir(err.message, true); }
};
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
  if (e.target.hasAttribute("data-ttkopyala")) {
    try { await navigator.clipboard.writeText(kart.querySelector(".tt-metin").value); bildir("TikTok açıklaması kopyalandı."); }
    catch { bildir("Kopyalanamadı, metni elle seç.", true); }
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
      if (alan === "hazir") bildir(deger ? ({gonderi: "Gönderi", hikaye: "Hikâye", pinterest: "Pin", tiktok: "TikTok"}[tur]) + " paylaşım sırasına eklendi." : "Sıradan çıkarıldı.");
    } catch (err) { bildir(err.message, true); }
  }
});

/* ------------------------------------------------ başlat */
git();
durumYukle().then(() => { urunleriYukle(); if (location.hash.startsWith("#instagram")) igYukle(); }).catch(err => bildir(err.message, true));
