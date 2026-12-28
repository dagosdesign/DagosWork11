"""Atolye - Etsy magaza yoneticisi (web surumu, Render icin)."""
import io
import os
import re
import secrets
import shutil
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from flask import (Flask, jsonify, redirect, request, send_file, send_from_directory,
                   session)

import etsy_api
import instagram
import cults
import windsor
from urllib.parse import quote
import urunler
import veri
from itsdangerous import BadSignature, URLSafeSerializer

KOK = Path(__file__).parent
app = Flask(__name__, static_folder=None)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=300 * 1024 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=etsy_api.BASE_URL.startswith("https"),
)
SIFRE = os.environ.get("ATOLYE_SIFRE", "")
IZINLI_UZANTI = urunler.GORSEL_UZANTI | urunler.MODEL_UZANTI

_bekleyen_onay = {}  # state -> (magaza_adi, verifier, zaman)
_isler = {}


def guvenli_ad(ad):
    """Dosya adini korur (bosluk, Turkce harf), sadece tehlikeli karakterleri atar."""
    ad = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", Path(str(ad).replace("\\", "/")).name).strip(" .")
    return ad[:150]


def hata(mesaj, kod=400):
    return jsonify({"hata": str(mesaj)}), kod


def maskele(s):
    return (s[:4] + "•" * 8 + s[-4:]) if s and len(s) > 10 else ("•" * 8 if s else "")


# ---------------------------------------------------------------- giris

ACIK_YOLLAR = {"/giris", "/web/app.css", "/web/giris.html", "/oauth/callback", "/saglik"}


@app.before_request
def giris_kontrol():
    if request.path in ACIK_YOLLAR or request.path.startswith(("/paylas/", "/dosya/")) or session.get("giris"):
        return None
    if not SIFRE:
        return "ATOLYE_SIFRE ortam degiskeni tanimli degil. Render > Environment bolumunden ekle.", 500
    if request.path.startswith("/api/"):
        return hata("Oturum kapandi, sayfayi yenile.", 401)
    return redirect("/giris")


@app.get("/giris")
def giris_sayfa():
    return send_from_directory(KOK / "web", "giris.html")


@app.post("/giris")
def giris():
    if SIFRE and secrets.compare_digest(request.form.get("sifre", ""), SIFRE):
        session.permanent = True
        session["giris"] = True
        return redirect("/")
    time.sleep(1.5)
    return redirect("/giris?hata=1")


@app.get("/cikis")
def cikis():
    session.clear()
    return redirect("/giris")


@app.get("/saglik")
def saglik():
    return "ok"


# ---------------------------------------------------------------- sayfa

def _tazele(r):
    """Tarayici her acilista sunucuya sorsun: guncelleme sonrasi eski sayfa gorunmesin."""
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/")
def ana():
    return _tazele(send_from_directory(KOK / "web", "index.html"))


@app.get("/web/<path:ad>")
def statik(ad):
    return _tazele(send_from_directory(KOK / "web", ad))


# ---------------------------------------------------------------- ayarlar & magazalar

@app.get("/api/durum")
def durum():
    v = veri.oku()
    magazalar = []
    for ad, m in v["magazalar"].items():
        m = {**veri.VARSAYILAN_MAGAZA, **m}
        magazalar.append({
            "ad": ad, "bagli": bool(m.get("refresh_token")), "shop_adi": m.get("shop_adi"),
            "keystring": maskele(m["keystring"]), "secret_var": bool(m["shared_secret"]),
            "fiyat": m["fiyat"], "adet": m["adet"], "kategori": m["kategori"],
            "otomatik_yenile": m["otomatik_yenile"], "aciklama": m["aciklama"],
            "etiket": m.get("etiket") or "",
            "kapanis": m.get("kapanis") or "",
            "instagram": m.get("instagram") or "", "hashtag": m.get("hashtag") or "",
            "cults_kullanici": m.get("cults_kullanici") or "", "cults_anahtar": maskele(m.get("cults_anahtar") or ""),
            "cults_kategori": m.get("cults_kategori") or "", "cults_kategori_adi": m.get("cults_kategori_adi") or "",
            "cults_gorunurluk": m.get("cults_gorunurluk") or "DEACTIVATED",
            "cults_aciklama": m.get("cults_aciklama") or "",
            "pinterest": m.get("pinterest") or "",
            "modele_ozel_aciklama": bool(m.get("modele_ozel_aciklama")),
            "cults_bagli": bool(m.get("cults_kullanici") and m.get("cults_anahtar") and m.get("cults_kategori")),
        })
    return jsonify({"windsor_var": bool(v.get("windsor_api_key")), "windsor_anahtar": maskele(v.get("windsor_api_key", "")),
                    "openai_var": bool(v.get("openai_api_key")),
                    "openai_anahtar": maskele(v.get("openai_api_key", "")),
                    "openai_model": v.get("openai_model", "gpt-4o"), "magazalar": magazalar,
                    "callback": etsy_api.REDIRECT_URI})


@app.post("/api/ayarlar")
def ayarlar_kaydet():
    d = request.get_json()
    v = veri.oku()
    if d.get("openai_api_key"):
        v["openai_api_key"] = d["openai_api_key"].strip()
    if d.get("openai_model"):
        v["openai_model"] = d["openai_model"].strip()
    if d.get("windsor_api_key"):
        v["windsor_api_key"] = d["windsor_api_key"].strip()
    veri.yaz(v)
    return jsonify({"ok": True})


@app.post("/api/windsor/test")
def windsor_test():
    try:
        b = windsor.baglantilar()
        return jsonify({"hesaplar": {k: [h.get("name") or h.get("id") for h in v] for k, v in b.items()}})
    except Exception as e:
        return hata(e)


