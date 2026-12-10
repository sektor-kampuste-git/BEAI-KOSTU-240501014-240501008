"""Çevrimdışı CV çıkarım ölçümünün kendi denetimi. Model ve ağ kullanılmaz."""

import copy
import json
from datetime import date

import pytest

from core.cv_analiz import CVCikarimSonucu, cv_onizleme_hazirla
from core.cv_model import CVYapisi
from evals.cv_cikarim import olcum

VAKA = {
    "id": "ornek", "kategori": "coklu_is", "zor": False, "sentetik": True,
    "metin": ["Deneyim", "Alfa - Stajyer", "2019 - 2020", "Rapor hazırladım.", "Beta - Uzman", "2021 - 2023", "Beceriler: Python"],
    "beklenen": {
        "is_deneyimleri": [
            {"kurum": "Alfa", "pozisyon": "Stajyer", "aciklama": "Rapor hazırladım.", "baslangic_tarihi": "2019-01-01", "bitis_tarihi": "2020-01-01"},
            {"kurum": "Beta", "pozisyon": "Uzman", "baslangic_tarihi": "2021-01-01", "bitis_tarihi": "2023-01-01"},
        ],
        "teknik_beceriler": [{"ad": "Python"}],
    },
    "kanit": {"is_deneyimleri[0]": [2, 4], "is_deneyimleri[1]": [5, 6], "teknik_beceriler": [7, 7]},
    "ciktilar": [
        {"id": "beta-yok", "degisiklik": [
            {"ayarla": "is_deneyimleri[0].pozisyon", "deger": "Uzman", "tur": "baska_kayit"},
            {"sil": "is_deneyimleri[1]"},
        ]},
        {"id": "uydurma", "degisiklik": [{"ekle": "teknik_beceriler", "deger": {"ad": "Go"}, "tur": "uydurma"}]},
    ],
}  # fmt: skip


def _hepsini_kabul(cv, metin):
    return CVCikarimSonucu(cv=cv, dogrulanamayan_alanlar=[])


def _hepsini_at(cv, metin):
    return CVCikarimSonucu(cv=CVYapisi(), dogrulanamayan_alanlar=[])


def test_her_seyi_kabul_eden_ve_her_seyi_atan_denetim_ayirt_edilir():
    kabul, atan = olcum.olc([VAKA], _hepsini_kabul), olcum.olc([VAKA], _hepsini_at)
    assert (kabul["yanlis_kabul"]["sayi"], kabul["yanlis_kabul"]["toplam"], kabul["dogru_kayip"]["sayi"]) == (2, 2, 0)
    assert atan["yanlis_kabul"]["sayi"] == 0
    assert atan["dogru_kayip"]["sayi"] == atan["dogru_kayip"]["toplam"] == 10


def test_gercek_denetim_uydurma_beceriyi_yakalar_ve_dogruyu_korur():
    sonuc = olcum.olc([VAKA])
    assert sonuc["dogru_kayip"]["sayi"] == 0
    assert sonuc["tur"]["uydurma"] == {"sayi": 0, "toplam": 1}


def test_atilan_kayittan_sonraki_kayit_dogru_hizalanir():
    tam = CVYapisi.model_validate(VAKA["beklenen"]).model_dump()["is_deneyimleri"]
    assert olcum.hizala(tam, tam[1:]) == {1: 0}
    assert olcum.hizala(tam, [tam[1] | {"kurum": None}]) == {1: 0}


def test_tarih_yil_basina_inerse_yanlis_kabul_sayilmaz():
    assert not olcum.yanlis_kaldi(date(2021, 1, 1), date(2021, 7, 1), date(2021, 3, 1))
    assert olcum.yanlis_kaldi(date(2022, 1, 1), date(2022, 7, 1), date(2021, 3, 1))
    assert not olcum.yanlis_kaldi(None, "x", None)


def test_sifir_payda_oran_uretmez():
    assert olcum.oran(0, 0) == {"sayi": 0, "toplam": 0, "oran": None, "aralik": None}
    assert olcum.oran(0, 100)["aralik"][1] == pytest.approx(0.037, abs=0.001)


@pytest.mark.parametrize(
    "degistir, beklenen",
    [
        (lambda v: v["beklenen"]["teknik_beceriler"].append({"ad": "Rust"}), "kanıt satırında yok"),
        (lambda v: v["kanit"].pop("teknik_beceriler"), "kanıt satırı yok"),
        (lambda v: v["ciktilar"][0]["degisiklik"][0].update(deger="Stajyer"), "beklenen değerle aynı"),
        (lambda v: v["ciktilar"][1]["degisiklik"][0].update(tur="baska"), "bilinmeyen tür"),
        (lambda v: v["ciktilar"][1]["degisiklik"][0].update(ekle="olmayan"), "geçersiz yol"),
        (lambda v: v.update(sentetik=False), "sentetik"),
        (lambda v: v["ciktilar"][0]["degisiklik"].append({"ayarla": "is_deneyimleri[0].bitis_tarihi", "deger": "2018-01-01", "tur": "yanlis_tarih"}), "bitiş başlangıçtan önce"),
    ],
)  # fmt: skip
def test_hatali_etiket_bulunur_ve_hata_cv_metni_tasimaz(degistir, beklenen):
    vaka = copy.deepcopy(VAKA)
    assert olcum.etiket_hatalari([vaka]) == []
    degistir(vaka)
    hatalar = olcum.etiket_hatalari([vaka])
    assert any(beklenen in h for h in hatalar)
    assert not any(gizli in h for h in hatalar for gizli in ("Rust", "Alfa", "Stajyer", "Rapor"))


def test_rapor_cv_metni_icermez():
    metin = json.dumps(olcum.olc([VAKA], _hepsini_kabul), ensure_ascii=False)
    assert not any(gizli in metin for gizli in ("Alfa", "Stajyer", "Python", "Rapor"))


# --- Depodaki veri setleri ---

SETLER = [ad for ad in ("gelistirme", "ayrilmis") if olcum.yol(ad).exists()]


@pytest.mark.parametrize("ad", SETLER)
def test_veri_seti_etiketleri_tutarlidir(ad):
    vakalar = olcum.yukle(ad)
    assert olcum.etiket_hatalari(vakalar) == []
    for vaka in vakalar:
        metin = "\n".join(vaka["metin"])
        CVYapisi.model_validate(vaka["beklenen"])
        assert len(metin) <= 30_000, vaka["id"]
        # Maskeleme metni değiştirmemeli; aksi halde etiket ile modele giden metin ayrışır.
        assert (cv_onizleme_hazirla(metin).maskeli_metin == metin) is True, vaka["id"]
