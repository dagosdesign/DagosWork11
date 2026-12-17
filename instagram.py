"""Instagram gonderi hazirligi: urun basina 1080x1080 gorsel, aciklama ve hashtag'ler."""
import os
import re
import threading
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import urunler
from etiket import F

TURLER = ("gonderi", "hikaye", "pinterest", "tiktok")   # pinterest de ayni sira mantigini kullanir

DOSYA = "instagram.json"
VARSAYILAN_HASHTAG = "#3dprinting #3dprint #stlfiles #3dprintable #3dmodel #3dprinted #bambulab #etsyshop"
SABLON = "{baslik} ✨\n\nDigital STL + 3MF file for 3D printing. Instant download on Etsy.\n🔗 Link in bio{kullanici}\n\n{hashtagler}"


def _kisa_baslik(baslik):
    """Etsy basliginin ilk parcasi: 'Strawberry Earring Holder STL File, ...' -> 'Strawberry Earring Holder'"""
    ilk = (baslik or "").split(",")[0]
    ilk = re.sub(r"\b(STL|3MF|File|Files|3D Print)\b", "", ilk, flags=re.I)
    return re.sub(r"\s+", " ", ilk).strip(" -|") or (baslik or "").strip()


def hashtagler(etiketler, magaza_hashtag):
    """Etsy etiketlerinden + magazanin sabit setinden en fazla 30 tekil hashtag."""
    sonuc, gorulen = [], set()
    adaylar = ["#" + re.sub(r"[^a-z0-9]", "", t.lower()) for t in etiketler or []]
    adaylar += (magaza_hashtag or VARSAYILAN_HASHTAG).split()
    for h in adaylar:
        h = "#" + re.sub(r"[^a-z0-9_]", "", h.lstrip("#").lower())
        if len(h) > 2 and h not in gorulen:
            gorulen.add(h); sonuc.append(h)
    return sonuc[:30]


def taslak_metin(urun, magaza):
    kul = (magaza.get("instagram") or "").strip().lstrip("@")
    return SABLON.format(
        baslik=_kisa_baslik(urun.get("baslik")) or urun.get("_ad", ""),
        kullanici=f" @{kul}" if kul else "",
        hashtagler=" ".join(hashtagler(urun.get("etiketler"), magaza.get("hashtag"))),
    )


def gonderi(k, magaza):
    k = Path(k)
    urun = urunler.json_oku(k / urunler.URUN_DOSYASI) or {}
    kayit = urunler.json_oku(k / DOSYA) or {}
    metin = kayit.get("metin") or taslak_metin({**urun, "_ad": urunler.urun_adi(k)}, magaza)
    durum = {t: _durum(kayit, t) for t in TURLER}
    return {"metin": metin, "paylasildi": durum["gonderi"]["paylasildi"], **durum,
            "tiktok_metin": kayit.get("tiktok_metin") or tiktok_metni({**urun, "_ad": urunler.urun_adi(k)}, magaza),
            "pin": dict(zip(("baslik", "aciklama"), pin_metni({**urun, "_ad": urunler.urun_adi(k)}, magaza))),
            "karakter": len(metin), "hashtag": len(re.findall(r"#\w+", metin))}


def _durum(kayit, tur):
    d = dict(kayit.get(tur) or {})
    if tur == "gonderi" and not d.get("paylasildi") and kayit.get("paylasildi"):
        d["paylasildi"] = kayit["paylasildi"]  # eski kayitlar
    return {"hazir": d.get("hazir"), "paylasildi": d.get("paylasildi"), "media_id": d.get("media_id")}


def _simdi():
    return datetime.now(ZoneInfo("Europe/Istanbul")).isoformat(timespec="minutes")


def durum_degistir(k, tur, hazir=None, paylasildi=None, media_id=None, magaza=None):
    """tur: gonderi | hikaye. hazir=True -> paylasim kuyrugunda; paylasildi=True -> yayinlandi."""
    if tur not in TURLER:
        raise ValueError("Tür gonderi ya da hikaye olmalı")
    f = Path(k) / DOSYA
    kayit = urunler.json_oku(f) or {}
    d = _durum(kayit, tur)
    if hazir is not None:
        d["hazir"] = _simdi() if hazir else None
    if paylasildi is not None:
        d["paylasildi"] = _simdi() if paylasildi else None
        d["media_id"] = media_id if paylasildi else None
        if paylasildi:
            d["hazir"] = None
    kayit[tur] = d
    if tur == "gonderi":
        kayit.pop("paylasildi", None)
    if magaza:
        kayit["magaza"] = magaza
    urunler.json_yaz(f, kayit)
    return kayit


