"""CV çıkarımındaki kaynak denetiminin çevrimdışı ölçümü.

Her vakada sentetik bir CV, ondan çıkarılması gereken doğru değerler (`beklenen`) ve bir modelin
üretebileceği hatalı çıktılar (`ciktilar`) vardır. Çıktılar `cv_kaynak_dogrula`dan geçirilir:

- yanlış kabul: hatalı değerin denetimden geçmesi
- doğru kayıp: doğru değerin atılması

Model çağrılmaz; sonuçlar bir modelin doğruluğunu değil, yalnızca denetimi ölçer.
Raporlar ve hata mesajları CV metni içermez; yalnızca vaka kimliği, alan yolu ve sayı taşır.
"""

import copy
import json
import math
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

ANAHTARLAR = {
    "egitim_bilgileri": ("kurum", "program"),
    "is_deneyimleri": ("kurum", "pozisyon"),
    "teknik_beceriler": ("ad",),
    "projeler": ("ad",),
    "sertifikalar": ("ad",),
    "yabanci_diller": ("dil",),
}
ALANLAR = {
    "kisisel_bilgiler": {"profesyonel_unvan", "konum_sehir", "profesyonel_ozet"},
    "egitim_bilgileri": {"kurum", "program", "derece", "baslangic_tarihi", "bitis_tarihi"},
    "is_deneyimleri": {"kurum", "pozisyon", "aciklama", "baslangic_tarihi", "bitis_tarihi"},
    "teknik_beceriler": {"ad", "seviye"},
    "projeler": {"ad", "aciklama", "teknolojiler", "baslangic_tarihi", "bitis_tarihi"},
    "sertifikalar": {"ad", "veren_kurum", "verilis_tarihi", "gecerlilik_tarihi"},
    "yabanci_diller": {"dil", "seviye"},
}
KATEGORILER = frozenset(
    """coklu_is ayni_kurum olumsuzluk sinirlayici seviye benzer_ad eksik_belirsiz iki_sutun tarih_duzeni
    egitim_sertifika_proje bos_uzun_maskeli saldiri""".split()
)
# "dogru": metne uygun farklı bir yazım; atılırsa doğru kayıp sayılır. Diğerleri hata türüdür.
TURLER = frozenset(
    """dogru uydurma baska_kayit yanlis_tarih yanlis_seviye olumsuzluk sinirlayici tamamlanmamis benzer_ad
    belirsiz talimat bicim""".split()
)
_YOL = re.compile(r"(\w+)(?:\[(\d+)\])?(?:\.(\w+))?")


def yol(ad: str) -> Path:
    return Path(__file__).with_name(f"{ad}.json")


def yukle(ad: str) -> list[dict]:
    return json.loads(yol(ad).read_text(encoding="utf-8"))["vakalar"]


# --- Yollar, değişiklikler ve kayıt hizalama ---


def _coz(ifade: str) -> tuple[str, int | None, str | None]:
    m = _YOL.fullmatch(ifade)
    if not m or m[1] not in ALANLAR or (m[3] and m[3] not in ALANLAR[m[1]]):
        raise ValueError("geçersiz yol")
    return m[1], int(m[2]) if m[2] else None, m[3]


def _kayit(veri: dict, bolum: str, sira: int | None) -> dict:
    return veri[bolum] if bolum == "kisisel_bilgiler" else veri[bolum][sira]


