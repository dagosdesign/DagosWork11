"""Ana gorsele magaza etiketi basar.

- 3dgs    : beyaz + lacivert + mercan teknik kart (Montserrat) -> 3Dgs Studio
- hudarus : turuncu + krem kose haplari (Poppins)           -> 3D Hudarus

Etiketler modelin olmadigi koselere yerlesir; modele degecekse o etiket konmaz.
"""
import os
import threading
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
S = 2000
KENAR = 70        # gorsel kenarindan bosluk
UST_ALT = 250     # Etsy arama kucuk gorselinin (4:3) kirpmadigi alan


def F(ad, boy, var=None):
    f = ImageFont.truetype(os.path.join(FONT_DIR, ad), boy)
    if var:
        f.set_variation_by_name(var)
    return f


def kare(src):
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    w, h = im.size; s = min(w, h)
    return im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize((S, S), Image.LANCZOS)


# ---------------------------------------------------------------- model algilama
def model_maskesi(im, n=250):
    """Modelin kapladigi alan (1) / bos zemin (0): kenar + arka plandan renk farki."""
    k = np.asarray(im.resize((n, n), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)
    g = k.mean(axis=2)
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1])); gy = np.abs(np.diff(g, axis=0, prepend=g[:1, :]))
    kenar = np.hypot(gx, gy)
    m_kenar = kenar > max(10.0, float(np.percentile(kenar, 75)) * 2.2)
    serit = np.concatenate([k[:6].reshape(-1, 3), k[-6:].reshape(-1, 3), k[:, :6].reshape(-1, 3), k[:, -6:].reshape(-1, 3)])
    orn = serit[np.linspace(0, len(serit) - 1, 48).astype(int)]
    uzak = np.min(np.linalg.norm(k[:, :, None, :] - orn[None, None, :, :], axis=3), axis=2)
    m = ((m_kenar | (uzak > 42)) * 255).astype("uint8")
    mi = Image.fromarray(m).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MaxFilter(7))
    mi = mi.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    return np.asarray(mi, dtype=np.float32) / 255.0


def guvenli_maske(maske, pay_px=40, n=250):
    k = max(3, int(pay_px * n / S) * 2 + 1)
    return np.asarray(Image.fromarray((maske * 255).astype("uint8")).filter(ImageFilter.MaxFilter(k)), dtype=np.float32) / 255


def bos_mu(m, kutu, n=250):
    x0, y0, x1, y1 = [int(v * n / S) for v in kutu]
    return m[max(0, y0):y1 + 1, max(0, x0):x1 + 1].max() < 0.5


def kose_kutulari(w, h):
    xs, xg = KENAR, S - KENAR - w
    yu, ya = UST_ALT, S - UST_ALT - h
    return {"sag_ust": (xg, yu), "sol_ust": (xs, yu), "sag_alt": (xg, ya), "sol_alt": (xs, ya)}


def dondur(liste, n):
    """Kose sirasini n adim dondurur: her gorselde etiket baska koseden baslasin."""
    n %= len(liste)
    return tuple(liste[n:]) + tuple(liste[:n])


def ilk_bos_kose(m, w, h, sira=("sag_ust", "sol_ust", "sag_alt", "sol_alt")):
    kk = kose_kutulari(w, h)
    for k in sira:
        x, y = kk[k]
        if bos_mu(m, (x, y, x + w, y + h)):
            return k, x, y
    return None


def doluluk(m, kutu, n=250):
    x0, y0, x1, y1 = [int(v * n / S) for v in kutu]
    p = m[max(0, y0):y1 + 1, max(0, x0):x1 + 1]
    return float(p.mean()) if p.size else 1.0