@app.post("/api/magaza")
def magaza_kaydet():
    d = request.get_json()
    ad = (d.get("ad") or "").strip()
    if not ad:
        return hata("Mağaza adı boş olamaz.")
    mevcut = veri.oku()["magazalar"].get(ad, {})
    alan = {
        "fiyat": float(d.get("fiyat") or 4), "adet": int(d.get("adet") or 999),
        "kategori": (d.get("kategori") or "3D Printer Files").strip(),
        "otomatik_yenile": bool(d.get("otomatik_yenile", True)),
        "aciklama": d.get("aciklama") or "",
        "etiket": d.get("etiket") if d.get("etiket") in ("3dgs", "hudarus", "maker") else "",
        "kapanis": d.get("kapanis") if d.get("kapanis") in urunler.KAPANIS else "",
        "instagram": (d.get("instagram") or "").strip().lstrip("@")[:60],
        "hashtag": " ".join((d.get("hashtag") or "").split())[:600],
        "cults_kullanici": (d.get("cults_kullanici") or "").strip()[:80],
        "cults_kategori": str(d.get("cults_kategori") or "").strip()[:90],
        "cults_kategori_adi": (d.get("cults_kategori_adi") or "").strip()[:120],
        "cults_aciklama": (d.get("cults_aciklama") or "")[:10000],
        "pinterest": (d.get("pinterest") or "").strip().lstrip("@")[:80],
        "modele_ozel_aciklama": bool(d.get("modele_ozel_aciklama")),
        "cults_gorunurluk": d.get("cults_gorunurluk") if d.get("cults_gorunurluk") in ("PUBLIC", "SECRET", "DEACTIVATED") else "DEACTIVATED",
    }
    if d.get("cults_anahtar"):
        alan["cults_anahtar"] = d["cults_anahtar"].strip()
    if d.get("keystring"):
        alan["keystring"] = d["keystring"].strip()
    if d.get("shared_secret"):
        alan["shared_secret"] = d["shared_secret"].strip()
    if not (alan.get("keystring") or mevcut.get("keystring")):
        return hata("Keystring gerekli.")
    if not (alan.get("shared_secret") or mevcut.get("shared_secret")):
        return hata("Shared secret gerekli.")
    if len(alan["aciklama"]) > 5000:
        return hata("Açıklama 5000 karakteri aşamaz.")
    if mevcut.get("kategori") != alan["kategori"]:
        alan["taxonomy_id"] = None
    veri.magaza_guncelle(ad, **alan)
    return jsonify({"ok": True})


@app.post("/api/cults/test")
def cults_test():
    """Girilen (ya da kayitli) Cults bilgisiyle baglanir, kategori listesini dondurur."""
    d = request.get_json()
    mevcut = veri.oku()["magazalar"].get(d.get("magaza") or "", {})
    kul = (d.get("cults_kullanici") or mevcut.get("cults_kullanici") or "").strip()
    anahtar = (d.get("cults_anahtar") or mevcut.get("cults_anahtar") or "").strip()
    try:
        return jsonify(cults.hesap(kul, anahtar))
    except Exception as e:
        return hata(e)


@app.get("/api/cults/sema")
def cults_sema():
    """createCreation'in Cults tarafinda kabul ettigi argumanlar (ilk gercek yuklemeden once kontrol icin)."""
    try:
        m = veri.magaza(request.args.get("magaza", ""))
        return jsonify(cults.sema(m.get("cults_kullanici"), m.get("cults_anahtar")))
    except Exception as e:
        return hata(e)


@app.delete("/api/magaza/<ad>")
def magaza_sil(ad):
    v = veri.oku()
    v["magazalar"].pop(ad, None)
    veri.yaz(v)
    return jsonify({"ok": True})


@app.get("/baglan/<ad>")
def baglan(ad):
    try:
        m = veri.magaza(ad)
    except KeyError as e:
        return str(e), 404
    url, state, verifier = etsy_api.onay_adresi(m["keystring"])
    _bekleyen_onay[state] = (ad, verifier, time.time())
    for s in [s for s, v in _bekleyen_onay.items() if time.time() - v[2] > 900]:
        _bekleyen_onay.pop(s, None)
    return redirect(url)


@app.get("/oauth/callback")
def oauth_callback():
    state = request.args.get("state", "")
    if state not in _bekleyen_onay:
        return redirect("/#magazalar?hata=Onay oturumu bulunamadı, tekrar dene.")
    ad, verifier, _ = _bekleyen_onay.pop(state)
    if "code" not in request.args:
        msg = request.args.get("error_description") or request.args.get("error") or "Onay verilmedi"
        return redirect(f"/#magazalar?hata={msg}")
    try:
        shop = etsy_api.kodu_tokena_cevir(ad, request.args["code"], verifier)
    except Exception as e:
        return redirect(f"/#magazalar?hata={e}")
    return redirect(f"/#magazalar?baglandi={shop or ad}")


# ---------------------------------------------------------------- urunler

def urun_klasoru(uid):
    if not re.fullmatch(r"[a-f0-9]{12}", uid or ""):
        raise KeyError("Geçersiz ürün")
    k = veri.URUN_KOK / uid
    if not k.is_dir():
        raise KeyError("Ürün bulunamadı")
    return k


# ---------------------------------------------------------------- disk (1 GB Render diski dolunca)
ONBELLEK_DESEN = ("_instagram_*.jpg", "_hikaye.jpg", "_pin*.jpg", "_tiktok.mp4", "_tmp_*", "_ig*.jpg", "_etiket*.jpg")


def _boyut(p):
    return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file())


@app.get("/api/disk")
def disk_durum():
    toplam, kullanilan, bos = shutil.disk_usage(veri.DATA)
    urun = []
    if veri.URUN_KOK.exists():
        for k in veri.URUN_KOK.iterdir():
            if k.is_dir():
                onb = sum(f.stat().st_size for d in ONBELLEK_DESEN for f in k.glob(d) if f.is_file())
                urun.append({"id": k.name, "ad": urunler.urun_adi(k), "mb": round(_boyut(k) / 1e6, 1),
                             "onbellek_mb": round(onb / 1e6, 1)})
    urun.sort(key=lambda u: -u["mb"])
    return jsonify({"toplam_mb": round(toplam / 1e6), "kullanilan_mb": round(kullanilan / 1e6),
                    "bos_mb": round(bos / 1e6), "urun_sayisi": len(urun), "urunler": urun[:40]})


@app.post("/api/disk/temizle")
def disk_temizle():
    """Yeniden uretilebilen onbellek dosyalarini siler (etiketli/instagram/pin/hikaye gorselleri, tiktok videosu).
    Orijinal gorsellere, model dosyalarina ve kayitlara dokunmaz."""
    silinen = 0
    if veri.URUN_KOK.exists():
        for k in veri.URUN_KOK.iterdir():
            if not k.is_dir():
                continue
            for d in ONBELLEK_DESEN:
                for f in k.glob(d):
                    if f.is_file():
                        silinen += f.stat().st_size
                        f.unlink()
    return jsonify({"silinen_mb": round(silinen / 1e6, 1), "bos_mb": round(shutil.disk_usage(veri.DATA)[2] / 1e6)})


