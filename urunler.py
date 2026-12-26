"""Urun klasorlerini tarama, metin hazirlama ve tek urunu Etsy'ye yukleme."""
import json
import re
from datetime import datetime
from pathlib import Path

GORSEL_UZANTI = {".jpg", ".jpeg", ".png", ".gif"}
ETIKET_SURUM = 3   # etiket kodu degisince artir: eski onbellek dosyalari kullanilmaz
MODEL_UZANTI = {".stl", ".3mf", ".zip", ".obj", ".step", ".stp"}
CULTS_DOSYASI = "cults_sonuc.json"
URUN_DOSYASI = "etsy_urun.json"
SONUC_DOSYASI = "etsy_sonuc.json"
META_DOSYASI = "_meta.json"
KAPANIS = {"3dgs": "3dgs.jpg", "hudarus": "hudarus.jpg", "workshopco": "workshopco.jpg", "makerstudio": "makerstudio.jpg"}    # her listing'in son gorseli


def kapanis_yolu(ad):
    return Path(__file__).parent / "kapanis" / KAPANIS[ad] if ad in KAPANIS else None


def urun_adi(k):
    m = json_oku(Path(k) / META_DOSYASI) or {}
    return m.get("ad") or Path(k).name


def dogal_sira(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


NUMARA = re.compile(r"^\s*(\d+)\s*$")  # sadece adi tamamen sayi olanlar: 1.png, 2.png


def gorsel_sirasi(f):
    """Adi numarayla baslayan gorseller (1.png, 2 kapak.jpg) once, numara sirasiyla;
    digerleri sonra, dogal ad sirasiyla."""
    m = NUMARA.match(f.stem)
    return (0, int(m.group(1)), []) if m else (1, 0, dogal_sira(f))


def gorseller(k):
    return sorted([f for f in Path(k).iterdir() if f.is_file() and f.suffix.lower() in GORSEL_UZANTI
                   and not f.name.startswith("_")], key=gorsel_sirasi)


def gorsel_numarasi(f):
    m = NUMARA.match(Path(f).stem)
    return int(m.group(1)) if m else None


def gorsel_sirasi(kaynak):
    """Etiket sirasi: adi numaraysa o numara; klasorde hic numarali gorsel yoksa
    ("Heart Bloom 01 - ...png" gibi adlar) gorselin sirasi. Karisik klasorde numarasizlar None."""
    kaynak = Path(kaynak)
    no = gorsel_numarasi(kaynak)
    if no is not None:
        return no
    liste = gorseller(kaynak.parent)
    if any(gorsel_numarasi(g) is not None for g in liste):
        return None
    return liste.index(kaynak) + 1 if kaynak in liste else None


def etiketli_gorsel(kaynak, stil):
    """Sadece adi numarayla baslayan, kareye yakin gorseller etiketlenir. Digerleri icin None.
    Etiketin kosesi gorsel numarasina gore doner (1: ilk kose, 2: ikinci kose ...)."""
    import etiket
    kaynak = Path(kaynak)
    no = gorsel_sirasi(kaynak)
    if stil in etiket.SADECE_ANA:   # bu stil yalnizca ana (ilk) gorsele basilir, numarali olmasa da
        liste = gorseller(kaynak.parent)
        no = 1 if liste and liste[0] == kaynak else None
    if not stil or stil not in etiket.ETIKETLER or no is None or not etiket.kareye_yakin(kaynak):
        return None
    if (json_oku(kaynak.parent / META_DOSYASI) or {}).get("etiketsiz"):   # bu urunde etiket istenmedi
        return None
    hedef = kaynak.parent / f"_etiket{ETIKET_SURUM}_{stil}_{no}_{kaynak.stem}.jpg"
    if not hedef.exists() or hedef.stat().st_mtime < kaynak.stat().st_mtime:
        etiket.etiketle(str(kaynak), stil, str(hedef), no - 1)
    return hedef


def etiketli_ana_gorsel(k, stil):
    resim = gorseller(Path(k))
    return etiketli_gorsel(resim[0], stil) if resim else None


def model_dosyalari(k):
    return sorted([f for f in Path(k).iterdir() if f.is_file() and f.suffix.lower() in MODEL_UZANTI
                   and not f.name.startswith("_")], key=dogal_sira)


def pdfler(k):
    return sorted([f for f in k.iterdir() if f.is_file() and f.suffix.lower() == ".pdf"], key=dogal_sira)


def json_oku(f):
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except Exception:
        return None


def json_yaz(f, v):
    f.write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")


def klasorleri_bul(kok):
    kok = Path(kok)
    if not kok.is_dir():
        raise FileNotFoundError(f"Klasör bulunamadı: {kok}")
    adaylar = [kok] + sorted([p for p in kok.rglob("*") if p.is_dir()], key=lambda p: str(p).lower())
    return [k for k in adaylar if gorseller(k)]


def kontrol(urun):
    s = []
    b = urun.get("baslik") or ""
    if not b:
        s.append("Başlık boş")
    elif len(b) > 140:
        s.append(f"Başlık {len(b)} karakter (en fazla 140)")
    for ch in "%:&+":
        if b.count(ch) > 1:
            s.append(f"'{ch}' başlıkta bir kereden fazla")
    et = urun.get("etiketler") or []
    if len(et) > 13:
        s.append(f"{len(et)} etiket (en fazla 13)")
    uzun = [t for t in et if len(t) > 20]
    if uzun:
        s.append("20 karakteri aşan etiket: " + ", ".join(uzun))
    return s


def urun_bilgisi(k, magaza_ayari=None):
    urun = json_oku(k / URUN_DOSYASI) or {}
    sonuc = json_oku(k / SONUC_DOSYASI) or {}
    m = magaza_ayari or {}
    resim = gorseller(k)
    pdf = pdfler(k)
    bilgi = {
        "id": k.name, "ad": urun_adi(k), "eklenme": (json_oku(k / META_DOSYASI) or {}).get("eklenme"),
        "hedefler": (json_oku(k / META_DOSYASI) or {}).get("hedefler") or [],
        "etiketsiz": bool((json_oku(k / META_DOSYASI) or {}).get("etiketsiz")),
        "pin_kaynak": (json_oku(k / META_DOSYASI) or {}).get("pin_kaynak"),
        "secilen_magaza": (json_oku(k / META_DOSYASI) or {}).get("magaza"),
        "gorseller": [g.name for g in resim[:10]], "gorsel_sayisi": len(resim),
        "numarali": sum(1 for g in resim[:10] if gorsel_numarasi(g) is not None),
        "pdfler": [p.name for p in pdf],
        "baslik": urun.get("baslik", ""), "etiketler": urun.get("etiketler", []),
        "fiyat": urun.get("fiyat", m.get("fiyat", 4.0)), "adet": urun.get("adet", m.get("adet", 999)),
        "durum": sonuc.get("durum"), "listing_id": sonuc.get("listing_id"), "magaza": sonuc.get("magaza"),
        "duzenle": sonuc.get("duzenle"),
    }
    ig = json_oku(k / "instagram.json") or {}
    bilgi["instagram"] = {t: {"hazir": (ig.get(t) or {}).get("hazir"), "paylasildi": (ig.get(t) or {}).get("paylasildi")}
                          for t in ("gonderi", "hikaye", "pinterest", "tiktok")}
    if ig.get("paylasildi") and not bilgi["instagram"]["gonderi"]["paylasildi"]:
        bilgi["instagram"]["gonderi"]["paylasildi"] = ig["paylasildi"]
    bilgi["ig_magaza"] = ig.get("magaza")
    bilgi["modeller"] = [f.name for f in model_dosyalari(k)]
    cs = json_oku(k / CULTS_DOSYASI) or {}
    bilgi["cults"] = {"url": cs.get("url"), "magaza": cs.get("magaza"), "tarih": cs.get("tarih")}
    bilgi["islendi"] = bool(cs.get("url")) or sonuc.get("durum") == "tamam" or any(v["hazir"] or v["paylasildi"] for v in bilgi["instagram"].values())
    sorun = []
    if not sonuc.get("durum") and (not bilgi["baslik"] or len(bilgi["etiketler"]) < 5):
        sorun.append("Başlık ve en az 5 etiket bekleniyor")
    if bilgi["baslik"]:
        sorun += kontrol(bilgi)
    bilgi["sorunlar"] = sorun
    return bilgi


def urun_kaydet(yol, baslik, etiketler, fiyat, adet, aciklama=None):
    k = Path(yol)
    eski = json_oku(k / URUN_DOSYASI) or {}
    v = {"baslik": baslik.strip(), "etiketler": [t.strip() for t in etiketler if t.strip()],
         "fiyat": float(fiyat), "adet": int(adet)}
    a = eski.get("aciklama") if aciklama is None else aciklama.strip()
    if a:
        v["aciklama"] = a          # modele ozel Etsy aciklamasi (varsa magazanin genel metni yerine)
    json_yaz(k / URUN_DOSYASI, v)
    return v


def metin_uret(yol, ayar, magaza_ayari):
    from metin_uret import baslik_etiket_uret
    if not ayar.get("openai_api_key"):
        raise RuntimeError("OpenAI anahtarı girilmemiş (Ayarlar sayfası).")
    k = Path(yol)
    baslik, etiketler = baslik_etiket_uret(ayar["openai_api_key"], ayar.get("openai_model") or "gpt-4o",
                                           gorseller(k), urun_adi(k))
    eski = json_oku(k / URUN_DOSYASI) or {}
    return urun_kaydet(yol, baslik, etiketler,
                       eski.get("fiyat", magaza_ayari.get("fiyat", 4.0)),
                       eski.get("adet", magaza_ayari.get("adet", 999)))


def varsayilan_baslik(k):
    """Baslik yazilmamissa klasor adindan Etsy'ye uygun bir baslik uretir."""
    b = re.sub(r"\s+", " ", urun_adi(k)).strip()
    for ch in "%:&+":
        i = b.find(ch)
        if i != -1:
            b = b[:i + 1] + b[i + 1:].replace(ch, "")
    return b[:140].strip()


def urun_yukle(yol, istemci, aciklama, taxonomy_id, ayar, log):
    """Tek urunu Etsy'de draft olarak acar ve gorselleri yukler (dijital dosya yuklenmez).
    Yarida kalirsa kaldigi yerden devam eder."""
    k = Path(yol)
    sonuc_f = k / SONUC_DOSYASI
    sonuc = json_oku(sonuc_f) or {}
    if sonuc.get("durum") == "tamam":
        log("Zaten yüklenmiş, atlandı.")
        return sonuc

    kapanis = kapanis_yolu(istemci.m.get("kapanis") or "")
    resim = gorseller(k)[:9 if kapanis else 10]          # Etsy en fazla 10 gorsel alir
    if not resim:
        raise RuntimeError("Klasörde görsel yok.")

    urun = json_oku(k / URUN_DOSYASI) or {}
    if not urun.get("baslik") or len(urun.get("etiketler") or []) < 5:
        raise RuntimeError("Başlık ve en az 5 etiket yazılmadan Etsy'ye gönderilmez.")
    if urun.get("aciklama"):
        aciklama = urun["aciklama"]
    elif istemci.m.get("modele_ozel_aciklama"):
        raise RuntimeError("Bu mağazada her modelin kendi açıklaması yazılmadan Etsy'ye gönderilmez.")
    s = kontrol(urun)
    if s:
        raise RuntimeError("; ".join(s))

    if not sonuc.get("listing_id"):
        log("Draft listing açılıyor...")
        lst = istemci.draft_olustur(urun["baslik"], aciklama, urun["fiyat"], urun["adet"],
                                    urun.get("etiketler", []), taxonomy_id)
        sonuc = {"listing_id": lst["listing_id"], "durum": "yukleniyor", "gorseller": [], "magaza": istemci.ad}
        json_yaz(sonuc_f, sonuc)
    lid = sonuc["listing_id"]

    stil = istemci.m.get("etiket") or ""
    for i, g in enumerate(resim, 1):
        if g.name in sonuc["gorseller"]:
            continue
        log(f"Görsel {i}/{len(resim)} yükleniyor...")
        gonderilen = g
        if stil:
            gonderilen = etiketli_gorsel(g, stil) or g
            if gonderilen == g and gorsel_numarasi(g) is not None:
                log(f"{g.name} kare olmadığı için etiketsiz yüklendi.")
        istemci.gorsel_yukle(lid, gonderilen, i)
        sonuc["gorseller"].append(g.name)
        json_yaz(sonuc_f, sonuc)

    if kapanis and "_kapanis" not in sonuc["gorseller"]:
        log("Kapanış görseli en sona ekleniyor...")
        istemci.gorsel_yukle(lid, kapanis, len(resim) + 1)
        sonuc["gorseller"].append("_kapanis")
        json_yaz(sonuc_f, sonuc)

    sonuc.update({"durum": "tamam", "tarih": datetime.now().isoformat(timespec="seconds"),
                  "duzenle": f"https://www.etsy.com/your/shops/me/listing-editor/edit/{lid}"})
    json_yaz(sonuc_f, sonuc)
    log("Draft hazır.")
    return sonuc