def yer_bul(im, w, h, sira):
    """Etiket icin yer: (x, y, olcek). Once kose, sonra koseden iceri kayarak bos yer, sonra kucultup tekrar.
    Hic bos yer yoksa (urun kareyi dolduruyorsa) modele en az degen kose, kucuk olcekte."""
    ham = model_maskesi(im)
    m = guvenli_maske(ham)
    for olc in (1.0, 0.85, 0.72):
        W, H = int(w * olc), int(h * olc)
        kk = kose_kutulari(W, H)
        yer = ilk_bos_kose(m, W, H, sira)
        if yer:
            return yer[1], yer[2], olc
        for kose in sira:                       # koseden iceri kaydir
            x0, y0 = kk[kose]
            dx = -1 if kose.startswith("sag") else 1
            dy = -1 if kose.endswith("alt") else 1
            for adim in range(1, 9):
                for ax, ay in ((adim, 0), (0, adim), (adim, adim)):
                    x, y = x0 + dx * ax * 40, y0 + dy * ay * 40
                    if KENAR <= x <= S - KENAR - W and UST_ALT <= y <= S - UST_ALT - H and bos_mu(m, (x, y, x + W, y + H)):
                        return x, y, olc
    olc = 0.72
    W, H = int(w * olc), int(h * olc)
    kk = kose_kutulari(W, H)
    en_iyi = min(sira, key=lambda k: (round(doluluk(ham, (*kk[k], kk[k][0] + W, kk[k][1] + H)), 2), sira.index(k)))
    x, y = kk[en_iyi]
    return x, y, olc


def sprite_bas(im, sprite, x, y, olc):
    """Tam boy cizilmis etiketi (RGBA) olcekleyip golgesiyle gorsele basar."""
    if olc != 1.0:
        sprite = sprite.resize((int(sprite.width * olc), int(sprite.height * olc)), Image.LANCZOS)
    im = im.convert("RGBA")
    golge = Image.new("RGBA", im.size, (0, 0, 0, 0))
    golge.paste((0, 0, 0, 60), (x, y + int(8 * olc)), sprite.split()[3].point(lambda a: 255 if a > 10 else 0))
    im = Image.alpha_composite(im, golge.filter(ImageFilter.GaussianBlur(12)))
    katman = Image.new("RGBA", im.size, (0, 0, 0, 0))
    katman.paste(sprite, (x, y), sprite)
    return Image.alpha_composite(im, katman)


# ---------------------------------------------------------------- cizim yardimcilari
def harf_aralikli(d, xy, t, f, renk, ar):
    x, y = xy
    for c in t:
        d.text((x, y), c, font=f, fill=renk); x += d.textlength(c, font=f) + ar


def genislik(d, t, f, ar=0):
    return sum(d.textlength(c, font=f) for c in t) + ar * (len(t) - 1) if ar else d.textlength(t, font=f)


def golge_ekle(taban, sekil, bulanik=12, opak=60, kay=(0, 8)):
    g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sekil(ImageDraw.Draw(g), kay, (0, 0, 0, opak))
    return Image.alpha_composite(taban, g.filter(ImageFilter.GaussianBlur(bulanik)))


# ---------------------------------------------------------------- 3Dgs Studio: teknik kart
def dgs_etiketi(im, sira=0):
    zemin, vurgu, ust, ana = (255, 255, 255, 242), (18, 38, 74), (120, 130, 150), (18, 38, 74)
    serit, alt = (232, 93, 78), (232, 93, 78)
    f1, f2, f3 = F("Montserrat.ttf", 22, "Medium"), F("Montserrat.ttf", 52, "ExtraBold"), F("Montserrat.ttf", 23, "Bold")
    olc = ImageDraw.Draw(im)
    W = int(max(olc.textlength("STL + 3MF", font=f2), genislik(olc, "DIGITAL DOWNLOAD", f3, 3),
                genislik(olc, "FILE FORMAT", f1, 3)) + 92)
    H = 178
    gx, gy, olc = yer_bul(im, W, H, dondur(("sag_ust", "sol_alt", "sol_ust", "sag_alt"), sira))
    sp = Image.new("RGBA", (W + 1, H + 1), (0, 0, 0, 0))
    x = y = 0
    d = ImageDraw.Draw(sp)
    d.rectangle((x, y, x + W, y + H), fill=zemin, outline=vurgu, width=3)
    d.rectangle((x, y, x + 12, y + H), fill=serit)
    harf_aralikli(d, (x + 40, y + 17), "FILE FORMAT", f1, ust, 3)
    d.text((x + 38, y + 40), "STL + 3MF", font=f2, fill=ana)
    d.line((x + 40, y + 120, x + W - 28, y + 120), fill=vurgu + (110,), width=2)
    harf_aralikli(d, (x + 40, y + 131), "DIGITAL DOWNLOAD", f3, alt, 3)
    return sprite_bas(im, sp, gx, gy, olc).convert("RGB")