def kaydet(k, metin=None, paylasildi=None):
    f = Path(k) / DOSYA
    kayit = urunler.json_oku(f) or {}
    if metin is not None:
        kayit["metin"] = metin[:2200]
    urunler.json_yaz(f, kayit)
    if paylasildi is not None:
        return durum_degistir(k, "gonderi", paylasildi=paylasildi)
    return kayit


def _kaydet(im, hedef):
    """Yarim dosya okunmasin diye once gecici dosyaya yazip sonra yerine koyar."""
    gecici = hedef.with_name(f"_tmp_{os.getpid()}_{threading.get_ident()}.jpg")
    im.save(gecici, "JPEG", quality=92)
    os.replace(gecici, hedef)


def gorsel(k, magaza):
    """Instagram icin 1080x1080 JPEG: varsa magaza etiketli ana gorsel, yoksa ilk gorsel."""
    k = Path(k)
    resim = urunler.gorseller(k)
    if not resim:
        return None
    kaynak = urunler.etiketli_gorsel(resim[0], magaza.get("etiket") or "") or resim[0]
    hedef = k / f"_instagram_{Path(kaynak).stem}.jpg"
    if not hedef.exists() or hedef.stat().st_mtime < Path(kaynak).stat().st_mtime:
        im = Image.open(kaynak).convert("RGB")
        w, h = im.size; s = min(w, h)
        im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize((1080, 1080), Image.LANCZOS)
        _kaydet(im, hedef)
    return hedef


HIKAYE_STIL = {
    # magaza etiketi -> (yazi fontu, vurgu rengi, vurgu uzerindeki yazi rengi)
    "3dgs": (("Montserrat.ttf", "ExtraBold"), ("Montserrat.ttf", "Medium"), (232, 93, 78), (255, 255, 255)),
    "hudarus": (("Poppins-Bold.ttf", None), ("Poppins-Medium.ttf", None), (240, 128, 40), (255, 255, 255)),
}


def _sigdir(ciz, metin, font_bilgi, boy, genislik):
    while boy > 30:
        f = F(font_bilgi[0], boy, font_bilgi[1])
        if ciz.textlength(metin, font=f) <= genislik:
            return f
        boy -= 4
    return F(font_bilgi[0], boy, font_bilgi[1])