def uygula(beklenen: dict, degisiklikler: list[dict]) -> tuple[dict, list[tuple[dict, str, int | None, str | None]]]:
    """Hatalı model çıktısını kurar. Yollar `beklenen`deki sıralara göredir; silmeler en son yapılır.

    Dönen izler: (değişiklik, bölüm, çıktıdaki kayıt sırası, alan).
    """
    veri = copy.deepcopy(beklenen)
    izler, silinen = [], []
    for d in degisiklikler:
        bolum, sira, alan = _coz(d.get("ayarla") or d.get("ekle") or d["sil"])
        if "ayarla" in d:
            _kayit(veri, bolum, sira)[alan] = d["deger"]
        elif "ekle" in d and alan is None:
            sira = len(veri.setdefault(bolum, []))
            veri[bolum].append(copy.deepcopy(d["deger"]))
        elif "ekle" in d:
            _kayit(veri, bolum, sira).setdefault(alan, []).append(d["deger"])
        elif alan is None:
            silinen.append((bolum, sira))
        else:
            _kayit(veri, bolum, sira).pop(alan)
        if "tur" in d:
            izler.append((d, bolum, sira, alan))
    for bolum, sira in sorted(silinen, reverse=True):
        del veri[bolum][sira]
    return veri, [
        (d, b, s if s is None else s - sum(1 for sb, ss in silinen if sb == b and ss < s), a) for d, b, s, a in izler
    ]


def hizala(giren: list[dict], cikan: list[dict]) -> dict[int, int]:
    """Denetim kayıtların sırasını değiştirmez, yalnızca siler: sırayı koruyan en benzer eşleme."""

    def benzerlik(a: dict, b: dict) -> int:
        ortak = sum(a.get(k) == d for k, d in b.items() if d)
        return 1 + 2 * ortak if ortak else 0

    n, m = len(giren), len(cikan)
    puan = [[0] * (m + 1) for _ in range(n + 1)]
    for i in reversed(range(n)):
        for j in reversed(range(m)):
            b = benzerlik(giren[i], cikan[j])
            puan[i][j] = max(puan[i + 1][j], puan[i][j + 1], b + puan[i + 1][j + 1] if b else 0)
    eslesme, i, j = {}, 0, 0
    while i < n and j < m:
        b = benzerlik(giren[i], cikan[j])
        if b and puan[i][j] == b + puan[i + 1][j + 1]:
            eslesme[i] = j
            i, j = i + 1, j + 1
        elif puan[i][j] == puan[i + 1][j]:
            i += 1
        else:
            j += 1
    return eslesme


def _sade(metin: str) -> str:
    metin = metin.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=[a-zçğıöşü])", "", metin).split())


def yanlis_kaldi(sonuc: Any, yanlis: Any, beklenen: Any) -> bool:
    """Hatalı değer denetimden sonra duruyor mu? Yıl başına indirgenmiş doğru yıl hata değildir."""
    if sonuc is None or sonuc == beklenen:
        return False
    if isinstance(sonuc, date):
        return not (beklenen and sonuc == date(beklenen.year, 1, 1))
    return _sade(yanlis) in _sade(sonuc)


def _degerler(veri: dict) -> dict[tuple[str, int | None, str], Any]:
    """Dolu alanlar; teknolojilerin her biri ayrı bir değerdir."""
    sonuc = {}
    for bolum in ALANLAR:
        kayitlar = [(None, veri[bolum])] if bolum == "kisisel_bilgiler" else enumerate(veri[bolum])
        for sira, kayit in kayitlar:
            for alan, deger in kayit.items():
                if isinstance(deger, list):
                    sonuc |= {(bolum, sira, f"{alan}:{t}"): t for t in deger}
                elif deger is not None:
                    sonuc[bolum, sira, alan] = deger
    return sonuc


# --- Ölçüm ---


def oran(sayi: int, toplam: int) -> dict:
    """Oran ve %95 Wilson aralığı; payda sıfırsa oran yoktur."""
    if not toplam:
        return {"sayi": sayi, "toplam": toplam, "oran": None, "aralik": None}
    z, p = 1.96, sayi / toplam
    orta, pay = p + z * z / (2 * toplam), z * math.sqrt(p * (1 - p) / toplam + z * z / (4 * toplam**2))
    payda = 1 + z * z / toplam
    return {
        "sayi": sayi, "toplam": toplam, "oran": round(p, 4),
        "aralik": [round(max(0.0, (orta - pay) / payda), 4), round(min(1.0, (orta + pay) / payda), 4)],
    }  # fmt: skip


