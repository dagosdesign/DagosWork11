"""Cults3D GraphQL API: urunu (creation) gorselleri ve STL/3MF dosyalariyla olusturur.

Kimlik: https://cults3d.com/en/api/keys adresinden alinan API anahtari,
Authorization: Basic base64(kullanici_adi:api_anahtari).
Cults dosyalari ve gorselleri bizim verdigimiz herkese acik linklerden kendisi indirir.
"""
import base64
import time

import requests

URL = "https://cults3d.com/graphql"
_arg_onbellek = {}


class CultsHata(RuntimeError):
    pass


def _baslik(kullanici, anahtar):
    jeton = base64.b64encode(f"{kullanici}:{anahtar}".encode()).decode()
    return {"Authorization": f"Basic {jeton}", "User-Agent": "Atolye GraphQL client",
            "Content-Type": "application/json"}


def sorgu(kullanici, anahtar, q, degiskenler=None, deneme=3):
    if not kullanici or not anahtar:
        raise CultsHata("Cults3D kullanıcı adı ve API anahtarı girilmemiş (Mağazalar sayfası).")
    for i in range(deneme):
        r = requests.post(URL, json={"query": q, "variables": degiskenler or {}},
                          headers=_baslik(kullanici, anahtar), timeout=120)
        if r.status_code in (429, 502, 503, 504) and i < deneme - 1:
            time.sleep(3 * (i + 1)); continue
        if r.status_code == 401:
            raise CultsHata("Cults3D kullanıcı adı ya da API anahtarı hatalı.")
        if r.status_code >= 400:
            raise CultsHata(f"Cults3D HTTP {r.status_code}: {r.text[:300]}")
        v = r.json()
        if v.get("errors"):
            raise CultsHata("Cults3D: " + "; ".join(e.get("message", "") for e in v["errors"])[:500])
        return v.get("data") or {}
    raise CultsHata("Cults3D yanıt vermedi.")


def hesap(kullanici, anahtar):
    """Baglanti testi: hesap ve kategoriler."""
    try:
        d = sorgu(kullanici, anahtar, "{ categories { id name(locale: EN) children { id name(locale: EN) } } }")
    except CultsHata:
        d = sorgu(kullanici, anahtar, "{ categories { id name(locale: EN) } }")
    return {"kategoriler": d.get("categories") or []}


def _arguman_adlari(kullanici, anahtar):
    """createCreation'in kabul ettigi argumanlar (API degisirse diye canli okunur)."""
    if "createCreation" not in _arg_onbellek:
        d = sorgu(kullanici, anahtar, """{ __schema { mutationType { name fields { name args { name
              type { kind name ofType { kind name ofType { kind name ofType { kind name } } } } } } } } }""")
        mt = ((d.get("__schema") or {}).get("mutationType") or {})
        alanlar = {f["name"]: f["args"] for f in mt.get("fields") or []}
        _arg_onbellek["_mutasyonlar"] = sorted(alanlar)
        _arg_onbellek["_detay"] = alanlar.get("createCreation") or []
        _arg_onbellek["_guncelle"] = alanlar.get("updateCreation") or []
        _arg_onbellek["createCreation"] = {a["name"] for a in _arg_onbellek["_detay"]}
    return _arg_onbellek["createCreation"]


def _tip(t):
    if not t:
        return ""
    if t.get("kind") == "NON_NULL":
        return _tip(t.get("ofType")) + "!"
    if t.get("kind") == "LIST":
        return "[" + _tip(t.get("ofType")) + "]"
    return t.get("name") or ""


def sema(kullanici, anahtar):
    _arg_onbellek.clear()
    _arguman_adlari(kullanici, anahtar)
    enumlar = {}
    for ad in ("CreationVisibilityEnum", "CurrencyEnum"):
        try:
            d = sorgu(kullanici, anahtar, '{ __type(name: "%s") { enumValues { name description } } }' % ad)
            enumlar[ad] = [(e["name"], e.get("description")) for e in (d.get("__type") or {}).get("enumValues") or []]
        except CultsHata:
            pass
    return {"mutasyonlar": _arg_onbellek.get("_mutasyonlar"), "enumlar": enumlar,
            "createCreation": {a["name"]: _tip(a["type"]) for a in _arg_onbellek.get("_detay") or []},
            "updateCreation": {a["name"]: _tip(a["type"]) for a in _arg_onbellek.get("_guncelle") or []}}