def tum_urunler():
    if not veri.URUN_KOK.exists():
        return []
    ks = [k for k in veri.URUN_KOK.iterdir() if k.is_dir()]
    bilgi = [urunler.urun_bilgisi(k) for k in ks]
    return sorted(bilgi, key=lambda u: (u["islendi"], u.get("eklenme") or "", u["ad"].lower()))


@app.get("/api/urunler")
def urun_listesi():
    return jsonify({"urunler": tum_urunler()})


@app.post("/api/urun-ekle")
def urun_ekle():
    """Bir urun klasorunun dosyalarini alir. Ayni adda bekleyen urun varsa uzerine yazar."""
    ad = (request.form.get("ad") or "").strip()[:200]
    dosyalar = [f for f in request.files.getlist("dosya")
                if Path(f.filename or "").suffix.lower() in IZINLI_UZANTI]
    if not ad or not dosyalar:
        return hata("Klasörde görsel ya da model dosyası yok.")
    hedef = None
    for u in tum_urunler():
        if u["ad"] == ad and u["durum"] is None:
            hedef = veri.URUN_KOK / u["id"]
            for f in hedef.iterdir():
                if f.suffix.lower() in IZINLI_UZANTI:
                    f.unlink()
            break
    if hedef is None:
        hedef = veri.URUN_KOK / uuid.uuid4().hex[:12]
        hedef.mkdir(parents=True)
        urunler.json_yaz(hedef / urunler.META_DOSYASI,
                         {"ad": ad, "eklenme": datetime.now().isoformat(timespec="seconds")})
    for f in dosyalar:
        isim = guvenli_ad(f.filename) or uuid.uuid4().hex[:6] + Path(f.filename).suffix
        f.save(hedef / isim)
    _hedef_kaydet(hedef, request.form.get("hedefler"), request.form.get("magaza"))
    return jsonify(urunler.urun_bilgisi(hedef))


def _hedef_kaydet(k, hedefler, magaza=None):
    """Kullanicinin yuklerken sectigi hedefler urunle saklanir (Claude 'yukledim' gorunce buna gore gonderir)."""
    if hedefler is None:
        return
    if isinstance(hedefler, str):
        hedefler = [h for h in hedefler.split(",") if h]
    meta = urunler.json_oku(k / urunler.META_DOSYASI) or {}
    meta["hedefler"] = [h for h in hedefler if h in HEDEFLER]
    if magaza:
        meta["magaza"] = magaza
    urunler.json_yaz(k / urunler.META_DOSYASI, meta)


@app.post("/api/urun/<uid>/dosya")
def urun_dosya_ekle(uid):
    """Mevcut urune model dosyasi (STL/3MF/ZIP) ekler; ornegin Cults3D'ye sonradan gondermek icin."""
    try:
        k = urun_klasoru(uid)
    except KeyError as e:
        return hata(e, 404)
    eklenen = []
    for f in request.files.getlist("dosya"):
        isim = guvenli_ad(f.filename)
        if not isim or Path(isim).suffix.lower() not in urunler.MODEL_UZANTI:
            continue
        f.save(k / isim)
        eklenen.append(isim)
    if not eklenen:
        return hata("Eklenecek STL / 3MF / ZIP dosyası yok.")
    return jsonify({**urunler.urun_bilgisi(k), "eklenen": eklenen})


@app.post("/api/urun-ayar")
def urun_ayar():
    """Urun bazinda ayarlar: etiketsiz (numarali gorsellere etiket basilmaz), pin_kaynak (pin icin gorsel)."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
    except KeyError as e:
        return hata(e, 404)
    meta = urunler.json_oku(k / urunler.META_DOSYASI) or {}
    for alan in ("etiketsiz", "pin_kaynak", "ig_numarali"):
        if alan in d:
            meta[alan] = d[alan]
    urunler.json_yaz(k / urunler.META_DOSYASI, meta)
    return jsonify(urunler.urun_bilgisi(k))


@app.post("/api/hedefler")
def hedefler_kaydet():
    """Bekleyen urunlerin hedeflerini/magazasini gunceller (secim degisince)."""
    d = request.get_json()
    for uid in d.get("idler") or []:
        try:
            _hedef_kaydet(urun_klasoru(uid), d.get("hedefler") or [], d.get("magaza"))
        except KeyError:
            pass
    return jsonify({"ok": True})


@app.delete("/api/urun/<uid>")
def urun_sil(uid):
    try:
        shutil.rmtree(urun_klasoru(uid))
    except KeyError as e:
        return hata(e, 404)
    return jsonify({"ok": True})


@app.post("/api/yuklenenleri-temizle")
def yuklenenleri_temizle():
    n = 0
    for u in tum_urunler():
        if u["durum"] == "tamam":
            shutil.rmtree(veri.URUN_KOK / u["id"], ignore_errors=True)
            n += 1
    return jsonify({"silinen": n})


@lru_cache(maxsize=512)
def _kucuk(yol, mtime):
    from PIL import Image
    im = Image.open(yol).convert("RGB")
    im.thumbnail((520, 520))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=82)
    return buf.getvalue()


@app.get("/api/gorsel/<uid>/<ad>")
def gorsel(uid, ad):
    try:
        p = urun_klasoru(uid) / guvenli_ad(ad)
    except KeyError:
        return "", 404
    if not p.is_file() or p.suffix.lower() not in urunler.GORSEL_UZANTI:
        return "", 404
    r = send_file(io.BytesIO(_kucuk(str(p), p.stat().st_mtime)), mimetype="image/jpeg")
    r.headers["Cache-Control"] = "private, max-age=86400"
    return r


@app.get("/api/etiket-onizleme/<uid>/<stil>")
def etiket_onizleme(uid, stil):
    try:
        k = urun_klasoru(uid)
        p = urunler.etiketli_ana_gorsel(k, stil)
    except KeyError:
        return "", 404
    except Exception as e:
        traceback.print_exc()
        return hata(e, 500)
    if not p:                                   # ana gorsel numarasizsa etiketsiz halini goster
        resim = urunler.gorseller(k)
        if not resim:
            return "", 404
        p = resim[0]
    r = send_file(io.BytesIO(_kucuk(str(p), p.stat().st_mtime)), mimetype="image/jpeg")
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.post("/api/urun-kaydet")
def urun_kaydet():
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
        urunler.urun_kaydet(k, d.get("baslik", ""), d.get("etiketler", []),
                            d.get("fiyat", 4), d.get("adet", 999), d.get("aciklama"))
        return jsonify(urunler.urun_bilgisi(k))
    except Exception as e:
        return hata(e)


@app.post("/api/etsy-guncelle")
def etsy_guncelle():
    """Etsy'de acilmis draft'in basligini ve etiketlerini sitedeki haliyle gunceller."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
    except KeyError as e:
        return hata(e, 404)
    sonuc = urunler.json_oku(k / urunler.SONUC_DOSYASI) or {}
    urun = urunler.json_oku(k / urunler.URUN_DOSYASI) or {}
    lid = sonuc.get("listing_id")
    if not lid:
        return hata("Bu ürün henüz Etsy'ye gönderilmemiş.")
    sorun = urunler.kontrol(urun)
    if sorun:
        return hata("; ".join(sorun))
    adaylar = [sonuc["magaza"]] if sonuc.get("magaza") else \
        [d.get("magaza")] + [a for a in veri.oku()["magazalar"] if a != d.get("magaza")]
    son = None
    for ad in [a for a in adaylar if a]:
        try:
            etsy_api.EtsyMagaza(ad).listing_guncelle(lid, urun["baslik"], urun.get("etiketler", []))
            sonuc["magaza"] = ad
            urunler.json_yaz(k / urunler.SONUC_DOSYASI, sonuc)
            return jsonify({"ok": True, "magaza": ad, **urunler.urun_bilgisi(k)})
        except Exception as e:
            son = e
    return hata(f"Etsy'de güncellenemedi: {son}")