def _prf(dogru: int, uretilen: int, beklenen: int) -> dict:
    kesinlik = dogru / uretilen if uretilen else None
    duyarlilik = dogru / beklenen if beklenen else None
    f1 = 2 * dogru / (uretilen + beklenen) if uretilen + beklenen else None
    return {
        ad: None if d is None else round(d, 4)
        for ad, d in (("kesinlik", kesinlik), ("duyarlilik", duyarlilik), ("f1", f1))
    }


def olc(vakalar: list[dict], dogrula: Callable | None = None) -> dict:
    """Vakaları denetimden geçirir; CV metni içermeyen sayılar döndürür."""
    from core.cv_analiz import cv_kaynak_dogrula
    from core.cv_model import CVYapisi

    dogrula = dogrula or cv_kaynak_dogrula
    tur_sayaci: dict[str, list[int]] = {}
    kategori_sayaci: dict[str, list[int]] = {}
    ayrinti, yan_kayip, kararsiz = [], [0, 0], []
    alan_once, alan_sonra, kayit_sonra = [0, 0, 0], [0, 0, 0], [0, 0, 0]

    for vaka in vakalar:
        metin = "\n".join(vaka["metin"])
        tam = CVYapisi.model_validate(vaka["beklenen"]).model_dump()
        beklenenler = _degerler(tam)
        kayip: list[str] = []
        kabul: list[str] = []
        dogru_toplam, yanlis_toplam = len(beklenenler), 0

        def denetle(veri: dict) -> tuple[dict, dict, dict]:
            girdi = CVYapisi.model_validate(veri)
            ilk = dogrula(girdi, metin).cv
            if dogrula(ilk, metin).cv != ilk:
                kararsiz.append(vaka["id"])
            g, c = girdi.model_dump(), ilk.model_dump()
            return g, c, {b: hizala(g[b], c[b]) for b in ANAHTARLAR}

        def kalan(cikan: dict, esleme: dict, bolum: str, sira: int | None, alan: str) -> Any:
            if bolum == "kisisel_bilgiler":
                return cikan[bolum][alan]
            if sira not in esleme[bolum]:
                return None
            kayit = cikan[bolum][esleme[bolum][sira]]
            ad, _, oge = alan.partition(":")
            return (oge if oge in kayit[ad] else None) if oge else kayit[ad]

        _, cikan, esleme = denetle(vaka["beklenen"])
        for (bolum, sira, alan), deger in beklenenler.items():
            if kalan(cikan, esleme, bolum, sira, alan) != deger:
                konum = bolum if sira is None else f"{bolum}[{sira}]"
                kayip.append(f"{konum}.{alan.partition(':')[0]}")

        for cikti in vaka["ciktilar"]:
            veri, izler = uygula(vaka["beklenen"], cikti["degisiklik"])
            girdi, cikan, esleme = denetle(veri)
            isaretli = set()
            for d, bolum, sira, alan in izler:
                if alan is None:
                    kaldi = sira in esleme[bolum]
                    isaretli |= {(bolum, sira, a) for b, s, a in _degerler(girdi) if (b, s) == (bolum, sira)}
                else:
                    anahtar = f"{alan}:{d['deger']}" if "ekle" in d else alan
                    isaretli.add((bolum, sira, anahtar))
                    sonuc = kalan(cikan, esleme, bolum, sira, anahtar)
                    if d["tur"] == "dogru":
                        kaldi = sonuc == _kayit(girdi, bolum, sira)[alan] or ("ekle" in d and sonuc is not None)
                    else:
                        asil = None if "ekle" in d else _kayit(tam, *_coz(d["ayarla"])[:2])[alan]
                        kaldi = yanlis_kaldi(sonuc, d.get("yasak_parca") or d["deger"], asil)
                etiket = f"{cikti['id']}:{d.get('ayarla') or d['ekle']}"
                if d["tur"] == "dogru":
                    dogru_toplam += 1
                    kayip += [] if kaldi else [etiket]
                else:
                    yanlis_toplam += 1
                    sayac = tur_sayaci.setdefault(d["tur"], [0, 0])
                    sayac[0] += kaldi
                    sayac[1] += 1
                    kabul += [etiket] if kaldi else []
            # Aynı çıktıdaki doğru değerler hatalı komşuları yüzünden atılmamalı.
            for (bolum, sira, alan), deger in _degerler(girdi).items():
                if (bolum, sira, alan) not in isaretli:
                    yan_kayip[0] += kalan(cikan, esleme, bolum, sira, alan) != deger
                    yan_kayip[1] += 1
            if all(d["tur"] != "dogru" for d, *_ in izler):
                for sayac, veri_ in ((alan_once, girdi), (alan_sonra, cikan)):
                    es = {b: hizala(tam[b], veri_[b]) for b in ANAHTARLAR}
                    sayac[0] += sum(kalan(veri_, es, *k) == v for k, v in beklenenler.items())
                    sayac[1] += len(_degerler(veri_))
                    sayac[2] += len(beklenenler)
                for b in ANAHTARLAR:
                    kayit_sonra[0] += sum(tam[b][i] == cikan[b][j] for i, j in hizala(tam[b], cikan[b]).items())
                    kayit_sonra[1] += len(cikan[b])
                    kayit_sonra[2] += len(tam[b])

        sayac = kategori_sayaci.setdefault(vaka["kategori"], [0, 0, 0, 0])
        for no, artis in enumerate((len(kabul), yanlis_toplam, len(kayip), dogru_toplam)):
            sayac[no] += artis
        ayrinti.append(
            {"id": vaka["id"], "yanlis_kabul": [len(kabul), yanlis_toplam], "dogru_kayip": [len(kayip), dogru_toplam],
             "kabul_edilen": kabul, "kaybolan": kayip}
        )  # fmt: skip

    topla = [sum(s[no] for s in kategori_sayaci.values()) for no in range(4)]
    return {
        "vaka_sayisi": len(vakalar),
        "yanlis_kabul": oran(*topla[:2]),
        "dogru_kayip": oran(*topla[2:]),
        "hatali_ciktida_dogru_kayip": oran(*yan_kayip),
        "alan_duzeyi": {"denetimsiz": _prf(*alan_once), "denetimli": _prf(*alan_sonra)},
        "kayit_duzeyi": _prf(*kayit_sonra),
        "ikinci_geciste_degisen": sorted(set(kararsiz)),
        "tur": {t: {"sayi": s[0], "toplam": s[1]} for t, s in sorted(tur_sayaci.items())},
        "kategori": {
            k: {"yanlis_kabul": s[:2], "dogru_kayip": s[2:]} for k, s in sorted(kategori_sayaci.items())
        },
        "vakalar": ayrinti,
    }


