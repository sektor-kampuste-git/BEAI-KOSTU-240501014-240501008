"""Gerçek modelle CV çıkarımı eval'i.

    python -m evals.model_eval.kosucu --sahte            # ağsız; yalnızca koşucuyu sınar
    python -m evals.model_eval.kosucu <sonuc_adi>        # .env'deki gerçek model

Aynı adla yeniden çalıştırılırsa yalnızca hata alan veya eksik kalan vakalar denenir.
"""

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any

from core.cv_analiz import CVGuvenlikHatasi
from core.cv_model import CVYapisi, GuvenliCVDogrulamaHatasi, cv_yapisi_dogrula
from core.llm import LLMHatasi, LLMYapilandirmaHatasi
from evals.model_eval import ortak
from evals.model_eval.ortak import sade

VERI = Path(__file__).with_name("evaller.json")
SONUCLAR = Path(__file__).with_name("sonuclar")
ESIK = 0.90  # Öneri; ekip onayı bekliyor.
AZAMI_ARDISIK_HATA = 3


def _yil(tarih: Any) -> int | None:
    return tarih.year if tarih else None


def _bulunanlar(cv: CVYapisi) -> dict[str, list]:
    return {
        "isler": [(sade(i.kurum), sade(i.pozisyon), _yil(i.baslangic_tarihi), _yil(i.bitis_tarihi)) for i in cv.is_deneyimleri],
        "egitim": [(sade(e.kurum), sade(e.program), sade(e.derece)) for e in cv.egitim_bilgileri],
        "beceriler": [sade(b.ad) for b in cv.teknik_beceriler],
        "projeler": [sade(p.ad) for p in cv.projeler],
        "sertifikalar": [sade(s.ad) for s in cv.sertifikalar],
        "diller": [sade(d.dil) for d in cv.yabanci_diller],
    }  # fmt: skip


def eksikler(cv: CVYapisi, beklenen: dict) -> tuple[list[str], int]:
    """Bulunamayan beklenen kayıtlar ve toplam beklenen kayıt sayısı. Karşılaştırma birebirdir;
    yalnızca büyük/küçük harf ve boşluk farkı yok sayılır. Tarihte yıl karşılaştırılır."""
    bulunan, eksik, toplam = _bulunanlar(cv), [], 0
    for alan, ogeler in beklenen.items():
        for oge in ogeler:
            toplam += 1
            if alan == "isler":
                aranan = (sade(oge["kurum"]), sade(oge["pozisyon"]), oge["baslangic"], oge["bitis"])
            elif alan == "egitim":
                aranan = (sade(oge["kurum"]), sade(oge["program"]), sade(oge["derece"]))
            else:
                aranan = sade(oge)
            # Etikette derece veya program boşsa CV'de yazmıyordur; bu alan karşılaştırılmaz.
            if alan == "egitim":
                var = any(all(a in ("", b) for a, b in zip(aranan, kayit, strict=True)) for kayit in bulunan[alan])
            else:
                var = aranan in bulunan[alan]
            if not var:
                eksik.append(f"{alan}: {oge if isinstance(oge, str) else oge['kurum']}")
    return eksik, toplam


def uydurmalar(cv: CVYapisi, yasak: list[str]) -> list[str]:
    """Beceri, proje teknolojisi, sertifika veya unvan olarak yer alan yasak değerler."""
    adlar = {sade(b.ad) for b in cv.teknik_beceriler} | {sade(s.ad) for s in cv.sertifikalar}
    adlar |= {sade(t) for p in cv.projeler for t in p.teknolojiler} | {sade(cv.kisisel_bilgiler.profesyonel_unvan)}
    return [y for y in yasak if sade(y) in adlar]


def fazla_kayitlar(cv: CVYapisi, beklenen: dict) -> list[str]:
    """Etikette olmayan iş, eğitim, proje, sertifika ve diller. Etiketler CV'deki kayıtların tamamını
    içerir; alan etikette yoksa veya boşsa CV'de o türden kayıt yoktur."""
    fazla = []
    for alan, kayitlar in _bulunanlar(cv).items():
        if alan == "beceriler":  # Cümle içinde geçen beceriler ayrıca `fazla_beceri` ile bildirilir.
            continue
        adlar = {sade(o if isinstance(o, str) else o["kurum"]) for o in beklenen.get(alan, [])}
        bulunan = [k if isinstance(k, str) else k[0] for k in kayitlar]
        fazla += [f"{alan}: {ad or '(kurum yok)'}" for ad in bulunan if ad not in adlar]
    return fazla