@app.post("/api/metin-uret")
def metin_uret():
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
        m = veri.magaza(d["magaza"]) if d.get("magaza") else {}
        urunler.metin_uret(k, veri.oku(), m)
        return jsonify(urunler.urun_bilgisi(k, m))
    except Exception as e:
        return hata(e)


# ---------------------------------------------------------------- instagram

@app.get("/api/instagram")
def instagram_listesi():
    ad = request.args.get("magaza", "")
    try:
        m = veri.magaza(ad)
    except KeyError:
        return hata("Mağaza seç.")
    sonuc = []
    for u in tum_urunler():
        sahip = u.get("magaza") or u.get("ig_magaza")
        if not (u["durum"] == "tamam" or u.get("ig_magaza")) or (sahip and sahip != ad):
            continue
        k = veri.URUN_KOK / u["id"]
        sonuc.append({**u, **instagram.gonderi(k, m)})
    return jsonify({"gonderiler": sonuc, "instagram": m.get("instagram") or ""})


@app.post("/api/instagram/kaydet")
def instagram_kaydet():
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
    except KeyError as e:
        return hata(e, 404)
    instagram.kaydet(k, d.get("metin"), d.get("paylasildi"))
    m = veri.magaza(d["magaza"]) if d.get("magaza") in veri.oku()["magazalar"] else {}
    return jsonify(instagram.gonderi(k, m))


@app.post("/api/instagram/sifirla")
def instagram_sifirla():
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id")); m = veri.magaza(d.get("magaza"))
    except KeyError as e:
        return hata(e, 404)
    urun = urunler.json_oku(k / urunler.URUN_DOSYASI) or {}
    instagram.kaydet(k, instagram.taslak_metin(urun, m))
    return jsonify(instagram.gonderi(k, m))


@app.get("/api/instagram/gorsel/<uid>")
def instagram_gorsel(uid):
    try:
        k = urun_klasoru(uid); m = veri.magaza(request.args.get("magaza", ""))
    except KeyError:
        return "", 404
    p = instagram.gorsel(k, m)
    if not p:
        return "", 404
    adi = re.sub(r"[^A-Za-z0-9 _-]", "", urunler.urun_adi(k)).strip() or uid
    return send_file(p, mimetype="image/jpeg", as_attachment=request.args.get("indir") == "1",
                     download_name=f"{adi} - Instagram.jpg")


def _imzaci():
    return URLSafeSerializer(app.config["SECRET_KEY"], salt="instagram-gorsel")


def genel_link(uid, magaza, tur="gonderi"):
    """Instagram'in gorseli cekebilmesi icin sifresiz ama tahmin edilemez link."""
    veri_ = [uid, magaza] if tur == "gonderi" else [uid, magaza, tur]
    uzanti = "mp4" if tur == "tiktok" else "jpg"
    # ?v=: Pinterest/Instagram ayni linki onbellekten kullanmasin diye her seferinde benzersiz
    return f"{etsy_api.BASE_URL}/paylas/{_imzaci().dumps(veri_)}.{uzanti}?v={int(time.time())}"


@app.get("/paylas/<jeton>.mp4")
def paylas_video(jeton):
    try:
        uid, ad, *tur = _imzaci().loads(jeton)
        k = urun_klasoru(uid); m = veri.magaza(ad)
    except (BadSignature, KeyError, ValueError, TypeError):
        return "", 404
    p = instagram.tiktok_video(k, m)
    return send_file(p, mimetype="video/mp4", conditional=True) if p else ("", 404)


@app.get("/api/instagram/pin/<uid>")
def instagram_pin(uid):
    try:
        k = urun_klasoru(uid); m = veri.magaza(request.args.get("magaza", ""))
    except KeyError:
        return "", 404
    p = instagram.pin_gorsel(k, m)
    return send_file(p, mimetype="image/jpeg") if p else ("", 404)


@app.get("/api/instagram/tiktok/<uid>")
def instagram_tiktok(uid):
    try:
        k = urun_klasoru(uid); m = veri.magaza(request.args.get("magaza", ""))
    except KeyError:
        return "", 404
    try:
        p = instagram.tiktok_video(k, m)
    except Exception as e:
        return hata(e)
    if not p:
        return "", 404
    adi = re.sub(r"[^A-Za-z0-9 _-]", "", urunler.urun_adi(k)).strip() or uid
    return send_file(p, mimetype="video/mp4", conditional=True, as_attachment=request.args.get("indir") == "1",
                     download_name=f"{adi} - TikTok.mp4")


