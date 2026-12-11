"""Etsy Open API v3: OAuth2 (PKCE) ve listing islemleri."""
import base64
import hashlib
import os
import secrets
import time
import urllib.parse
from pathlib import Path

import requests

import veri

API = "https://api.etsy.com/v3/application"
TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"
AUTH_URL = "https://www.etsy.com/oauth/connect"
BASE_URL = (os.environ.get("BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "http://localhost:3003").rstrip("/")
REDIRECT_URI = BASE_URL + "/oauth/callback"
SCOPES = "listings_r listings_w shops_r profile_r"


class EtsyHata(Exception):
    pass


# ---------------------------------------------------------------- OAuth

def onay_adresi(keystring):
    """(url, state, verifier) dondurur."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    params = {
        "response_type": "code", "redirect_uri": REDIRECT_URI, "scope": SCOPES,
        "client_id": keystring, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(params), state, verifier


def kodu_tokena_cevir(magaza_adi, kod, verifier):
    m = veri.magaza(magaza_adi)
    r = requests.post(TOKEN_URL, data={
        "grant_type": "authorization_code", "client_id": m["keystring"],
        "redirect_uri": REDIRECT_URI, "code": kod, "code_verifier": verifier,
    }, timeout=30)
    if r.status_code != 200:
        raise EtsyHata(f"Etsy bağlantısı kurulamadı ({r.status_code}): {r.text}")
    _token_kaydet(magaza_adi, r.json())
    istemci = EtsyMagaza(magaza_adi)
    me = istemci._istek("GET", "/users/me")
    shop = istemci._istek("GET", f"/shops/{me['shop_id']}")
    veri.magaza_guncelle(magaza_adi, shop_id=me["shop_id"], shop_adi=shop.get("shop_name"))
    return shop.get("shop_name")


def _token_kaydet(magaza_adi, tok):
    alan = {"access_token": tok["access_token"],
            "expires_at": time.time() + int(tok.get("expires_in", 3600)) - 60}
    if tok.get("refresh_token"):
        alan["refresh_token"] = tok["refresh_token"]
    veri.magaza_guncelle(magaza_adi, **alan)


# ---------------------------------------------------------------- istemci

class EtsyMagaza:
    def __init__(self, magaza_adi):
        self.ad = magaza_adi
        m = veri.magaza(magaza_adi)
        if not m.get("refresh_token"):
            raise EtsyHata(f"'{magaza_adi}' henüz Etsy'ye bağlı değil. Mağazalar sayfasından 'Etsy'ye bağla'ya bas.")
        self.m = m

    def _yenile(self):
        r = requests.post(TOKEN_URL, data={
            "grant_type": "refresh_token", "client_id": self.m["keystring"],
            "refresh_token": self.m["refresh_token"],
        }, timeout=30)
        if r.status_code != 200:
            raise EtsyHata("Etsy bağlantısının süresi dolmuş. Mağazalar sayfasından 'Yeniden bağla'ya bas. "
                           f"({r.status_code}: {r.text})")
        _token_kaydet(self.ad, r.json())
        self.m = veri.magaza(self.ad)

    def _istek(self, method, path, **kw):
        if time.time() > (self.m.get("expires_at") or 0):
            self._yenile()
        r = None
        for deneme in range(4):
            headers = {"x-api-key": f"{self.m['keystring']}:{self.m['shared_secret']}",
                       "Authorization": f"Bearer {self.m['access_token']}"}
            r = requests.request(method, API + path, headers=headers, timeout=120, **kw)
            if r.status_code == 401 and deneme == 0:
                self._yenile(); continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 * (deneme + 1)); continue
            if r.status_code >= 400:
                raise EtsyHata(f"Etsy {r.status_code} hatası: {r.text}")
            return r.json() if r.content else {}
        raise EtsyHata(f"Etsy tekrar denemelere rağmen cevap vermedi ({r.status_code}): {r.text}")

    @property
    def shop_id(self):
        return self.m["shop_id"]

    def kategori_id(self):
        if self.m.get("taxonomy_id"):
            return self.m["taxonomy_id"]
        ad = (self.m.get("kategori") or "3D Printer Files").strip()
        onbellek = self.m.get("taxonomy") or {}
        if ad in onbellek:
            return onbellek[ad]
        data = self._istek("GET", "/seller-taxonomy/nodes")
        bulunan = []

        def gez(nodes):
            for n in nodes:
                if n["name"].strip().lower() == ad.lower():
                    bulunan.append(n["id"])
                gez(n.get("children") or [])
        gez(data.get("results", []))
        if not bulunan:
            raise EtsyHata(f"'{ad}' adlı Etsy kategorisi bulunamadı. Mağaza ayarlarından kategori adını kontrol et.")
        onbellek[ad] = bulunan[0]
        veri.magaza_guncelle(self.ad, taxonomy=onbellek)
        return bulunan[0]

    def draft_olustur(self, baslik, aciklama, fiyat, adet, etiketler, taxonomy_id):
        veri_ = {
            "quantity": int(adet), "title": baslik, "description": aciklama,
            "price": f"{float(fiyat):.2f}", "who_made": "i_did", "when_made": "made_to_order",
            "taxonomy_id": taxonomy_id, "type": "download", "is_supply": "false",
            "should_auto_renew": "true" if self.m.get("otomatik_yenile", True) else "false",
        }
        if etiketler:
            veri_["tags"] = ",".join(etiketler)
        return self._istek("POST", f"/shops/{self.shop_id}/listings", data=veri_)

    def listing_guncelle(self, listing_id, baslik, etiketler):
        veri_ = {"title": baslik}
        if etiketler:
            veri_["tags"] = ",".join(etiketler)
        return self._istek("PATCH", f"/shops/{self.shop_id}/listings/{listing_id}", data=veri_)

    def listing_oku(self, listing_id):
        return self._istek("GET", f"/listings/{listing_id}")

    def aktif_listingler(self, limit=10):
        return self._istek("GET", f"/shops/{self.shop_id}/listings/active", params={"limit": limit}).get("results", [])

    def aciklama_guncelle(self, listing_id, aciklama):
        return self._istek("PATCH", f"/shops/{self.shop_id}/listings/{listing_id}", data={"description": aciklama})

    def gorselleri_oku(self, listing_id):
        return self._istek("GET", f"/listings/{listing_id}/images").get("results", [])

    def gorsel_sil(self, listing_id, gorsel_id):
        return self._istek("DELETE", f"/shops/{self.shop_id}/listings/{listing_id}/images/{gorsel_id}")

    def gorsel_yukle(self, listing_id, yol, sira):
        with open(yol, "rb") as fh:
            return self._istek("POST", f"/shops/{self.shop_id}/listings/{listing_id}/images",
                               files={"image": (Path(yol).name, fh)}, data={"rank": sira})

    def dosya_yukle(self, listing_id, yol, sira):
        import mimetypes
        ad = Path(yol).name
        tur = mimetypes.guess_type(ad)[0] or "application/octet-stream"
        son_hata = None
        for bekle in (0, 4, 10):
            time.sleep(bekle)
            try:
                with open(yol, "rb") as fh:
                    return self._istek("POST", f"/shops/{self.shop_id}/listings/{listing_id}/files",
                                       files={"file": (ad, fh, tur)},
                                       data={"name": ad, "rank": sira})
            except EtsyHata as e:
                son_hata = e
        raise son_hata
