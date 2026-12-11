"""Instagram gonderi hazirligi: urun basina 1080x1080 gorsel, aciklama ve hashtag'ler."""
import re
from datetime import datetime
from pathlib import Path

from PIL import Image

import urunler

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
        baslik=_kisa_baslik(urun.get("baslik")),
        kullanici=f" @{kul}" if kul else "",
        hashtagler=" ".join(hashtagler(urun.get("etiketler"), magaza.get("hashtag"))),
    )


def gonderi(k, magaza):
    k = Path(k)
    urun = urunler.json_oku(k / urunler.URUN_DOSYASI) or {}
    kayit = urunler.json_oku(k / DOSYA) or {}
    metin = kayit.get("metin") or taslak_metin(urun, magaza)
    return {"metin": metin, "paylasildi": kayit.get("paylasildi"),
            "karakter": len(metin), "hashtag": len(re.findall(r"#\w+", metin))}


def kaydet(k, metin=None, paylasildi=None):
    f = Path(k) / DOSYA
    kayit = urunler.json_oku(f) or {}
    if metin is not None:
        kayit["metin"] = metin[:2200]
    if paylasildi is not None:
        kayit["paylasildi"] = datetime.now().isoformat(timespec="minutes") if paylasildi else None
    urunler.json_yaz(f, kayit)
    return kayit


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
        im.save(hedef, "JPEG", quality=92)
    return hedef