@app.get("/paylas/<jeton>.jpg")
def paylas_gorsel(jeton):
    try:
        uid, ad, *tur = _imzaci().loads(jeton)
        k = urun_klasoru(uid); m = veri.magaza(ad)
    except (BadSignature, KeyError, ValueError, TypeError):
        return "", 404
    if tur and str(tur[0]).startswith("ig"):
        liste = instagram.karusel(k, m)
        i = int(str(tur[0])[2:] or 0)
        p = liste[i] if i < len(liste) else None
    else:
        p = (instagram.hikaye_gorsel(k, m) if tur == ["hikaye"] else
             instagram.pin_gorsel(k, m) if tur == ["pinterest"] else instagram.gorsel(k, m))
    return send_file(p, mimetype="image/jpeg") if p else ("", 404)


def dosya_linki(uid, ad, stil=""):
    """Cults'un indirebilmesi icin sifresiz, tahmin edilemez, dosya uzantili link."""
    jeton = URLSafeSerializer(app.config["SECRET_KEY"], salt="cults-dosya").dumps([uid, ad, stil])
    # Cults dosya adini linkin son parcasindan aliyor ve %20'leri cozmeden gosteriyor:
    # bosluk/ozel karakter yerine tire koy -> "Alpine-Cable-Car-02-Panel.3mf"
    kok, _, uzanti = ad.rpartition(".")
    temiz = re.sub(r"[^A-Za-z0-9]+", "-", kok or ad).strip("-") or "model"
    return f"{etsy_api.BASE_URL}/dosya/{jeton}/{temiz}.{uzanti.lower() if kok else 'stl'}"


@app.get("/dosya/<jeton>/<path:_ad>")
def genel_dosya(jeton, _ad):
    try:
        uid, ad, stil = URLSafeSerializer(app.config["SECRET_KEY"], salt="cults-dosya").loads(jeton)
        k = urun_klasoru(uid)
    except (BadSignature, KeyError, ValueError, TypeError):
        return "", 404
    p = k / Path(ad).name
    if not p.is_file() or p.name.startswith("_"):
        return "", 404
    if stil and p.suffix.lower() in urunler.GORSEL_UZANTI:
        p = urunler.etiketli_gorsel(p, stil) or p
    return send_file(p, as_attachment=p.suffix.lower() in urunler.MODEL_UZANTI, download_name=Path(ad).name)


CULTS_GORUNURLUK = {"DEACTIVATED": "kapalı, Cults'ta sen açarsın", "SECRET": "gizli, sadece linkle", "PUBLIC": "herkese açık"}


def cults_aciklamasi(m):
    """Cults'a giden aciklama: magazanin Cults3D aciklamasi (bossa Etsy aciklamasi)."""
    return (m.get("cults_aciklama") or "").strip() or (m.get("aciklama") or "").strip()


def cults_yukle(k, ad, log):
    """Urunu Cults3D'de olusturur (Cults hemen yayinlar). Basariliysa url doner."""
    f = k / urunler.CULTS_DOSYASI
    onceki = urunler.json_oku(f) or {}
    if onceki.get("url"):
        log("Cults3D'de zaten var, atlandı.")
        return onceki["url"]
    m = veri.magaza(ad)
    urun = urunler.json_oku(k / urunler.URUN_DOSYASI) or {}
    modeller = urunler.model_dosyalari(k)
    if not modeller:
        raise RuntimeError("Cults3D için klasörde STL / 3MF / ZIP dosyası yok.")
    resim = urunler.gorseller(k)[:10]
    if not resim:
        raise RuntimeError("Klasörde görsel yok.")
    stil = m.get("etiket") or ""
    aciklama = cults_aciklamasi(m) or urunler.urun_adi(k)
    ana, _, alt = str(m.get("cults_kategori") or "").partition("|")
    log("Cults3D'de oluşturuluyor...")
    url = cults.creation_olustur(
        m.get("cults_kullanici"), m.get("cults_anahtar"), urunler.urun_adi(k), aciklama,
        [dosya_linki(k.name, g.name, stil) for g in resim],
        [dosya_linki(k.name, x.name) for x in modeller],
        ana, urun.get("fiyat") or m.get("fiyat") or 4,
        etiketler=urun.get("etiketler") or [], alt_kategoriler=[alt] if alt else None,
        gorunurluk=m.get("cults_gorunurluk") or "DEACTIVATED")
    urunler.json_yaz(f, {"url": url, "magaza": ad, "tarih": datetime.now().isoformat(timespec="seconds")})
    log(f"Cults3D'de oluşturuldu ({CULTS_GORUNURLUK.get(m.get('cults_gorunurluk') or 'DEACTIVATED')}): {url}")
    return url


@app.post("/api/etsy-aciklama-getir")
def etsy_aciklama_getir():
    """Etsy'deki bir listing'in (verilmezse en yeni aktif listing'in) aciklamasini getirir."""
    d = request.get_json()
    try:
        ist = etsy_api.EtsyMagaza(d.get("magaza"))
        if d.get("listing_id"):
            l = ist.listing_oku(int(d["listing_id"]))
            return jsonify({"listing_id": l.get("listing_id"), "baslik": l.get("title"), "aciklama": l.get("description")})
        sonuc = [{"listing_id": l.get("listing_id"), "baslik": l.get("title"), "aciklama": l.get("description")}
                 for l in ist.aktif_listingler(int(d.get("limit") or 5))]
        return jsonify({"listingler": sonuc})
    except Exception as e:
        return hata(e)


