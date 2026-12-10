"""Urun gorsellerinden Etsy basligi ve 13 etiket uretir (OpenAI)."""
import base64
import io
import json
import re

from PIL import Image

KURAL_KARAKTERLER = "%:&+"

TALIMAT = """You write Etsy SEO copy for a shop that sells DIGITAL 3D printable model files (STL/3MF), not physical items.
Look at the product images and the folder name, then return JSON:
{"title": "...", "tags": ["...", ...]}

Title rules:
- At most 140 characters, aim for 110-138.
- Start with the most searched phrase for the object, then include "STL File" and "3D Print" naturally.
- Comma-separated keyword phrases, Title Case, no emojis, no quotes.
- Do NOT use the characters % : & +
- Mention the occasion/theme if obvious (e.g. Christmas, Halloween, Mother's Day).

Tag rules:
- Exactly 13 tags, each at most 20 characters including spaces, lowercase.
- No duplicates, no single generic words like "gift" or "stl" alone.
- Mix: object name, object + stl, theme/occasion, use (decor, jewelry, ornament...), "3d print ..." phrases.
- Only letters, numbers and spaces.
"""


def _gorsel_b64(yol, max_kenar=768):
    im = Image.open(yol).convert("RGB")
    im.thumbnail((max_kenar, max_kenar))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def temizle(baslik, etiketler):
    """Etsy kurallarina uymayan baslik/etiketleri duzeltir."""
    baslik = re.sub(r"\s+", " ", baslik).strip().strip('"')
    for ch in KURAL_KARAKTERLER:
        # her ozel karakter en fazla bir kez kullanilabilir
        ilk = baslik.find(ch)
        if ilk != -1:
            baslik = baslik[:ilk + 1] + baslik[ilk + 1:].replace(ch, "")
    baslik = re.sub(r"\s+", " ", baslik)
    baslik = re.sub(r"\s+,", ",", baslik).strip(" ,")
    if len(baslik) > 140:
        kes = baslik[:140]
        baslik = kes[:kes.rfind(",")] if "," in kes else kes
        baslik = baslik.strip(" ,")

    temiz, gorulen = [], set()
    for t in etiketler:
        t = re.sub(r"[^a-z0-9 ]", "", str(t).lower())
        t = re.sub(r"\s+", " ", t).strip()
        if not t or len(t) > 20 or t in gorulen:
            continue
        gorulen.add(t)
        temiz.append(t)
    return baslik, temiz[:13]


def baslik_etiket_uret(api_key, model, gorseller, klasor_adi):
    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    icerik = [{"type": "text", "text": f"Folder name: {klasor_adi}"}]
    for g in gorseller[:3]:
        icerik.append({"type": "image_url",
                       "image_url": {"url": f"data:image/jpeg;base64,{_gorsel_b64(g)}"}})

    for _ in range(2):
        r = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": TALIMAT},
                      {"role": "user", "content": icerik}],
        )
        veri = json.loads(r.choices[0].message.content)
        baslik, etiketler = temizle(veri.get("title", ""), veri.get("tags", []))
        if baslik and len(etiketler) >= 10:
            return baslik, etiketler
    return baslik, etiketler
