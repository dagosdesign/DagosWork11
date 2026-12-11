"""Uygulama verisi: ayarlar ve magaza baglantilari (data/ klasorunde)."""
import json
import os
import threading
from pathlib import Path

KOK = Path(__file__).parent
DATA = Path(os.environ.get("DATA_DIR") or (KOK / "data"))
URUN_KOK = DATA / "urunler"
AYAR = DATA / "ayarlar.json"
_kilit = threading.Lock()

VARSAYILAN_MAGAZA = {
    "keystring": "", "shared_secret": "",
    "fiyat": 4.0, "adet": 999, "kategori": "3D Printer Files", "taxonomy_id": None,
    "otomatik_yenile": True, "aciklama": "", "etiket": "", "kapanis": "", "instagram": "", "hashtag": "",
    "cults_kullanici": "", "cults_anahtar": "", "cults_kategori": "", "cults_kategori_adi": "", "cults_gorunurluk": "DEACTIVATED", "cults_aciklama": "", "pinterest": "",
    # baglanti bilgileri (uygulama doldurur)
    "access_token": None, "refresh_token": None, "expires_at": 0, "shop_id": None,
    "shop_adi": None, "taxonomy": {},
}


def oku():
    with _kilit:
        if not AYAR.exists():
            return {"openai_api_key": "", "openai_model": "gpt-4o", "magazalar": {}}
        return json.loads(AYAR.read_text(encoding="utf-8"))


def yaz(veri):
    with _kilit:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = AYAR.with_suffix(".tmp")
        tmp.write_text(json.dumps(veri, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(AYAR)


def magaza(ad):
    m = oku()["magazalar"].get(ad)
    if m is None:
        raise KeyError(f"'{ad}' adlı mağaza yok")
    return {**VARSAYILAN_MAGAZA, **m}


def magaza_guncelle(ad, **alanlar):
    v = oku()
    m = {**VARSAYILAN_MAGAZA, **v["magazalar"].get(ad, {})}
    m.update(alanlar)
    v["magazalar"][ad] = m
    yaz(v)
    return m