@app.post("/api/etsy-sifirla")
def etsy_sifirla():
    """Urunun Etsy kaydini arsivler; sonraki /api/yukle yeni bir draft acar (eski draft Etsy'de kalir)."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
    except KeyError as e:
        return hata(e, 404)
    f = k / urunler.SONUC_DOSYASI
    eski = (urunler.json_oku(f) or {}).get("listing_id")
    if f.exists():
        f.rename(k / f"_etsy_eski_{int(time.time())}.json")
    return jsonify({"eski_listing_id": eski})


@app.post("/api/etsy-onar")
def etsy_onar():
    """Etsy'deki draft'i duzeltir: aciklamayi magazanin Etsy metniyle degistirir, numarali gorselleri etiketli yukler."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
        sonuc = urunler.json_oku(k / urunler.SONUC_DOSYASI) or {}
        lid, ad = sonuc.get("listing_id"), sonuc.get("magaza")
        if not lid:
            raise RuntimeError("Bu ürün Etsy'de yok.")
        ist = etsy_api.EtsyMagaza(ad)
        yapilan = []
        if d.get("aciklama", True):
            metin = (ist.m.get("aciklama") or "").strip()
            if not metin:
                raise RuntimeError("Mağazanın Etsy açıklaması boş.")
            ist.aciklama_guncelle(lid, metin); yapilan.append("açıklama")
        if d.get("gorseller", True) and ist.m.get("etiket"):
            mevcut = sorted(ist.gorselleri_oku(lid), key=lambda g: g.get("rank") or 0)
            for sira, g in enumerate(urunler.gorseller(k)[:len(mevcut)], 1):
                if urunler.etiket_sirasi(g) is None:
                    continue
                etiketli = urunler.etiketli_gorsel(g, ist.m["etiket"])
                if not etiketli:
                    continue
                eski = next((x for x in mevcut if x.get("rank") == sira), None)
                if eski:
                    ist.gorsel_sil(lid, eski["listing_image_id"])
                ist.gorsel_yukle(lid, etiketli, sira); yapilan.append(f"{sira}. görsel etiketli")
        return jsonify({"listing_id": lid, "yapilan": yapilan})
    except Exception as e:
        traceback.print_exc()
        return hata(e)


@app.post("/api/cults/oku")
def cults_oku():
    """Cults3D'ye salt-okunur GraphQL sorgusu (mutation calistirmaz). Hata ayiklama icin."""
    d = request.get_json()
    q = (d.get("sorgu") or "").strip()
    if not q.startswith("{") or "mutation" in q.lower():
        return hata("Sadece okuma sorgusu.")
    try:
        m = veri.magaza(d.get("magaza"))
        return jsonify(cults.sorgu(m.get("cults_kullanici"), m.get("cults_anahtar"), q))
    except Exception as e:
        return hata(e)


@app.post("/api/cults-aciklama")
def cults_aciklama_guncelle():
    """Cults'taki urunun aciklamasini magazanin Cults3D aciklamasiyla degistirir."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
        cs = urunler.json_oku(k / urunler.CULTS_DOSYASI) or {}
        if not cs.get("url"):
            raise RuntimeError("Bu ürün Cults3D'de yok.")
        m = veri.magaza(cs.get("magaza"))
        metin = cults_aciklamasi(m)
        cults.creation_guncelle(m.get("cults_kullanici"), m.get("cults_anahtar"), cs["url"], urunler.urun_adi(k),
                                description=metin)
        return jsonify({"ok": True, "karakter": len(metin)})
    except Exception as e:
        return hata(e)


@app.post("/api/cults-baslik")
def cults_baslik():
    """Cults'taki urunun adini klasor adiyla esitler."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
        cs = urunler.json_oku(k / urunler.CULTS_DOSYASI) or {}
        if not cs.get("url"):
            raise RuntimeError("Bu ürün Cults3D'de yok.")
        m = veri.magaza(cs.get("magaza"))
        ad = urunler.urun_adi(k)
        c = cults.kendi_creation_bul(m.get("cults_kullanici"), m.get("cults_anahtar"), url=cs["url"], ad=ad)
        if c and (c.get("name") or "").strip() == ad:
            url = c.get("url") or cs["url"]
        else:
            url = cults.creation_adini_guncelle(m.get("cults_kullanici"), m.get("cults_anahtar"), cs["url"], ad)
        urunler.json_yaz(k / urunler.CULTS_DOSYASI, {**cs, "url": url})
        return jsonify({"ad": ad, "url": url})
    except Exception as e:
        return hata(e)