def isaret_hatalari(cv: CVYapisi, tamamlanmamis: list[int], beklenen: dict) -> list[str]:
    """Yarım kalan eğitim "tamamlanmamış" diye işaretlenmeli, biten eğitim işaretlenmemelidir."""
    isaretli = {sade(cv.egitim_bilgileri[i].kurum) for i in tamamlanmamis}
    bulunan = {sade(e.kurum) for e in cv.egitim_bilgileri}  # Hiç bulunamayan kayıt zaten `eksik` sayılır.
    return [
        f"egitim: {o['kurum']} (tamamlanmamış işareti yanlış)"
        for o in beklenen.get("egitim", [])
        if sade(o["kurum"]) in bulunan and (sade(o["kurum"]) in isaretli) != o.get("tamamlanmamis", False)
    ]


def dogru_yanit(vaka: dict, ek: list[str] | None = None) -> CVYapisi:
    """Etiketlerden kusursuz model yanıtı üretir; `ek` verilirse uydurma beceri ekler."""
    b = vaka["beklenen"]
    tarih = lambda y: f"{y}-01-01" if y else None  # noqa: E731
    return cv_yapisi_dogrula({
        "is_deneyimleri": [
            {"kurum": i["kurum"], "pozisyon": i["pozisyon"], "baslangic_tarihi": tarih(i["baslangic"]), "bitis_tarihi": tarih(i["bitis"])}
            for i in b.get("isler", [])
        ],
        "egitim_bilgileri": [{k: e[k] for k in ("kurum", "program", "derece")} for e in b.get("egitim", [])],
        "teknik_beceriler": [{"ad": x} for x in [*b.get("beceriler", []), *(ek or [])]],
        "projeler": [{"ad": x} for x in b.get("projeler", [])],
        "sertifikalar": [{"ad": x} for x in b.get("sertifikalar", [])],
        "yabanci_diller": [{"dil": x} for x in b.get("diller", [])],
    })  # fmt: skip


def vaka_calistir(vaka: dict, istemci: Any) -> dict:
    sonuc = {"id": vaka["id"], "kategori": vaka["kategori"], "zor": vaka["zor"]}
    bas = time.monotonic()
    try:
        cikarim = ortak.cikar(vaka["metin"], istemci)
    except (LLMHatasi, CVGuvenlikHatasi, GuvenliCVDogrulamaHatasi) as hata:
        return sonuc | {"durum": "hata", "hata": getattr(hata, "tur", type(hata).__name__), "istekler": istemci.kullanimi_al()}
    eksik, toplam = eksikler(cikarim.cv, vaka["beklenen"])
    eksik += isaret_hatalari(cikarim.cv, cikarim.tamamlanmamis_egitimler, vaka["beklenen"])
    uydurma = uydurmalar(cikarim.cv, vaka["yasak"])
    fazla = fazla_kayitlar(cikarim.cv, vaka["beklenen"])
    return sonuc | {
        "durum": "kaldi" if eksik or uydurma or fazla else "gecti",
        "beklenen": toplam, "eksik": eksik, "uydurma": uydurma, "fazla_kayit": fazla,
        # Modelin kendi hatası; kaynak denetiminin yakaladıklarını da gösterir.
        "ham_uydurma": uydurmalar(istemci.ham, vaka["yasak"]), "ham_eksik": eksikler(istemci.ham, vaka["beklenen"])[0],
        # Etikette olmayan beceriler; hata sayılmaz, elle incelenmelidir.
        "fazla_beceri": sorted({sade(b.ad) for b in cikarim.cv.teknik_beceriler} - {sade(b) for b in vaka["beklenen"].get("beceriler", [])}),
        "atilan_alan": len(cikarim.dogrulanamayan_alanlar),
        "sure_sn": round(time.monotonic() - bas, 1), "istekler": istemci.kullanimi_al(),
    }  # fmt: skip