# ---------------------------------------------------------------- 3D Hudarus: turuncu kose haplari
def _hap_olc(d, metin, f, ar, ikon, ph):
    return int(genislik(d, metin, f, ar) + ph + (int(ph * 0.55) if ikon else 0)), ph


def _hap(d, x, y, metin, f, zemin, yazi, ar, ikon, ph, cerceve=None):
    pad = int(ph * 0.5); iw = int(ph * 0.55) if ikon else 0
    W = int(genislik(d, metin, f, ar) + pad * 2 + iw)
    d.rounded_rectangle((x, y, x + W, y + ph), ph // 2, fill=zemin, outline=cerceve, width=3 if cerceve else 0)
    if ikon:
        cx, cy, s = x + pad + iw * 0.35, y + ph / 2, ph * 0.2
        d.line((cx, cy - s * 1.1, cx, cy + s * 0.4), fill=yazi, width=max(3, int(ph * 0.07)))
        d.polygon([(cx - s * 0.8, cy - s * 0.05), (cx + s * 0.8, cy - s * 0.05), (cx, cy + s * 0.85)], fill=yazi)
        d.line((cx - s, cy + s * 1.25, cx + s, cy + s * 1.25), fill=yazi, width=max(3, int(ph * 0.06)))
    harf_aralikli(d, (x + pad + iw, y + (ph - f.size) / 2 - f.size * 0.12), metin, f, yazi, ar)


def hudarus_etiketi(im, sira=0):
    tur, krem, koyu = (232, 96, 52, 255), (255, 246, 236), (43, 30, 24)
    m = guvenli_maske(model_maskesi(im))
    d = ImageDraw.Draw(im)
    fa, fc = F("Poppins-Bold.ttf", 36), F("Poppins-Medium.ttf", 28)
    wa, ha = _hap_olc(d, "DIGITAL FILE", fa, 3, True, 78)
    wb, hb = _hap_olc(d, "STL + 3MF", fa, 2, False, 78)
    wc, hc = _hap_olc(d, "NOT A PHYSICAL ITEM", fc, 2, False, 58)
    GW, GH = max(wa, wb), ha + 14 + hb
    sira_a = dondur(("sol_ust", "sag_alt", "sag_ust", "sol_alt"), sira)
    yerA = ilk_bos_kose(m, GW, GH, sira_a)
    if not yerA:  # urun kareyi dolduruyor: iki hap kayarak/kuculerek yerlestirilir, ucuncu hap atlanir
        gx, gy, olc = yer_bul(im, GW, GH, sira_a)
        sagda = gx + GW * olc / 2 > S / 2
        sp = Image.new("RGBA", (GW + 1, GH + 1), (0, 0, 0, 0))
        d = ImageDraw.Draw(sp)
        _hap(d, GW - wa if sagda else 0, 0, "DIGITAL FILE", fa, tur, krem, 3, True, 78)
        _hap(d, GW - wb if sagda else 0, ha + 14, "STL + 3MF", fa, krem + (255,), koyu, 2, False, 78, tur)
        return sprite_bas(im, sp, gx, gy, olc).convert("RGB")
    kA, xA, yA = yerA
    karsi = {"sol_ust": ("sag_alt", "sag_ust", "sol_alt"), "sag_ust": ("sol_alt", "sol_ust", "sag_alt"),
             "sol_alt": ("sag_ust", "sag_alt", "sol_ust"), "sag_alt": ("sol_ust", "sol_alt", "sag_ust")}[kA]
    yerC = ilk_bos_kose(m, wc, hc, karsi)
    sagda = kA.startswith("sag")
    xa = xA + (GW - wa if sagda else 0); xb = xA + (GW - wb if sagda else 0); yb = yA + ha + 14
    kutular = [(xa, yA, xa + wa, yA + ha, ha // 2), (xb, yb, xb + wb, yb + hb, hb // 2)]
    if yerC:
        kutular.append((yerC[1], yerC[2], yerC[1] + wc, yerC[2] + hc, hc // 2))
    im = im.convert("RGBA")
    for (x0, y0, x1, y1, r) in kutular:
        im = golge_ekle(im, lambda dd, k, c, x0=x0, y0=y0, x1=x1, y1=y1, r=r:
                        dd.rounded_rectangle((x0 + k[0], y0 + k[1], x1 + k[0], y1 + k[1]), r, fill=c), 10, 55, (0, 6))
    d = ImageDraw.Draw(im)
    _hap(d, xa, yA, "DIGITAL FILE", fa, tur, krem, 3, True, 78)
    _hap(d, xb, yb, "STL + 3MF", fa, krem + (255,), koyu, 2, False, 78, tur)
    if yerC:
        _hap(d, yerC[1], yerC[2], "NOT A PHYSICAL ITEM", fc, krem + (225,), koyu, 2, False, 58)
    return im.convert("RGB")


# ---------------------------------------------------------------- 3D Maker Studio: krem kart (yalnizca ana gorsel)
def maker_etiketi(im, sira=0):
    """Kemer: fildisi zemin, koyu altin yazi, altin ince cerceve (kapanis gorseliyle uyumlu)."""
    zemin, yazi, cizgi, K = (250, 246, 236, 248), (110, 84, 40), (190, 150, 80), 3
    pfi = ImageFont.truetype(os.path.join(FONT_DIR, "PlayfairDisplay-Italic.ttf"), 52 * K)
    ms1, ms2 = F("Montserrat.ttf", 34 * K, "Bold"), F("Montserrat.ttf", 20 * K, "SemiBold")
    W0, H0 = 330, 380
    gx, gy, olc = yer_bul(im, W0, H0, ("sol_ust", "sag_ust", "sol_alt", "sag_alt"))
    W, H = W0 * K, H0 * K
    sp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sp)
    d.rectangle((0, W // 2, W, H), fill=zemin); d.pieslice((0, 0, W, W), 180, 360, fill=zemin)
    m = 14 * K
    d.arc((m, m, W - m, W - m), 180, 360, fill=cizgi, width=2 * K)
    for xy in ((m, W // 2, m, H - m), (W - m, W // 2, W - m, H - m), (m, H - m, W - m, H - m)):
        d.line(xy, fill=cizgi, width=2 * K)
    def ort(y, t, f, ar=0):
        w = genislik(d, t, f, ar)
        if ar: harf_aralikli(d, ((W - w) / 2, y), t, f, yazi, ar)
        else: d.text(((W - w) / 2, y), t, font=f, fill=yazi)
    ort(78 * K, "Digital", pfi); ort(140 * K, "Download", pfi)
    d.line((W / 2 - 40 * K, 222 * K, W / 2 + 40 * K, 222 * K), fill=cizgi, width=2 * K)
    ort(246 * K, "STL + 3MF", ms1, 4 * K); ort(298 * K, "FILE", ms2, 10 * K)
    sp = sp.resize((W0, H0), Image.LANCZOS)
    return sprite_bas(im, sp, gx, gy, olc).convert("RGB")


ETIKETLER = {"3dgs": dgs_etiketi, "hudarus": hudarus_etiketi, "maker": maker_etiketi}
SADECE_ANA = {"maker"}


def kareye_yakin(src, tolerans=0.1):
    w, h = Image.open(src).size
    return abs(w / h - 1) <= tolerans


def etiketle(src, stil, hedef, sira=0):
    hedef = str(hedef)
    gecici = os.path.join(os.path.dirname(hedef), f"_tmp_{os.getpid()}_{threading.get_ident()}_{os.path.basename(hedef)}")
    ETIKETLER[stil](kare(src), sira).save(gecici, "JPEG", quality=93)
    os.replace(gecici, hedef)  # yarim dosya okunmasin