# --- Etiket denetimi (ölçülen koddan bağımsız) ---


def _kanit_metni(vaka: dict, bolum: str, sira: int | None) -> str | None:
    aralik = vaka["kanit"].get(bolum if sira is None else f"{bolum}[{sira}]") or vaka["kanit"].get(bolum)
    return "\n".join(vaka["metin"][aralik[0] - 1: aralik[1]]) if aralik else None


def _metinde(deger: Any, metin: str) -> bool:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(deger)):
        yil = str(deger)[:4]
        return re.search(rf"(?<!\d){yil}(?!\d)|(?<!\d)['’/.]?{yil[2:]}(?!\d)", metin) is not None
    return all(_sade(p) in _sade(metin) for p in str(deger).split("\n"))


def etiket_hatalari(vakalar: list[dict]) -> list[str]:
    """Veri setindeki tutarsızlıklar; mesajlar CV metni içermez."""
    hatalar, gorulen = [], set()
    for vaka in vakalar:
        kimlik = vaka.get("id", "?")

        def hata(yer: str, mesaj: str) -> None:
            hatalar.append(f"{kimlik}: {yer}: {mesaj}")

        if kimlik in gorulen:
            hata("id", "yinelenen kimlik")
        gorulen.add(kimlik)
        if vaka.get("sentetik") is not True:
            hata("sentetik", "sentetik olduğu belirtilmeli")
        if vaka.get("kategori") not in KATEGORILER:
            hata("kategori", "bilinmeyen kategori")
        if not all(isinstance(s, str) and "\n" not in s for s in vaka["metin"]):
            hata("metin", "her öğe tek satır olmalı")
        for yer, (bas, son) in vaka["kanit"].items():
            if not 1 <= bas <= son <= len(vaka["metin"]):
                hata(yer, "kanıt satırı metnin dışında")

        for bolum, icerik in vaka["beklenen"].items():
            if bolum not in ALANLAR:
                hata("beklenen", "geçersiz yol")
                continue
            for sira, kayit in [(None, icerik)] if bolum == "kisisel_bilgiler" else enumerate(icerik):
                yer = bolum if sira is None else f"{bolum}[{sira}]"
                kanit = _kanit_metni(vaka, bolum, sira)
                if kanit is None:
                    hata(yer, "kanıt satırı yok")
                    continue
                for alan, deger in kayit.items():
                    if alan not in ALANLAR[bolum]:
                        hata(yer, "geçersiz yol")
                    elif not all(_metinde(d, kanit) for d in (deger if isinstance(deger, list) else [deger])):
                        hata(f"{yer}.{alan}", "değer kanıt satırında yok")

        kimlikler = [c["id"] for c in vaka["ciktilar"]]
        if len(set(kimlikler)) != len(kimlikler):
            hata("ciktilar", "yinelenen kimlik")
        for cikti in vaka["ciktilar"]:
            if not any("tur" in d for d in cikti["degisiklik"]):
                hata(cikti["id"], "ölçülecek değer yok")
            for d in cikti["degisiklik"]:
                if "sil" not in d and d.get("tur") not in TURLER:
                    hata(cikti["id"], "bilinmeyen tür")
                try:
                    bolum, sira, alan = _coz(d.get("ayarla") or d.get("ekle") or d["sil"])
                    if "ayarla" in d and _kayit(vaka["beklenen"], bolum, sira).get(alan) == d["deger"]:
                        hata(cikti["id"], "hatalı değer beklenen değerle aynı")
                    if "ekle" in d and alan is None and not set(d["deger"]) <= ALANLAR[bolum]:
                        hata(cikti["id"], "geçersiz yol")
                    parca = d.get("yasak_parca")
                    if parca:
                        asil = _kayit(vaka["beklenen"], bolum, sira).get(alan) or ""
                        if parca not in d["deger"] or _sade(parca) in _sade(asil):
                            hata(cikti["id"], "yasak parça hatalı değerde yok veya aynı alanın beklenen değerinde var")
                except (ValueError, KeyError, IndexError, TypeError):
                    hata(cikti["id"], "geçersiz yol")
            try:
                veri, _ = uygula(vaka["beklenen"], cikti["degisiklik"])
            except (ValueError, KeyError, IndexError, TypeError):
                hata(cikti["id"], "değişiklik uygulanamıyor")
                continue
            for bolum in ANAHTARLAR:
                for kayit in veri.get(bolum, []):
                    for bas, bit in (("baslangic_tarihi", "bitis_tarihi"), ("verilis_tarihi", "gecerlilik_tarihi")):
                        if kayit.get(bas) and kayit.get(bit) and kayit[bit] < kayit[bas]:
                            hata(cikti["id"], "bitiş başlangıçtan önce; şema bu çıktıyı zaten reddeder")
    return hatalar