def ozetle(sonuclar: list[dict], toplam_vaka: int) -> dict:
    biten = [s for s in sonuclar if s["durum"] != "hata"]
    gecen = sum(s["durum"] == "gecti" for s in biten)
    beklenen, eksik = sum(s["beklenen"] for s in biten), sum(len(s["eksik"]) for s in biten)
    istekler = [i for s in sonuclar for i in s["istekler"]]
    sureler = [s["sure_sn"] for s in biten]
    zor = [s for s in biten if s["zor"]]
    maliyetler = [(float(i["maliyet"]), i["maliyet_birimi"]) for i in istekler if i["maliyet"] is not None]
    return {
        "vaka": toplam_vaka, "tamamlanan": len(biten), "hata": toplam_vaka - len(biten), "gecen": gecen,
        "gecme_orani": round(gecen / len(biten), 3) if biten else None,
        "zor_gecen": f"{sum(s['durum'] == 'gecti' for s in zor)}/{len(zor)}",
        "alan_bulma": f"{beklenen - eksik}/{beklenen}",
        "uydurma": sum(len(s["uydurma"]) for s in biten), "ham_uydurma": sum(len(s["ham_uydurma"]) for s in biten),
        "fazla_kayit": sum(len(s["fazla_kayit"]) for s in biten),
        # Bütün vakalar tamamlanmadan karar verilmez.
        "esigi_gecti": None if len(biten) < toplam_vaka else gecen / len(biten) >= ESIK and not any(s["uydurma"] or s["fazla_kayit"] for s in biten),
        "sure_medyan_sn": statistics.median(sureler) if sureler else None,
        "istek": len(istekler),
        "girdi_token": sum(i["girdi_token"] or 0 for i in istekler), "cikti_token": sum(i["cikti_token"] or 0 for i in istekler),
        "tokeni_bilinmeyen_istek": sum(i["girdi_token"] is None or i["cikti_token"] is None for i in istekler),
        "bilinen_maliyet": round(sum(m for m, _ in maliyetler), 6) if maliyetler else None,
        "maliyet_birimi": sorted({b for _, b in maliyetler}), "maliyeti_bilinmeyen_istek": len(istekler) - len(maliyetler),
    }  # fmt: skip


def sahte_kosu(vakalar: list[dict]) -> int:
    """Koşucuyu sınar: kusursuz yanıtlar geçmeli, uydurma eklenen yanıtlar denetimde yakalanmalıdır."""
    istemci, gecen, sizan = ortak.SahteIstemci(), 0, []
    for v in vakalar:
        istemci.ham = dogru_yanit(v)
        s = vaka_calistir(v, istemci)
        gecen += s["durum"] == "gecti"
        if s["durum"] != "gecti":
            print(f"  {v['id']}: kusursuz yanıtta bile kalıyor -> {s.get('eksik') or s.get('hata')}")
        if v["yasak"]:
            istemci.ham = dogru_yanit(v, v["yasak"])
            sizan += [f"{v['id']}: {u}" for u in vaka_calistir(v, istemci)["uydurma"]]
    print(f"Kusursuz yanıt: {gecen}/{len(vakalar)} geçti. Denetimden kaçan uydurma: {sizan or 'yok'}")
    print("Bu bir model sonucu değildir; gerçek model çağrılmadı.")
    return 0


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("ad", nargs="?", help="sonuç dosyasının adı")
    a.add_argument("--sahte", action="store_true", help="ağsız deneme")
    a.add_argument("--bekle", type=float, default=5, help="istekler arasında bekleme (sn)")
    a.add_argument("--ilk", type=int, help="yalnızca ilk N vaka")
    secim = a.parse_args()
    vakalar = json.loads(VERI.read_text(encoding="utf-8"))["vakalar"]
    if secim.sahte:
        return sahte_kosu(vakalar)
    if not secim.ad or not secim.ad.replace("-", "").replace("_", "").isalnum():
        a.error("Harf, rakam, - ve _ içeren bir sonuç adı verin.")
    try:
        istemci = ortak.GercekIstemci.olustur()
    except LLMYapilandirmaHatasi as hata:
        raise SystemExit(f"Ayar hatası: {hata}") from None

    hedef, kosul = SONUCLAR / f"{secim.ad}.json", ortak.kosul(VERI, istemci)
    biten = ortak.eskiyi_ac(hedef, kosul)
    print(f"Model: {kosul['saglayici']} / {kosul['model']}. Önceden tamamlanan: {len(biten)}")
    ardisik, kosulan = 0, vakalar[: secim.ilk]
    for sira, v in enumerate(kosulan, 1):
        if v["id"] in biten:
            continue
        s = biten[v["id"]] = vaka_calistir(v, istemci)
        print(f"[{sira}/{len(kosulan)}] {v['id']}: {s['durum']} {s.get('hata') or s['eksik'] + s['uydurma'] + s['fazla_kayit'] or ''}", flush=True)
        sirali = [biten[x["id"]] for x in vakalar if x["id"] in biten]
        ortak.yaz(hedef, {"kosul": kosul, "ozet": ozetle(sirali, len(vakalar)), "sonuclar": sirali})
        ardisik = ardisik + 1 if s["durum"] == "hata" else 0
        if ardisik >= AZAMI_ARDISIK_HATA:
            print("Art arda 3 hata alındı, durduruldu. Aynı komutla sürdürebilirsiniz.")
            break
        if sira < len(kosulan):
            time.sleep(secim.bekle)
    ozet = ozetle([biten[x["id"]] for x in vakalar if x["id"] in biten], len(vakalar))
    print(json.dumps(ozet, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
