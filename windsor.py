"""Windsor.ai MCP sunucusuna Atolye'den dogrudan baglanti (API anahtari ile).

Instagram gonderi/hikaye ve Pinterest pini, kullanici Atolye'de "Gonder"e bastiginda
burada paylasilir. Protokol: MCP Streamable HTTP (JSON-RPC 2.0), Authorization: Bearer <anahtar>.
"""
import json
import re
import threading
import time

import requests

import veri

URL = "https://mcp.windsor.ai/"
_kilit = threading.Lock()
_oturum = {"id": None, "anahtar": None, "zaman": 0}
_sayac = [10]


class WindsorHata(RuntimeError):
    pass


def anahtar():
    return (veri.oku().get("windsor_api_key") or "").strip()


def _baslik(k, oturum=None):
    h = {"Authorization": f"Bearer {k}", "Content-Type": "application/json",
         "Accept": "application/json, text/event-stream"}
    if oturum:
        h["Mcp-Session-Id"] = oturum
    return h


def _cevap(r, istek_id):
    """JSON ya da SSE cevabindan istek_id'li mesaji cikarir."""
    tur = r.headers.get("content-type", "")
    if "text/event-stream" in tur:
        for satir in r.text.splitlines():
            if satir.startswith("data:"):
                try:
                    m = json.loads(satir[5:].strip())
                except ValueError:
                    continue
                if m.get("id") == istek_id:
                    return m
        raise WindsorHata("Windsor cevabı okunamadı.")
    return r.json() if r.content else {}


def _yeni_oturum(k):
    r = requests.post(URL, headers=_baslik(k), timeout=60, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "atolye", "version": "1.0"}}})
    if r.status_code == 401:
        raise WindsorHata("Windsor API anahtarı geçersiz (Ayarlar sayfası).")
    if r.status_code >= 400:
        raise WindsorHata(f"Windsor bağlantı hatası {r.status_code}: {r.text[:300]}")
    oturum = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
    _cevap(r, 1)
    requests.post(URL, headers=_baslik(k, oturum), timeout=30,
                  json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    _oturum.update(id=oturum, anahtar=k, zaman=time.time())
    return oturum


def arac(ad, argumanlar, deneme=2):
    """Windsor MCP aracini cagirir, metin sonucunu dondurur."""
    k = anahtar()
    if not k:
        raise WindsorHata("Windsor API anahtarı girilmemiş (Ayarlar sayfası).")
    with _kilit:
        for i in range(deneme):
            if not _oturum["id"] or _oturum["anahtar"] != k or time.time() - _oturum["zaman"] > 1800:
                _yeni_oturum(k)
            _sayac[0] += 1
            iid = _sayac[0]
            r = requests.post(URL, headers=_baslik(k, _oturum["id"]), timeout=300, json={
                "jsonrpc": "2.0", "id": iid, "method": "tools/call",
                "params": {"name": ad, "arguments": argumanlar}})
            if r.status_code in (400, 404) and i < deneme - 1:   # oturum dusmus olabilir
                _oturum["id"] = None
                continue
            if r.status_code == 401:
                raise WindsorHata("Windsor API anahtarı geçersiz (Ayarlar sayfası).")
            if r.status_code >= 400:
                raise WindsorHata(f"Windsor {r.status_code}: {r.text[:300]}")
            m = _cevap(r, iid)
            if m.get("error"):
                raise WindsorHata("Windsor: " + str(m["error"].get("message") or m["error"])[:400])
            sonuc = m.get("result") or {}
            metin = "\n".join(c.get("text", "") for c in sonuc.get("content") or [] if c.get("type") == "text")
            if sonuc.get("isError"):
                raise WindsorHata("Windsor: " + metin[:400])
            return metin
    raise WindsorHata("Windsor yanıt vermedi.")


def _json(metin):
    try:
        return json.loads(metin)
    except ValueError:
        return None


def baglantilar():
    """Bagli hesaplar: {connector: [ {id, name}, ... ]}"""
    v = _json(arac("get_connectors", {"include_options": False})) or []
    return {c["id"]: c.get("accounts") or [] for c in v if c.get("accounts")}


def hesap_bul(baglanti, connector, ad):
    hesaplar = baglanti.get(connector) or []
    ad = (ad or "").strip().lstrip("@").lower()
    for h in hesaplar:
        if ad and ad in (str(h.get("id", "")).lower(), str(h.get("name", "")).lower()):
            return h["id"]
    if len(hesaplar) == 1:
        return hesaplar[0]["id"]
    return None


def eylem(connector, action, account, params):
    return arac("execute_action", {"connector": connector, "action": action, "account": account, "params": params})


def medya_id(metin):
    m = re.search(r"(?:Media id|Pin)\s*:?\s*(\d{6,})", metin or "", re.I) or re.search(r"(\d{9,})", metin or "")
    return m.group(1) if m else None


def panolar(account):
    """Pinterest panolari [{board_id, board_name}] (get_data uzun surebilir: bekleyerek tekrar sorar)."""
    arg = {"connector": "pinterest_organic", "fields": ["board_id", "board_name"], "accounts": [account]}
    for _ in range(12):
        v = _json(arac("get_data", arg)) or {}
        if v.get("status") == "done" or v.get("data"):
            return v.get("data") or []
        time.sleep(5)
    return []


BOS = {"3d", "models", "model", "the", "and", "for", "-", "a", "z", "holder", "stand", "box", "set", "decor"}
ESANLAM = {"office": ["desk", "pen", "pencil", "organizer", "office"], "christmas": ["christmas", "xmas", "santa", "reindeer", "snowman"],
           "halloween": ["halloween", "spooky", "ghost", "pumpkin", "witch", "skull"], "letters": ["letter", "alphabet", "initial"],
           "decor": ["decor", "vase", "candle", "coaster"]}


def pano_sec(panolar_, metin):
    """Urun adi/etiketlerine en uygun pano. Uygun yoksa Home Decor, o da yoksa ilki."""
    metin = " " + re.sub(r"[^a-z0-9 ]", " ", metin.lower()) + " "
    en_iyi, puan = None, 0
    for p in panolar_:
        ad = re.sub(r"\s*-\s*3d models?\s*$", "", p["board_name"], flags=re.I).lower()
        ad = re.sub(r"[^a-z0-9 ]", " ", ad)
        # cogul ekini at: "Valentines" panosu "valentine" urununu de yakalasin
        kel = [w[:-1] if w.endswith("s") and len(w) > 4 else w for w in ad.split() if w not in BOS and len(w) > 2]
        es = [x for w in kel for x in ESANLAM.get(w, [])] + (ESANLAM["decor"] if "home decor" in ad else [])
        s = (3 if f" {ad.strip()} " in metin else 0) + sum(1 for w in kel if f" {w}" in metin) \
            + sum(1 for w in es if f" {w}" in metin)
        if s > puan:
            en_iyi, puan = p, s
    if not en_iyi:
        en_iyi = next((p for p in panolar_ if "home decor" in p["board_name"].lower()), panolar_[0] if panolar_ else None)
    return en_iyi