def _dikey_zemin(im, W=1080, H=1920, boy=940, y=330):
    """Dikey kare: bulanik arka plan + ortada yuvarlak koseli, golgeli kare urun gorseli."""
    x = (W - boy) // 2
    arka = im.resize((270, 270)).resize((H, H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(28))
    arka = arka.crop(((H - W) // 2, 0, (H - W) // 2 + W, H))
    arka = Image.blend(arka, Image.new("RGB", (W, H), (12, 10, 8)), 0.38)
    resim = im.resize((boy, boy), Image.LANCZOS)
    maske = Image.new("L", (boy, boy), 0)
    ImageDraw.Draw(maske).rounded_rectangle((0, 0, boy - 1, boy - 1), 36, fill=255)
    golge = Image.new("L", (W, H), 0)
    ImageDraw.Draw(golge).rounded_rectangle((x + 6, y + 22, x + boy + 6, y + boy + 22), 40, fill=150)
    golge = golge.filter(ImageFilter.GaussianBlur(26))
    arka.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), golge)
    arka.paste(resim, (x, y), maske)
    return arka


def hikaye_gorsel(k, magaza, hap="LINK IN BIO  ·  ETSY", dosya="_hikaye.jpg"):
    """Instagram hikayesi icin 1080x1920 JPEG: bulanik arka plan, ortada etiketli urun gorseli, altta urun adi.
    Instagram arayuzunun kapattigi ust/alt ~250px'e yazi konmaz."""
    k = Path(k)
    kare = gorsel(k, magaza)
    if not kare:
        return None
    hedef = k / dosya
    urun_f = k / urunler.URUN_DOSYASI
    kaynaklar = [kare] + ([urun_f] if urun_f.exists() else [])
    if hedef.exists() and all(hedef.stat().st_mtime >= Path(x).stat().st_mtime for x in kaynaklar):
        return hedef
    urun = urunler.json_oku(urun_f) or {}
    baslik_f, alt_f, vurgu, vurgu_yazi = HIKAYE_STIL.get(magaza.get("etiket"), HIKAYE_STIL["3dgs"])

    im = Image.open(kare).convert("RGB")
    W, H = 1080, 1920
    boy, x, y = 940, 70, 330
    arka = _dikey_zemin(im, y=y)

    ciz = ImageDraw.Draw(arka)
    ad = _kisa_baslik(urun.get("baslik")) or urunler.urun_adi(k)
    satirlar = [ad]
    f_ad = _sigdir(ciz, ad, baslik_f, 76, W - 140)
    if f_ad.size < 62 and " " in ad:  # iki satira bol
        kel = ad.split()
        en_iyi = min(range(1, len(kel)), key=lambda i: abs(len(" ".join(kel[:i])) - len(" ".join(kel[i:]))))
        satirlar = [" ".join(kel[:en_iyi]), " ".join(kel[en_iyi:])]
        uzun = max(satirlar, key=lambda t: ciz.textlength(t, font=F(baslik_f[0], 64, baslik_f[1])))
        f_ad = _sigdir(ciz, uzun, baslik_f, 64, W - 140)
    ty = y + boy + (60 if len(satirlar) > 1 else 70)
    for i, satir in enumerate(satirlar):
        ciz.text((W // 2, ty + i * int(f_ad.size * 1.15)), satir, font=f_ad, fill=(255, 255, 255), anchor="mt")
    ty += int(f_ad.size * 1.15) * (len(satirlar) - 1)
    f_alt = F(alt_f[0], 38, alt_f[1])
    ciz.text((W // 2, ty + f_ad.size + 26), "Digital STL + 3MF file", font=f_alt, fill=(235, 230, 222), anchor="mt")

    f_hap = F(baslik_f[0], 34, baslik_f[1])
    hw = int(ciz.textlength(hap, font=f_hap)) + 80
    hy = ty + f_ad.size + 26 + 38 + 44
    ciz.rounded_rectangle(((W - hw) // 2, hy, (W + hw) // 2, hy + 74), 37, fill=vurgu)
    ciz.text((W // 2, hy + 37), hap, font=f_hap, fill=vurgu_yazi, anchor="mm")

    _kaydet(arka, hedef)
    return hedef


def _pin_satirlari(ad):
    """'Dino Volcano Cake Stand' -> ('Dino Volcano', 'Cake Stand'): ust satir urunun adi, alt satir turu."""
    kel = (ad or "").split()
    if len(kel) >= 3:
        return " ".join(kel[:-2]), " ".join(kel[-2:])
    if len(kel) == 2:
        return kel[0], kel[1]
    return (ad or ""), ""


def _parlaklik(im, kutu):
    b = im.crop(kutu).resize((40, 40)).convert("L")
    return sum(b.getdata()) / 1600


def _yazi_rengi(im, kutu):
    """Acik zeminde zeminin tonunda koyu renk, koyu zeminde krem."""
    if _parlaklik(im, kutu) > 140:
        r, g, b = im.crop(kutu).resize((1, 1), Image.BILINEAR).getpixel((0, 0))
        return (int(r * 0.32), int(g * 0.30), int(b * 0.30))
    return (252, 248, 240)


def pin_gorsel(k, magaza):
    """Pinterest pini (1000x1500, 2:3) - Dagos'un mevcut pin tasarimi: tam kadraj urun fotografi,
    ustte ortali iki satir serif baslik (ad italik buyuk, tur kucuk), altta ince '— STL Files · 3MF Files —'."""
    from etiket import F, kare
    k = Path(k)
    resim = urunler.gorseller(k)
    if not resim:
        return None
    secili = (urunler.json_oku(k / urunler.META_DOSYASI) or {}).get("pin_kaynak")
    kaynak = next((g for g in resim if g.name == secili), resim[0])
    hedef = k / "_pin3.jpg"
    urun_f = k / urunler.URUN_DOSYASI
    meta_f = k / urunler.META_DOSYASI
    kaynaklar = [kaynak] + [x for x in (urun_f, meta_f) if x.exists()]
    if hedef.exists() and all(hedef.stat().st_mtime >= Path(x).stat().st_mtime for x in kaynaklar):
        return hedef
    urun = urunler.json_oku(urun_f) or {}
    ad = _kisa_baslik(urun.get("baslik")) or urunler.urun_adi(k)
    W, H = 1000, 1500
    # tam kadraj: kare fotograf 1500x1500'e buyutulur, ortadan 1000 genislikte kirpilir (renk bandi yok)
    foto = kare(kaynak).resize((H, H), Image.LANCZOS)
    zemin = foto.crop(((H - W) // 2, 0, (H - W) // 2 + W, H))
    # basligin okunmasi icin ust kisimda cok hafif, gorunmez bir yumusatma
    ust_renk = zemin.crop((0, 0, W, 360)).resize((1, 1), Image.BILINEAR).getpixel((0, 0))
    acik = sum(ust_renk) / 3 > 140
    perde = Image.new("RGB", (W, 420), (255, 252, 246) if acik else (12, 10, 8))
    pm = Image.new("L", (W, 420), 0)
    pd = ImageDraw.Draw(pm)
    for i in range(420):
        pd.line((0, i, W, i), fill=int(95 * (1 - i / 420) ** 1.5))
    zemin.paste(perde, (0, 0), pm)
    ciz = ImageDraw.Draw(zemin)

    s1, s2 = _pin_satirlari(ad)
    renk = _yazi_rengi(zemin, (120, 60, 880, 330))
    def sigdir(metin, dosya, var, boy, gen=860):
        while boy > 30:
            f = F(dosya, boy, var)
            if ciz.textlength(metin, font=f) <= gen:
                return f
            boy -= 4
        return F(dosya, boy, var)
    f1 = sigdir(s1, "PlayfairDisplay-Italic.ttf", "Medium Italic", 104)
    f2 = sigdir(s2, "PlayfairDisplay.ttf", "Regular", 66) if s2 else None
    golge_rengi = (255, 255, 255) if sum(renk) < 300 else (0, 0, 0)
    golge = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(golge)
    y = 110
    satirlar = [(s1, f1, y)] + ([(s2, f2, y + int(f1.size * 1.12))] if f2 else [])
    for metin, f, yy in satirlar:
        gd.text((W // 2, yy + 2), metin, font=f, fill=150, anchor="mt")
    golge = golge.filter(ImageFilter.GaussianBlur(10))
    zemin.paste(Image.new("RGB", (W, H), golge_rengi), (0, 0), golge)
    ciz = ImageDraw.Draw(zemin)
    for metin, f, yy in satirlar:
        ciz.text((W // 2, yy), metin, font=f, fill=renk, anchor="mt")

    alt_renk = zemin.crop((0, H - 160, W, H)).resize((1, 1), Image.BILINEAR).getpixel((0, 0))
    bant = Image.new("RGB", (W, 160), alt_renk)
    bm = Image.new("L", (W, 160), 0)
    bd = ImageDraw.Draw(bm)
    for i in range(160):
        bd.line((0, i, W, i), fill=int(110 * (i / 160) ** 1.5))
    zemin.paste(bant, (0, H - 160), bm)
    ciz = ImageDraw.Draw(zemin)
    alt = "STL Files  ·  3MF Files"
    fa = F("PlayfairDisplay-Italic.ttf", 30, "Italic")
    renk_a = _yazi_rengi(zemin, (300, H - 110, 700, H - 30))
    ya = H - 64
    ciz.text((W // 2, ya), alt, font=fa, fill=renk_a, anchor="mm")
    yw = ciz.textlength(alt, font=fa) / 2
    for yon in (-1, 1):
        x0 = W // 2 + yon * (yw + 22)
        ciz.line((x0, ya, x0 + yon * 46, ya), fill=renk_a, width=2)
    _kaydet(zemin, hedef)
    return hedef


def pin_metni(urun, magaza):
    """Pinterest basligi (<=100) ve aciklamasi (<=800)."""
    baslik = (urun.get("baslik") or urun.get("_ad") or "").strip()
    if len(baslik) > 100:
        baslik = baslik[:100].rsplit(",", 1)[0].strip()
    etiket = ", ".join((urun.get("etiketler") or [])[:8])
    kisa = _kisa_baslik(urun.get("baslik")) or urun.get("_ad") or ""
    aciklama = (f"{kisa} – digital STL + 3MF file for 3D printing. Instant download on Etsy, "
                f"print it at home with your own 3D printer. {etiket}").strip()
    return baslik[:100], aciklama[:800]


def tiktok_metni(urun, magaza):
    kisa = _kisa_baslik(urun.get("baslik")) or urun.get("_ad") or ""
    etiket = ["#" + re.sub(r"[^a-z0-9]", "", t.lower()) for t in (urun.get("etiketler") or [])[:4]]
    sabit = ["#3dprinting", "#3dprint", "#stlfiles", "#3dprintable", "#bambulab", "#etsyshop"]
    hs = []
    for h in etiket + sabit:
        if len(h) > 2 and h not in hs:
            hs.append(h)
    return f"{kisa} ✨ Digital STL + 3MF file for 3D printing. Link in bio 🔗\n\n" + " ".join(hs[:10])


_video_kilidi = threading.Lock()   # sunucu bellegi icin ayni anda tek video


def tiktok_video(k, magaza):
    with _video_kilidi:
        return _tiktok_video(k, magaza)


def _tiktok_video(k, magaza):
    """TikTok/Reels icin 1080x1920 MP4: urun gorselleri arka arkaya (yumusak gecisli), sonda baslikli kapak."""
    import subprocess
    import imageio_ffmpeg
    from etiket import kare
    k = Path(k)
    kapak = hikaye_gorsel(k, magaza)
    if not kapak:
        return None
    hedef = k / "_tiktok.mp4"
    resimler = urunler.gorseller(k)[:6]
    kaynaklar = [kapak] + resimler
    if hedef.exists() and all(hedef.stat().st_mtime >= Path(x).stat().st_mtime for x in kaynaklar):
        return hedef
    stil = magaza.get("etiket")
    W, H, FPS, GECIS = 720, 1280, 30, 0.45
    kareler = []
    for g in resimler:
        et = urunler.etiketli_gorsel(g, stil) if stil else None
        im = Image.open(et).convert("RGB") if et else kare(g)
        kareler.append((_dikey_zemin(im, y=490).resize((W, H), Image.LANCZOS), 2.2))
    kareler.append((Image.open(kapak).convert("RGB").resize((W, H), Image.LANCZOS), 3.5))
    gecici = hedef.with_name(f"_tmp_{os.getpid()}_{threading.get_ident()}.mp4")
    komut = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
             "-x264-params", "threads=1:rc-lookahead=8:sync-lookahead=0", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(gecici)]
    p = subprocess.Popen(komut, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for i, (im, sure) in enumerate(kareler):
            sonraki = kareler[i + 1][0] if i + 1 < len(kareler) else None
            n = int(sure * FPS); ng = int(GECIS * FPS) if sonraki is not None else 0
            ham = im.tobytes()
            for _ in range(n - ng):
                p.stdin.write(ham)
            for j in range(ng):  # yumusak gecis
                p.stdin.write(Image.blend(im, sonraki, (j + 1) / (ng + 1)).tobytes())
        p.stdin.close()
        if p.wait(timeout=240) != 0:
            raise RuntimeError("Video oluşturulamadı: " + p.stderr.read().decode(errors="ignore")[-300:])
    except Exception:
        p.kill()
        gecici.unlink(missing_ok=True)
        raise
    os.replace(gecici, hedef)
    return hedef


def karusel(k, magaza, n=6):
    """Instagram karuseli icin ilk n gorsel: 1080x1080 JPEG (numaralilar etiketli)."""
    from etiket import kare
    k = Path(k)
    stil = magaza.get("etiket")
    sonuc = []
    liste = urunler.gorseller(k)
    meta = urunler.json_oku(k / urunler.META_DOSYASI) or {}
    if meta.get("ig_numarali"):  # urun ayari: Instagram'a sadece numarali gorseller (1.png, 2.png...)
        liste = [g for g in liste if urunler.gorsel_numarasi(g) is not None] or liste
    for i, g in enumerate(liste[:n]):
        hedef = k / f"_ig{i}.jpg"
        et = urunler.etiketli_gorsel(g, stil) if stil else None
        kaynak = Path(et) if et else g
        if not (hedef.exists() and hedef.stat().st_mtime >= kaynak.stat().st_mtime):
            im = Image.open(kaynak).convert("RGB") if et else kare(g)
            _kaydet(im.resize((1080, 1080), Image.LANCZOS), hedef)
        sonuc.append(hedef)
    return sonuc