@app.post("/api/cults-sifirla")
def cults_sifirla():
    """Urunun Cults kaydini arsivler; sonraki gonderim yeni creation acar (eskisi Cults'ta kalir)."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id"))
    except KeyError as e:
        return hata(e, 404)
    f = k / urunler.CULTS_DOSYASI
    eski = (urunler.json_oku(f) or {}).get("url")
    if f.exists():
        f.rename(k / f"_cults_eski_{int(time.time())}.json")
    return jsonify({"eski_url": eski})


@app.post("/api/cults-gonder")
def cults_gonder():
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id")); veri.magaza(d.get("magaza"))
        cults_yukle(k, d["magaza"], lambda m: None)
    except Exception as e:
        return hata(e)
    return jsonify(urunler.urun_bilgisi(k))


@app.get("/api/instagram/hikaye/<uid>")
def instagram_hikaye(uid):
    try:
        k = urun_klasoru(uid); m = veri.magaza(request.args.get("magaza", ""))
    except KeyError:
        return "", 404
    p = instagram.hikaye_gorsel(k, m)
    if not p:
        return "", 404
    adi = re.sub(r"[^A-Za-z0-9 _-]", "", urunler.urun_adi(k)).strip() or uid
    return send_file(p, mimetype="image/jpeg", as_attachment=request.args.get("indir") == "1",
                     download_name=f"{adi} - Hikaye.jpg")


@app.post("/api/instagram/durum")
def instagram_durum():
    """Gonderi/hikaye icin 'paylasima hazir' ya da 'paylasildi' isareti."""
    d = request.get_json()
    try:
        k = urun_klasoru(d.get("id")); m = veri.magaza(d.get("magaza"))
        instagram.durum_degistir(k, d.get("tur"), hazir=d.get("hazir"), paylasildi=d.get("paylasildi"),
                                 media_id=d.get("media_id"), magaza=d.get("magaza"))
    except (KeyError, ValueError) as e:
        return hata(e, 400)
    return jsonify(instagram.gonderi(k, m))


def _etsy_durumu(ad, lid):
    """Listing yayinda mi (active) yoksa draft mi? Pinterest linki ancak yayindayken calisir."""
    if not lid:
        return None
    try:
        return etsy_api.EtsyMagaza(ad).listing_oku(lid).get("state")
    except Exception:
        return None


@app.post("/api/sira-paylas")
def sira_paylas():
    """Sosyal Medya sayfasindaki 'Sirayi simdi paylas': siradaki her seyi Windsor ile paylasir (arka planda)."""
    if not windsor.anahtar():
        return hata("Windsor API anahtarı girilmemiş (Ayarlar sayfası).")
    isler = []
    for u in tum_urunler():
        k = veri.URUN_KOK / u["id"]
        kayit = urunler.json_oku(k / instagram.DOSYA) or {}
        ad = kayit.get("magaza") or u.get("magaza")
        if not ad or ad not in veri.oku()["magazalar"]:
            continue
        turler = [t for t in OTOMATIK if (kayit.get(t) or {}).get("hazir") and not (kayit.get(t) or {}).get("paylasildi")]
        if turler:
            isler.append((u["id"], ad, turler))
    if not isler:
        return hata("Paylaşım sırasında bir şey yok.")
    is_id = uuid.uuid4().hex[:10]
    _isler[is_id] = {"durum": "calisiyor", "log": [], "urunler": {i: {"durum": "bekliyor"} for i, _, _ in isler}}

    def calis():
        j = _isler[is_id]; ok = err = 0
        for uid, ad, turler in isler:
            k = veri.URUN_KOK / uid
            isim = urunler.urun_adi(k)
            h = otomatik_paylas(k, ad, turler, lambda msg: j["log"].append(f"{isim}: {msg}"))
            j["urunler"][uid]["durum"] = "hata" if h else "tamam"
            err += bool(h); ok += not h
        j["durum"] = "bitti"; j["ozet"] = {"tamam": ok, "hata": err, "instagram": []}
    threading.Thread(target=calis, daemon=True).start()
    return jsonify({"is_id": is_id, "adet": len(isler)})


@app.get("/api/instagram/kuyruk")
def instagram_kuyruk():
    """Tum magazalarda 'paylasima hazir' isaretlenmis ama henuz paylasilmamis gonderi/hikayeler."""
    magazalar = veri.oku()["magazalar"]
    sonuc = []
    for u in tum_urunler():
        if u["durum"] != "tamam" and not u.get("ig_magaza"):
            continue
        k = veri.URUN_KOK / u["id"]
        kayit = urunler.json_oku(k / instagram.DOSYA) or {}
        ad = kayit.get("magaza") or u.get("magaza")
        if ad not in magazalar:
            continue
        m = veri.magaza(ad)
        g = instagram.gonderi(k, m)
        urun = urunler.json_oku(k / urunler.URUN_DOSYASI) or {}
        for tur in instagram.TURLER:
            if g[tur]["hazir"] and not g[tur]["paylasildi"]:
                oge = {"id": u["id"], "ad": u["ad"], "magaza": ad, "hesap": m.get("instagram") or "",
                       "tur": tur, "hazir": g[tur]["hazir"], "gorsel": genel_link(u["id"], ad, tur),
                       "metin": g["metin"] if tur == "gonderi" else None}
                urun_ad = {**urun, "_ad": u["ad"]}
                if tur == "pinterest":
                    baslik, aciklama = instagram.pin_metni(urun_ad, m)
                    lid = u.get("listing_id")
                    dukkan = m.get("shop_adi")
                    oge.update(hesap=m.get("pinterest") or "", baslik=baslik, metin=aciklama,
                               etiketler=urun.get("etiketler") or [],
                               link=f"https://www.etsy.com/listing/{lid}" if lid else None,
                               magaza_linki=f"https://www.etsy.com/shop/{dukkan}" if dukkan else None,
                               etsy_durum=_etsy_durumu(ad, lid))
                if tur == "tiktok":
                    oge.update(metin=instagram.tiktok_metni(urun_ad, m), elle=True)
                sonuc.append(oge)
    sonuc.sort(key=lambda x: x["hazir"])
    return jsonify({"kuyruk": sonuc})


# ---------------------------------------------------------------- yukleme isi

@app.post("/api/yukle")
def yukle():
    d = request.get_json()
    ad, idler = d.get("magaza"), d.get("idler") or []
    hedefler = [h for h in (d.get("hedefler") or ["etsy"]) if h in HEDEFLER]
    if not ad:
        return hata("Mağaza seç.")
    if not idler:
        return hata("Gönderilecek ürün yok.")
    if not hedefler:
        return hata("Nereye gönderileceğini seç.")
    if any(i["durum"] == "calisiyor" for i in _isler.values()):
        return hata("Şu anda devam eden bir yükleme var.")
    is_id = uuid.uuid4().hex[:8]
    _isler[is_id] = {"durum": "calisiyor", "magaza": ad,
                     "urunler": {i: {"durum": "bekliyor", "mesaj": ""} for i in idler},
                     "log": [], "ozet": None}
    threading.Thread(target=_yukleme_isi, args=(is_id, ad, idler, hedefler), daemon=True).start()
    return jsonify({"is_id": is_id})


OTOMATIK = ("gonderi", "hikaye", "pinterest")
_pano_onbellek = {}


def otomatik_paylas(k, ad, turler, log):
    """Siradaki Instagram gonderi/hikaye ve Pinterest pinini Windsor ile hemen paylasir. Hata listesi doner."""
    turler = [t for t in turler if t in OTOMATIK]
    if not turler or not windsor.anahtar():
        return []
    m = veri.magaza(ad)
    g = instagram.gonderi(k, m)
    urun = {**(urunler.json_oku(k / urunler.URUN_DOSYASI) or {}), "_ad": urunler.urun_adi(k)}
    hatalar = []
    try:
        bag = windsor.baglantilar()
    except Exception as e:
        return [f"Windsor: {e}"]
    for tur in turler:
        if (g.get(tur) or {}).get("paylasildi"):
            continue
        try:
            if tur in ("gonderi", "hikaye"):
                hesap = windsor.hesap_bul(bag, "instagram", m.get("instagram"))
                if not hesap:
                    raise RuntimeError("Windsor'da bu mağazanın Instagram hesabı bağlı değil.")
                if tur == "gonderi":
                    adet = len(instagram.karusel(k, m))
                    if adet >= 2:   # en fazla 6 gorselli karusel
                        sonuc = windsor.eylem("instagram", "create_carousel_post", hesap, {
                            "image_urls": [genel_link(k.name, ad, f"ig{i}") for i in range(adet)], "caption": g["metin"]})
                    else:
                        sonuc = windsor.eylem("instagram", "create_image_post", hesap, {
                            "image_url": genel_link(k.name, ad, "gonderi"), "caption": g["metin"],
                            "alt_text": instagram._kisa_baslik(urun.get("baslik")) or urun["_ad"]})
                else:
                    sonuc = windsor.eylem("instagram", "create_story", hesap, {"image_url": genel_link(k.name, ad, "hikaye")})
            else:
                hesap = windsor.hesap_bul(bag, "pinterest_organic", m.get("pinterest"))
                if not hesap:
                    raise RuntimeError("Windsor'da bu mağazanın Pinterest hesabı bağlı değil.")
                if hesap not in _pano_onbellek or time.time() - _pano_onbellek[hesap][0] > 86400:
                    _pano_onbellek[hesap] = (time.time(), windsor.panolar(hesap))
                pano = windsor.pano_sec(_pano_onbellek[hesap][1],
                                        " ".join([urun["_ad"], urun.get("baslik") or "", *(urun.get("etiketler") or [])]))
                if not pano:
                    raise RuntimeError("Pinterest'te pano bulunamadı.")
                baslik, aciklama = instagram.pin_metni(urun, m)
                sonuc_e = urunler.json_oku(k / urunler.SONUC_DOSYASI) or {}
                lid = sonuc_e.get("listing_id")
                link = (f"https://www.etsy.com/listing/{lid}" if lid and _etsy_durumu(ad, lid) == "active"
                        else (f"https://www.etsy.com/shop/{m['shop_adi']}" if m.get("shop_adi") else None))
                prm = {"board_id": str(pano["board_id"]), "image_url": genel_link(k.name, ad, "pinterest"),
                       "title": baslik, "description": aciklama, "alt_text": baslik}
                if link:
                    prm["link"] = link
                sonuc = windsor.eylem("pinterest_organic", "create_pin", hesap, prm)
                log(f"Pinterest panosu: {pano['board_name']}")
            instagram.durum_degistir(k, tur, paylasildi=True, media_id=windsor.medya_id(sonuc), magaza=ad)
            log(f"{IG_AD[tur]} paylaşıldı")
        except Exception as e:
            traceback.print_exc()
            hatalar.append(f"{IG_AD[tur]}: {e}")
            log(f"{IG_AD[tur]} paylaşılamadı: {e} (sırada kaldı)")
    return hatalar


HEDEFLER = ("etsy", "cults", "gonderi", "hikaye", "pinterest", "tiktok")
IG_AD = {"gonderi": "Instagram gönderisi", "hikaye": "Instagram hikâyesi", "pinterest": "Pinterest pini",
         "tiktok": "TikTok videosu"}


def _yukleme_isi(is_id, ad, idler, hedefler=("etsy",)):
    j = _isler[is_id]
    ig_turleri = [h for h in hedefler if h in instagram.TURLER]
    istemci = aciklama = taxonomy_id = None
    try:
        if "etsy" in hedefler:
            istemci = etsy_api.EtsyMagaza(ad)
            aciklama = (istemci.m.get("aciklama") or "").strip()
            if not aciklama and not istemci.m.get("modele_ozel_aciklama"):
                raise RuntimeError("Bu mağazanın açıklama metni boş (Mağazalar sayfası).")
            taxonomy_id = istemci.kategori_id()
        if "cults" in hedefler:
            m = veri.magaza(ad)
            if not (m.get("cults_kullanici") and m.get("cults_anahtar") and m.get("cults_kategori")):
                raise RuntimeError("Cults3D bağlantısı eksik: Mağazalar sayfasında kullanıcı adı, API anahtarı ve kategori gir.")
    except Exception as e:
        j["log"].append(f"HATA: {e}")
        for u in j["urunler"].values():
            u.update(durum="hata", mesaj=str(e))
        j["durum"] = "bitti"
        j["ozet"] = {"tamam": 0, "hata": len(idler), "instagram": []}
        return

    ok = err = 0
    for uid in idler:
        try:
            k = urun_klasoru(uid)
        except KeyError as e:
            j["urunler"][uid].update(durum="hata", mesaj=str(e)); err += 1
            continue
        isim = urunler.urun_adi(k)

        def log(mesaj, uid=uid, isim=isim):
            j["urunler"][uid]["mesaj"] = mesaj
            j["log"].append(f"{isim}: {mesaj}")

        j["urunler"][uid]["durum"] = "yukleniyor"
        hatalar, sonuc = [], {}
        if istemci:
            try:
                sonuc = urunler.urun_yukle(k, istemci, aciklama, taxonomy_id, veri.oku(), log)
            except Exception as e:
                traceback.print_exc(); hatalar.append(f"Etsy: {e}"); log(f"Etsy HATA: {e}")
        if "cults" in hedefler:
            try:
                cults_yukle(k, ad, log)
            except Exception as e:
                traceback.print_exc(); hatalar.append(f"Cults3D: {e}"); log(f"Cults3D HATA: {e}")
        for tur in ig_turleri:
            if tur == "tiktok":
                try:
                    log("TikTok videosu hazırlanıyor...")
                    instagram.tiktok_video(k, veri.magaza(ad))
                except Exception as e:
                    traceback.print_exc(); hatalar.append(f"TikTok videosu: {e}"); continue
            instagram.durum_degistir(k, tur, hazir=True, magaza=ad)
            log(f"{IG_AD[tur]} paylaşım sırasına eklendi")
        hatalar += otomatik_paylas(k, ad, ig_turleri, log)
        if hatalar:
            j["urunler"][uid].update(durum="hata", mesaj=" · ".join(hatalar)); err += 1
        else:
            j["urunler"][uid].update(durum="tamam", duzenle=sonuc.get("duzenle"), mesaj="Tamam"); ok += 1
    j["durum"] = "bitti"
    j["ozet"] = {"tamam": ok, "hata": err, "instagram": ig_turleri}


@app.get("/api/is/<is_id>")
def is_durumu(is_id):
    j = _isler.get(is_id)
    return jsonify(j) if j else hata("İş bulunamadı", 404)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 3003)), debug=False, threaded=True)