def _gql(v):
    """Python degerini GraphQL literaline cevirir (enum'lar Enum sinifiyla)."""
    if isinstance(v, Enum):
        return v.ad
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_gql(x) for x in v) + "]"
    import json
    return json.dumps(str(v), ensure_ascii=False)


class Enum:
    def __init__(self, ad):
        self.ad = ad


def creation_olustur(kullanici, anahtar, ad, aciklama, gorsel_linkleri, dosya_linkleri,
                     kategori_id, fiyat, etiketler=None, alt_kategoriler=None, gorunurluk=None):
    if not dosya_linkleri:
        raise CultsHata("Cults3D için klasörde STL / 3MF / ZIP dosyası olmalı.")
    if not kategori_id:
        raise CultsHata("Cults3D kategorisi seçilmemiş (Mağazalar sayfası).")
    izinli = _arguman_adlari(kullanici, anahtar)
    arg = {
        "name": ad[:250], "description": aciklama, "locale": Enum("EN"),
        "imageUrls": gorsel_linkleri[:10], "fileUrls": dosya_linkleri[:10],
        "categoryId": kategori_id, "downloadPrice": float(fiyat), "currency": Enum("USD"),
    }
    if alt_kategoriler:
        arg["subCategoryIds"] = alt_kategoriler
    if etiketler:
        arg["tagNames"] = etiketler[:20]
    if gorunurluk:
        arg["visibility"] = Enum(gorunurluk)
    if izinli:
        arg = {k: v for k, v in arg.items() if k in izinli}
    govde = ", ".join(f"{k}: {_gql(v)}" for k, v in arg.items())
    d = sorgu(kullanici, anahtar, f"mutation {{ createCreation({govde}) {{ creation {{ url(locale: EN) }} errors }} }}")
    s = d.get("createCreation") or {}
    if s.get("errors"):
        raise CultsHata("Cults3D: " + "; ".join(map(str, s["errors"]))[:500])
    url = (s.get("creation") or {}).get("url")
    if not url:
        raise CultsHata("Cults3D ürünü oluşturmadı (yanıtta link yok).")
    return url


def kendi_creation_bul(kullanici, anahtar, url=None, ad=None):
    """Hesaptaki (kapali olanlar dahil) urunler arasinda slug ya da adla arar: {id, slug, name, url}."""
    slug = (url or "").rstrip("/").split("/")[-1]
    d = sorgu(kullanici, anahtar, "{ myself { creationsBatch(limit: 60) { results { id slug name(locale: EN) url(locale: EN) } } } }")
    for c in ((d.get("myself") or {}).get("creationsBatch") or {}).get("results") or []:
        if (slug and c.get("slug") == slug) or (ad and (c.get("name") or "").strip().lower() == ad.strip().lower()):
            return c
    return None


def creation_adini_guncelle(kullanici, anahtar, url, ad):
    """Cults'taki urunun adini degistirir. url: createCreation'in dondurdugu link."""
    c = kendi_creation_bul(kullanici, anahtar, url=url, ad=ad)
    cid = (c or {}).get("id")
    if not cid:
        raise CultsHata("Cults3D'de ürün bulunamadı.")
    d = sorgu(kullanici, anahtar,
              "mutation { updateCreation(id: %s, locale: EN, name: %s) { errors } }" % (_gql(cid), _gql(ad[:250])))
    s = d.get("updateCreation") or {}
    if s.get("errors"):
        raise CultsHata("Cults3D: " + "; ".join(map(str, s["errors"]))[:500])
    yeni = kendi_creation_bul(kullanici, anahtar, ad=ad) or c
    return yeni.get("url") or url


def creation_guncelle(kullanici, anahtar, url, ad, **alanlar):
    """Cults'taki urunun alanlarini (ornegin description) gunceller."""
    c = kendi_creation_bul(kullanici, anahtar, url=url, ad=ad)
    if not c:
        raise CultsHata("Cults3D'de ürün bulunamadı.")
    govde = ", ".join(f"{k}: {_gql(v)}" for k, v in alanlar.items())
    d = sorgu(kullanici, anahtar, "mutation { updateCreation(id: %s, locale: EN, %s) { errors } }" % (_gql(c["id"]), govde))
    s = d.get("updateCreation") or {}
    if s.get("errors"):
        raise CultsHata("Cults3D: " + "; ".join(map(str, s["errors"]))[:500])
    return c["id"]
