"""app/oturum.py testleri. Veriler sentetiktir; gerçek API çağrısı yoktur."""

import inspect
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Barrier, Event, Thread
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import app.oturum as modul
from app.oturum import (
    GunlukSayac,
    KullanimSinirlari,
    KullanimSiniriHatasi,
    Oturum,
    OturumHatasi,
    SinirliIstemci,
    sinirlari_yukle,
)
from core.basvuru_paketi import PaketAyarlari
from core.cv_analiz import CVCikarimSonucu, cv_bilgilerini_cikar, cv_onizleme_hazirla
from core.cv_model import CVYapisi
from core.cv_oneri import cv_onerileri_uret
from core.kullanim import ModelFiyati, maliyet_ozeti
from core.llm import (
    IslemIptalHatasi,
    IstekDenetimi,
    LLMHatasi,
    LLMIstemcisi,
    LLMYapilandirmaHatasi,
    ayarlari_yukle,
)
from core.rag import kanitlari_dogrula, manuel_ilan_olustur
from core.uyum_skoru import uyum_skoru_hesapla
from tests.test_basvuru_paketi import BUGUN, karar, olustur, senaryo
from tests.test_llm_yerel_sunucu import HTTP_TURLERI, KANARYA, USAGE, Cikti, Sunucu, damlatan, ham, json_yanit, sirayla

MAIN = Path(__file__).resolve().parent.parent / "app" / "main.py"
ANAHTAR = "sk-test-gizli-anahtar-123"
LLM_ORTAMI = {"LLM_PROVIDER": "openrouter", "LLM_API_KEY": ANAHTAR, "LLM_MODEL": "m"}
SONUCLAR = ("uyum", "referans_tarihi", "oneriler", "paket")
SURUM, SAGLAYICI = "test-surumu", ("OpenRouter",)


@pytest.fixture(autouse=True)
def temiz_ortam(monkeypatch):
    """Geliştiricinin .env dosyası ve önceki testlerin önbelleği sonucu etkilemesin."""
    monkeypatch.setattr("dotenv.load_dotenv", lambda *_, **__: False)
    for ad in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_MAX_TOKENS",
               "EMBEDDING_PROVIDER", "EMBEDDING_API_KEY", "EMBEDDING_BASE_URL",
               "OTURUM_ISTEK_SINIRI", "GUNLUK_ISTEK_SINIRI"):  # fmt: skip
        monkeypatch.delenv(ad, raising=False)
    for ad in ("_LLM_SAYACI", "_EMBEDDING_SAYACI"):
        monkeypatch.setattr(modul, ad, GunlukSayac())
    onbellek = (modul.sentetik_ilanlar, modul.ilan_indeksi)
    for islev in onbellek:
        islev.clear()
    yield
    for islev in onbellek:
        islev.clear()


@pytest.fixture
def s():
    return karar(senaryo(), "Python")


def cikarim_yap(cv):
    return CVCikarimSonucu(cv=cv, dogrulanamayan_alanlar=[])


def skor_girdileri(o):
    """Oturumdaki güncel skor girdileri."""
    return {"onizleme_ozeti": o.onizleme.ozet, "cikarim": o.cikarim, "gereksinimler": o.gereksinimler}


def izin_al(o):
    """Güncel onay için sentetik aktarım izni; aynı bilgilerle tekrar çağrılınca aynı izni döndürür."""
    return o.aktarim_izni_ver(o.onizleme.ozet, SURUM, SAGLAYICI)


@pytest.fixture
def dolu(s):
    """Bütün adımları tamamlanmış oturum."""
    o = Oturum()
    o.cv_ayarla(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    izin = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=izin)
    o.ilan_ayarla(s.ilan)
    o.gereksinimleri_kaydet(kanitlari_dogrula(s.ilan, s.gereksinimler))
    o.uyum_kaydet(s.uyum, BUGUN, **skor_girdileri(o))
    o.onerileri_kaydet(s.oneriler, uyum=s.uyum)
    o.paket_kaydet(olustur(s))
    assert all(getattr(o, ad) is not None for ad in vars(o))
    return o


def bos(o, *adlar):
    return all(getattr(o, ad) is None for ad in adlar)


# --- Eski sonuçların ve onayların geçersizleşmesi ---


def test_cv_degisince_onay_ve_sonuclar_silinir_ilan_korunur(dolu, s):
    yeni = cv_onizleme_hazirla("Beceriler: Java")
    dolu.cv_ayarla(yeni)
    assert dolu.onizleme == yeni and bos(dolu, "cv_onayi", "cikarim", *SONUCLAR)
    assert dolu.ilan == s.ilan and dolu.gereksinimler is not None


def test_ilan_degisince_sonuclar_silinir_cv_onayi_korunur(dolu, s):
    yeni = manuel_ilan_olustur("- Java.")
    dolu.ilan_ayarla(yeni)
    assert dolu.ilan == yeni and bos(dolu, "gereksinimler", *SONUCLAR)
    assert dolu.cv_onayi.onizleme_ozeti == s.onizleme.ozet and dolu.cikarim is not None


def test_ayni_cv_ve_ilan_yeniden_verilince_sonuclar_korunur(dolu, s):
    """Streamlit her etkileşimde betiği baştan çalıştırır; aynı girdi sonucu silmemelidir."""
    onceki = dict(vars(dolu))
    dolu.cv_ayarla(s.onizleme.model_copy())
    dolu.ilan_ayarla(s.ilan.model_copy())
    dolu.onerileri_kaydet(s.oneriler.model_copy(), uyum=dolu.uyum)
    assert vars(dolu) == onceki


def test_cv_onayi_geri_alininca_cikarim_ve_sonuclar_silinir(dolu, s):
    dolu.cv_onayini_geri_al()
    assert bos(dolu, "cv_onayi", "cikarim", *SONUCLAR) and dolu.onizleme == s.onizleme


def test_oneri_karari_degisince_paket_onayi_gecersiz_olur(dolu, s):
    dolu.onerileri_kaydet(karar(s, "Python", "red").oneriler, uyum=dolu.uyum)
    assert dolu.paket is None and dolu.uyum is not None


def test_yeniden_hesaplanan_adim_sonrakileri_siler(dolu, s):
    dolu.uyum_kaydet(s.uyum, date(2026, 6, 16), **skor_girdileri(dolu))
    assert bos(dolu, "oneriler", "paket") and dolu.referans_tarihi == date(2026, 6, 16)
    dolu.gereksinimleri_kaydet(dolu.gereksinimler)
    assert bos(dolu, *SONUCLAR)


def test_cv_yeniden_cikarilinca_eski_sonuclar_silinir(dolu, s):
    dolu.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=izin_al(dolu))
    assert bos(dolu, *SONUCLAR) and dolu.cikarim is not None


def test_eski_cvnin_onayi_yeni_cv_icin_kullanilamaz(s):
    o = Oturum()
    with pytest.raises(OturumHatasi):
        o.cv_onayla(s.onizleme.ozet)
    o.cv_ayarla(cv_onizleme_hazirla("Beceriler: Java"))
    with pytest.raises(OturumHatasi):
        o.cv_onayla(s.onizleme.ozet)
    assert o.cv_onayi is None


@pytest.mark.parametrize("yeni", [None, cv_onizleme_hazirla("Gizlenmiş eski CV")])
def test_gecikmis_ret_veya_gizleme_sonradan_yuklenen_cvyi_degistirmez(dolu, yeni):
    eski = dolu.onizleme.ozet
    guncel = cv_onizleme_hazirla("Yeni CV: Java")
    dolu.cv_ayarla(guncel)
    dolu.cv_onayla(guncel.ozet)
    with pytest.raises(OturumHatasi, match="güncel CV"):
        dolu.cv_degistir(eski, yeni)
    assert dolu.onizleme is guncel and dolu.cv_onayi is not None


def test_guncel_cv_reddedilince_veya_degisince_onay_ve_sonuclar_silinir(dolu):
    dolu.cv_degistir(dolu.onizleme.ozet, yeni := cv_onizleme_hazirla("Gizlenmiş CV"))
    assert dolu.onizleme is yeni and bos(dolu, "cv_onayi", "cikarim", *SONUCLAR)
    dolu.cv_onayla(yeni.ozet)
    dolu.cv_degistir(yeni.ozet, None)
    assert bos(dolu, "onizleme", "cv_onayi", "cikarim", *SONUCLAR)
    with pytest.raises(OturumHatasi):
        dolu.cv_degistir(yeni.ozet, yeni)


def test_onaysiz_veya_sirasiz_adim_kaydedilemez(s):
    o = Oturum()
    o.cv_ayarla(s.onizleme)
    o.ilan_ayarla(s.ilan)
    for kaydet in (
        lambda: o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=None),
        lambda: o.uyum_kaydet(
            s.uyum, BUGUN,
            onizleme_ozeti=s.onizleme.ozet, cikarim=cikarim_yap(s.cv), gereksinimler=s.gereksinimler,
        ),  # fmt: skip
        lambda: o.onerileri_kaydet(s.oneriler, uyum=s.uyum),
        lambda: o.paket_kaydet(olustur(s)),
    ):
        with pytest.raises(OturumHatasi):
            kaydet()
    assert bos(o, "cikarim", *SONUCLAR)


def test_baska_ilanin_sonucu_kaydedilemez(dolu, s):
    baska = karar(senaryo(), "Python")
    onceki = dict(vars(dolu))
    for kaydet in (
        lambda: dolu.gereksinimleri_kaydet(kanitlari_dogrula(baska.ilan, baska.gereksinimler)),
        lambda: dolu.uyum_kaydet(baska.uyum, BUGUN, **skor_girdileri(dolu)),
        lambda: dolu.onerileri_kaydet(baska.oneriler, uyum=dolu.uyum),
        lambda: dolu.paket_kaydet(olustur(baska)),
    ):
        with pytest.raises(OturumHatasi):
            kaydet()
    assert vars(dolu) == onceki


def test_temizleme_veriyi_siler_kullanim_sayacini_korur(dolu):
    dolu.kullanilan_istek = 7
    dolu.verileri_temizle()
    assert dolu == Oturum(kullanilan_istek=7)


def test_cikarim_yalnizca_basladigi_onaya_kaydedilir(s):
    o = Oturum()
    o.cv_yukle(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    eski = o.cv_onayi
    o.cv_yukle(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    assert eski == o.cv_onayi  # İçerik aynıdır; ayıran, onay nesnesinin kendisidir.
    with pytest.raises(OturumHatasi):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=eski, izin=izin_al(o))
    assert o.cikarim is None
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=izin_al(o))
    assert o.cikarim is not None


# --- Oturum izolasyonu ---


def test_oturumlar_birbirinin_verisini_gormez(s):
    ilk = AppTest.from_file(str(MAIN)).run()
    ikinci = AppTest.from_file(str(MAIN)).run()
    ilk.session_state["beai_oturum"].cv_ayarla(s.onizleme)
    ilk.run()
    ikinci.run()
    assert not ilk.exception and not ikinci.exception
    assert ilk.session_state["beai_oturum"].onizleme == s.onizleme
    assert ikinci.session_state["beai_oturum"] == Oturum()


def test_repr_cv_icerigi_tasimaz(dolu, s):
    assert s.onizleme.maskeli_metin.splitlines()[0] not in repr(dolu) and "Django" not in repr(dolu)


def test_paylasilan_onbellek_kullanici_verisi_alamaz():
    onbellekli = {ad: i for ad, i in vars(modul).items() if hasattr(i, "clear") and hasattr(i, "__wrapped__")}
    assert set(onbellekli) == {"sentetik_ilanlar", "ilan_indeksi"}
    for islev in (i.__wrapped__ for i in onbellekli.values()):
        assert not inspect.signature(islev).parameters
        assert not {"session_state", "oturum_al", "Oturum"} & set(islev.__code__.co_names)


def test_modul_duzeyinde_yalnizca_icerik_tasimayan_sayaclar_paylasilir():
    assert not [ad for ad, deger in vars(modul).items() if isinstance(deger, Oturum)]
    sayac = GunlukSayac()
    sayac.hak_al(5)
    assert {type(d) for ad, d in vars(sayac).items() if ad not in ("_kilit", "_bugun")} == {date, int}


def test_indeks_paylasilir_ve_yalnizca_sentetik_ilan_icerir():
    indeks = modul.ilan_indeksi()
    assert indeks is modul.ilan_indeksi() and not indeks.hibrit_aktif
    assert {i.kaynak for i in modul.sentetik_ilanlar()} == {"sentetik"}
    sonuc = indeks.ara("Python SQL veri analisti")
    assert sonuc.mod == "seyrek" and sonuc.sonuclar


# --- Kullanım sınırları ---


def sinirli(kullanici, sayac=None, yanit=lambda **_: "tamam", **sinirlar):
    sdk = SimpleNamespace()
    istemci = SinirliIstemci(
        ayarlari_yukle(ortam=LLM_ORTAMI), kullanici, KullanimSinirlari(**sinirlar), sayac or GunlukSayac(), sdk
    )
    istemci._yapilandirilmis = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=yanit)))
    return istemci


def test_oturum_siniri_asilinca_istek_gonderilmez():
    cagrilar = []
    oturum = Oturum()
    istemci = sinirli(oturum, yanit=lambda **k: cagrilar.append(k), oturum=2)
    for _ in range(2):
        istemci.yapilandirilmis_yanit(object, "s", "k")
    with pytest.raises(KullanimSiniriHatasi, match="oturum"):
        istemci.yapilandirilmis_yanit(object, "s", "k")
    assert len(cagrilar) == oturum.kullanilan_istek == 2
    # Aynı oturumda yeni istemci sınırı sıfırlamaz; başka oturum etkilenmez.
    with pytest.raises(KullanimSiniriHatasi):
        sinirli(oturum, oturum=2).yapilandirilmis_yanit(object, "s", "k")
    assert sinirli(Oturum(), oturum=2).yapilandirilmis_yanit(object, "s", "k") == "tamam"


def test_gunluk_sinir_butun_oturumlari_kapsar():
    sayac, ucuncu = GunlukSayac(), Oturum()
    for _ in range(2):
        sinirli(Oturum(), sayac, gunluk=2).yapilandirilmis_yanit(object, "s", "k")
    with pytest.raises(KullanimSiniriHatasi, match="günlük"):
        sinirli(ucuncu, sayac, gunluk=2).yapilandirilmis_yanit(object, "s", "k")
    assert ucuncu.kullanilan_istek == 0


def test_basarisiz_istek_de_haktan_duser():
    def patla(**_):
        raise RuntimeError(ANAHTAR)

    oturum = Oturum()
    with pytest.raises(LLMHatasi) as hata:
        sinirli(oturum, yanit=patla).yapilandirilmis_yanit(object, "s", "k")
    assert oturum.kullanilan_istek == 1 and ANAHTAR not in str(hata.value)


def test_gunluk_sayac_gun_degisince_sifirlanir():
    gun = [date(2026, 12, 7)]
    sayac = GunlukSayac(lambda: gun[0])
    assert [sayac.hak_al(1), sayac.hak_al(1)] == [True, False]
    gun[0] = date(2026, 12, 8)
    assert sayac.hak_al(1)


def test_gunluk_sayac_es_zamanli_isteklerde_siniri_asmaz():
    sayac = GunlukSayac()
    with ThreadPoolExecutor(16) as havuz:
        assert sum(havuz.map(lambda _: sayac.hak_al(50), range(400))) == 50


def test_sinir_dolunca_kural_tabanli_oneriler_calisir(s):
    """Sınır hatası LLMHatasi olduğu için mevcut backend yedeği devreye girer."""
    oturum = Oturum()
    oturum.cv_ayarla(s.onizleme)
    oturum.cv_onayla(s.onizleme.ozet)
    sonuc = cv_onerileri_uret(
        s.cv, s.onizleme, s.ilan, s.gereksinimler, s.uyum,
        referans_tarihi=BUGUN, istemci=sinirli(oturum, oturum=0), onay=oturum.cv_onayi,
    )  # fmt: skip
    assert sonuc.model_durumu == "saglayici_hatasi" and sonuc.oneriler


def test_sinir_ayarlari():
    assert sinirlari_yukle({}) == KullanimSinirlari(oturum=15, gunluk=200)
    ortam = {"OTURUM_ISTEK_SINIRI": " 3 ", "GUNLUK_ISTEK_SINIRI": "40"}
    assert sinirlari_yukle(ortam) == KullanimSinirlari(oturum=3, gunluk=40)


@pytest.mark.parametrize("ad", ["OTURUM_ISTEK_SINIRI", "GUNLUK_ISTEK_SINIRI"])
@pytest.mark.parametrize("deger", ["0", "-1", "1.5", "abc", "1000000", "٣"])
def test_gecersiz_sinir_anlasilir_hata_verir(ad, deger):
    with pytest.raises(LLMYapilandirmaHatasi, match=ad):
        sinirlari_yukle({ad: deger})


def test_istemci_ortamdan_kurulur_ve_gunluk_sayaci_paylasir(monkeypatch):
    with pytest.raises(LLMYapilandirmaHatasi):
        modul.istemci_olustur(Oturum())
    for ad, deger in (LLM_ORTAMI | {"LLM_MAX_TOKENS": "512", "GUNLUK_ISTEK_SINIRI": "9"}).items():
        monkeypatch.setenv(ad, deger)
    bir, iki = modul.istemci_olustur(Oturum()), modul.istemci_olustur(Oturum())
    assert bir._sayac is iki._sayac and bir._oturum is not iki._oturum
    assert bir.ayarlar.max_tokens == 512 and bir._sinirlar.gunluk == 9
    assert ANAHTAR not in repr(bir)


def test_embedding_siniri_dolunca_yerel_aramaya_donulur(monkeypatch):
    cagrilar = []

    def sahte_embed(_, metinler):
        cagrilar.append(len(metinler))
        return [[1.0, 0.5] for _ in metinler]

    monkeypatch.setattr(LLMIstemcisi, "embed", sahte_embed)
    monkeypatch.setenv("EMBEDDING_API_KEY", ANAHTAR)
    monkeypatch.setenv("GUNLUK_ISTEK_SINIRI", "2")
    indeks = modul.ilan_indeksi()
    assert [indeks.ara("Python").mod for _ in range(2)] == ["hibrit", "seyrek"]
    assert cagrilar == [len(modul.sentetik_ilanlar()), 1]


# --- Eşzamanlılık: aynı oturumda çakışan Streamlit çalıştırmaları ---

SURE = 10  # İş parçacıklarını beklemenin üst sınırı (sn)


def test_gec_biten_analiz_yeni_cvye_yazilmaz():
    """A analiz edilirken B yüklenip onaylanır; A'nın sonucu B'ye kaydedilemez."""
    o, basladi, devam = Oturum(), Event(), Event()
    a, b = cv_onizleme_hazirla("Beceriler: Python"), cv_onizleme_hazirla("Beceriler: Java")

    def yavas_model(**_):
        basladi.set()
        assert devam.wait(SURE)
        return CVYapisi(teknik_beceriler=[{"ad": "Python"}])

    def analiz():
        onizleme, onay, izin = o.onizleme, o.cv_onayi, o.aktarim_izni
        o.cikarim_kaydet(
            cv_bilgilerini_cikar(onizleme, sinirli(o, yanit=yavas_model), onay), onizleme.ozet, izin=izin
        )

    o.cv_ayarla(a)
    o.cv_onayla(a.ozet)
    izin_al(o)
    with ThreadPoolExecutor(1) as havuz:
        eski = havuz.submit(analiz)
        try:
            assert basladi.wait(SURE)
            # Model yanıtı beklenirken kilit tutulmaz; kullanıcı CV'yi değiştirebilir.
            o.cv_ayarla(b)
            o.cv_onayla(b.ozet)
        finally:
            devam.set()
        with pytest.raises(OturumHatasi, match="önceki CV"):
            eski.result(SURE)
    assert o.onizleme == b and o.cv_onayi.onizleme_ozeti == b.ozet and o.cikarim is None


def test_eski_cvnin_skoru_ve_onerileri_yeni_cvye_yazilmaz(dolu, s):
    """İlan aynı kaldığı için ilan kimliği denetimi bu durumu tek başına yakalayamaz."""
    eski_cikarim, gereksinimler = dolu.cikarim, dolu.gereksinimler
    yeni = cv_onizleme_hazirla(s.onizleme.maskeli_metin + "\nJava")
    dolu.cv_ayarla(yeni)
    dolu.cv_onayla(yeni.ozet)
    dolu.cikarim_kaydet(cikarim_yap(s.cv), yeni.ozet, izin=izin_al(dolu))
    with pytest.raises(OturumHatasi, match="ilan analizine"):
        dolu.uyum_kaydet(
            s.uyum, BUGUN, onizleme_ozeti=yeni.ozet, cikarim=eski_cikarim, gereksinimler=gereksinimler
        )
    assert dolu.uyum is None
    # İçeriği eşit olsa da yeni CV'nin skoru ayrı bir nesnedir.
    yeni_uyum = s.uyum.model_copy()
    dolu.uyum_kaydet(yeni_uyum, BUGUN, **skor_girdileri(dolu))
    with pytest.raises(OturumHatasi, match="önceki skora"):
        dolu.onerileri_kaydet(s.oneriler, uyum=s.uyum)
    assert dolu.oneriler is None


def test_eski_cv_metniyle_hesaplanan_skor_kaydedilmez(dolu):
    """Analiz ve gereksinimler güncel olsa da skor eski CV metninden hesaplanmış olabilir."""
    eski = dolu.onizleme
    yeni = cv_onizleme_hazirla("Beceriler: Java, Python")
    dolu.cv_ayarla(yeni)
    dolu.cv_onayla(yeni.ozet)
    dolu.cikarim_kaydet(cikarim_yap(CVYapisi(teknik_beceriler=[{"ad": "Java"}, {"ad": "Python"}])), yeni.ozet, izin=izin_al(dolu))
    guncel = skor_girdileri(dolu)

    def hesapla(onizleme):
        return uyum_skoru_hesapla(
            dolu.cikarim.cv, onizleme.maskeli_metin, dolu.ilan, dolu.gereksinimler, referans_tarihi=BUGUN
        )

    karma, dogru = hesapla(eski), hesapla(yeni)
    assert karma != dogru
    with pytest.raises(OturumHatasi, match="önceki CV metnine"):
        dolu.uyum_kaydet(karma, BUGUN, **guncel | {"onizleme_ozeti": eski.ozet})
    assert bos(dolu, *SONUCLAR)

    dolu.uyum_kaydet(dogru, BUGUN, **guncel)
    # Geç gelen eski skor, kaydedilmiş doğru skoru da silmez.
    with pytest.raises(OturumHatasi, match="önceki CV metnine"):
        dolu.uyum_kaydet(karma, BUGUN, **guncel | {"onizleme_ozeti": eski.ozet})
    assert dolu.uyum is dogru and dolu.referans_tarihi == BUGUN


def test_sonuc_denetimi_ile_kaydi_arasina_cv_degisikligi_giremez():
    class Duraklayan(Oturum):
        """`cikarim_kaydet` denetimi geçtikten sonra, yazmadan önce bekler."""

        duraklat = False

        def _uyumu_sil(self):
            if self.duraklat:
                self.duraklat = False
                denetim_gecti.set()
                cv_degisti.wait(0.3)
            super()._uyumu_sil()

    denetim_gecti, cv_degisti = Event(), Event()
    o = Duraklayan()
    a, b = cv_onizleme_hazirla("Beceriler: Python"), cv_onizleme_hazirla("Beceriler: Java")
    o.cv_ayarla(a)
    o.cv_onayla(a.ozet)
    izin = izin_al(o)
    o.duraklat = True

    def cv_degistir():
        assert denetim_gecti.wait(SURE)
        o.cv_ayarla(b)
        cv_degisti.set()

    with ThreadPoolExecutor(2) as havuz:
        isler = [havuz.submit(cv_degistir), havuz.submit(o.cikarim_kaydet, cikarim_yap(CVYapisi()), a.ozet, izin=izin)]
        for is_ in isler:
            is_.result(SURE)
    assert o.onizleme == b and bos(o, "cv_onayi", "cikarim")


def test_onbellek_temizligi_gunluk_siniri_sifirlamaz(monkeypatch):
    for ad, deger in (LLM_ORTAMI | {"GUNLUK_ISTEK_SINIRI": "1"}).items():
        monkeypatch.setenv(ad, deger)
    monkeypatch.setattr(LLMIstemcisi, "yapilandirilmis_yanit", lambda *_, **__: "tamam")
    assert modul.istemci_olustur(Oturum()).yapilandirilmis_yanit(object, "s", "k") == "tamam"
    assert modul._EMBEDDING_SAYACI.hak_al(1)
    st.cache_resource.clear()
    st.cache_data.clear()
    with pytest.raises(KullanimSiniriHatasi, match="günlük"):
        modul.istemci_olustur(Oturum()).yapilandirilmis_yanit(object, "s", "k")
    assert not modul._EMBEDDING_SAYACI.hak_al(1)


def yavas_alan(ad):
    """Okuma ile yazma arasını açar; kilit yoksa çakışma şansa kalmadan ortaya çıkar."""

    def oku(nesne):
        deger = nesne.__dict__[ad]
        time.sleep(0.002)
        return deger

    return property(oku, lambda nesne, deger: nesne.__dict__.__setitem__(ad, deger))


def paralel(islev, adet=16):
    """İşlevi aynı anda başlayan `adet` iş parçacığında çalıştırır; kilitlenme testi düşürür."""
    engel, sonuclar = Barrier(adet), []

    def calistir():
        engel.wait(SURE)
        sonuclar.append(islev())

    isler = [Thread(target=calistir, daemon=True) for _ in range(adet)]
    for is_ in isler:
        is_.start()
    son = time.monotonic() + SURE
    for is_ in isler:
        is_.join(max(0, son - time.monotonic()))
    assert len(sonuclar) == adet, "İş parçacıkları tamamlanmadı"
    return sonuclar


def test_gunluk_sayac_denetimi_ve_artisi_atomiktir():
    class YavasSayac(GunlukSayac):
        _adet = yavas_alan("_adet")

    sayac = YavasSayac()
    assert sum(paralel(lambda: sayac.hak_al(3))) == 3 and sayac._adet == 3


def test_oturum_siniri_paralel_isteklerde_asilmaz():
    class YavasOturum(Oturum):
        kullanilan_istek = yavas_alan("kullanilan_istek")

    oturum, sayac, cagrilar = YavasOturum(), GunlukSayac(), []
    istemci = sinirli(oturum, sayac, yanit=lambda **k: cagrilar.append(k), oturum=3, gunluk=100)

    def iste():
        try:
            istemci.yapilandirilmis_yanit(object, "s", "k")
        except KullanimSiniriHatasi:
            return False
        return True

    assert sum(paralel(iste)) == len(cagrilar) == oturum.kullanilan_istek == 3
    assert sayac._adet == 3  # Reddedilen istek günlük hakkı da harcamaz.


def test_paralel_oturumlar_ortak_sayacta_kilitlenmez():
    """Oturum ve sayaç kilitleri birlikte alınırken başka metotlar da çalışır."""
    oturumlar, sayac = [Oturum() for _ in range(4)], GunlukSayac()
    a, b = cv_onizleme_hazirla("Beceriler: Python"), cv_onizleme_hazirla("Beceriler: Java")

    def karisik():
        for _ in range(25):
            for o in oturumlar:
                o.istek_hakki_al(KullanimSinirlari(oturum=10_000, gunluk=10_000), sayac)
                o.cv_ayarla(a)
                o.cv_ayarla(b)
                o.verileri_temizle()

    paralel(karisik, adet=8)
    assert [o.kullanilan_istek for o in oturumlar] == [200] * 4 and sayac._adet == 800


# --- Paket güncel girdilere ait olmalıdır ---


def test_eski_kararli_paket_kaydedilemez(dolu, s):
    eski = dolu.paket
    karar(karar(s, "Kubernetes"), "Python", "red")
    dolu.onerileri_kaydet(s.oneriler, uyum=dolu.uyum)
    with pytest.raises(OturumHatasi, match="uyuşmuyor") as hata:
        dolu.paket_kaydet(eski)
    assert dolu.paket is None and "Python" not in str(hata.value)
    guncel = olustur(s)
    dolu.paket_kaydet(guncel)
    assert dolu.paket == guncel


def test_paket_ayni_ayarlarla_dogrulanir(dolu, s):
    ayarlar = PaketAyarlari(uyum_esigi=60)
    paket = olustur(s, ayarlar=ayarlar)
    with pytest.raises(OturumHatasi):
        dolu.paket_kaydet(paket)
    dolu.paket_kaydet(paket, ayarlar=ayarlar)
    assert dolu.paket == paket


def test_dogrulama_surerken_karar_degisirse_paket_kaydedilmez(dolu, s, monkeypatch):
    ozgun, basladi, devam = modul.basvuru_paketi_dogrula, Event(), Event()
    eski = dolu.paket

    def yavas_dogrula(*args, **kwargs):
        ozgun(*args, **kwargs)
        basladi.set()
        assert devam.wait(SURE)

    monkeypatch.setattr(modul, "basvuru_paketi_dogrula", yavas_dogrula)
    with ThreadPoolExecutor(2) as havuz:
        kayit = havuz.submit(dolu.paket_kaydet, eski)
        try:
            assert basladi.wait(SURE)
            # Doğrulama kilidi tutmaz; karar değişikliği beklemeden tamamlanır.
            yeni = karar(s, "Python", "red").oneriler
            havuz.submit(dolu.onerileri_kaydet, yeni, uyum=dolu.uyum).result(SURE)
        finally:
            devam.set()
        with pytest.raises(OturumHatasi, match="uyuşmuyor"):
            kayit.result(SURE)
    assert dolu.paket is None and dolu.oneriler == yeni


# --- Yedek sağlayıcı, HTTP sınırları ve kullanım kayıtları (yerel sahte sunucularla) ---

FIYAT = ModelFiyati(model="m", girdi=Decimal("0.30"), cikti=Decimal("2.50"))
BASARILI = json_yanit(ham(usage=USAGE | {"cost": 0.002}))
GECERSIZ = json_yanit(ham({"deger": "x"}))


@pytest.fixture
def ikili():
    """Birincil (OpenRouter) ve yedek (Gemini) sahte sunucu."""
    sunucular = [Sunucu(), Sunucu()]
    for sunucu in sunucular:
        sunucu.yanit = BASARILI
    yield sunucular
    for sunucu in sunucular:
        sunucu.http.shutdown()
        sunucu.http.server_close()


def yedekli(ikili, oturum, sayac=None, yedek=True, ayar=None, **sinirlar):
    return SinirliIstemci(
        ikili[0].ayarlar(**(ayar or {})), oturum, KullanimSinirlari(**sinirlar), sayac or GunlukSayac(),
        yedek=ikili[1].ayarlar(saglayici="gemini", fiyat=FIYAT) if yedek else None,
    )  # fmt: skip


def iste(istemci):
    return istemci.yapilandirilmis_yanit(Cikti, "s", KANARYA).deger


def hata_al(istemci):
    with pytest.raises(LLMHatasi) as hata:
        iste(istemci)
    assert hata.value.__cause__ is None and hata.value.__context__ is None
    return hata.value


def istekler(ikili):
    return [s.istek for s in ikili]


def sonuclar(oturum):
    return [[(k.saglayici, k.sonuc) for k in analiz] for analiz in oturum.kullanim_kayitlari]


def test_birincil_basariliysa_yedege_istek_gitmez(ikili):
    o, sayac = Oturum(), GunlukSayac()
    assert iste(yedekli(ikili, o, sayac)) == 3
    assert istekler(ikili) == [1, 0] and (o.kullanilan_istek, sayac._adet) == (1, 1)
    assert sonuclar(o) == [[("openrouter", "basarili")]]


@pytest.mark.parametrize("durum", [d for d, tur in HTTP_TURLERI.items() if d in (408, 429) or d >= 500])
def test_gecici_hatada_yedege_bir_kez_gecilir(ikili, durum):
    o, sayac = Oturum(), GunlukSayac()
    ikili[0].yanit = json_yanit(b"{}", durum, Retry_After=30)
    bas = time.monotonic()
    assert iste(yedekli(ikili, o, sayac)) == 3 and time.monotonic() - bas < 5
    assert istekler(ikili) == [1, 1] and (o.kullanilan_istek, sayac._adet) == (1, 2)
    assert [s for s, _ in sonuclar(o)[0]] == ["openrouter", "gemini"]


@pytest.mark.parametrize(
    "yanit, ayar",
    [(lambda h: time.sleep(1), {"zaman_asimi": 0.2}), (damlatan({"deger": 1}, 1), {"toplam_sure": 0.3}),
     (lambda h: h.connection.close(), {}), (json_yanit(b'{"error": {"code": 503}}'), {})],
)  # fmt: skip
def test_zaman_asimi_baglanti_hatasi_ve_200_icindeki_5xx_yedege_gecer(ikili, yanit, ayar):
    ikili[0].yanit, o = yanit, Oturum()
    assert iste(yedekli(ikili, o, ayar=ayar)) == 3 and istekler(ikili) == [1, 1]


@pytest.mark.parametrize("durum", [d for d in HTTP_TURLERI if d < 500 and d not in (408, 429)])
def test_kalici_hatada_yedege_gecilmez(ikili, durum):
    ikili[0].yanit, o, sayac = json_yanit(b"{}", durum), Oturum(), GunlukSayac()
    hata_al(yedekli(ikili, o, sayac))
    assert istekler(ikili) == [1, 0] and (o.kullanilan_istek, sayac._adet) == (1, 1)


@pytest.mark.parametrize(
    "yanit, adet",
    [(GECERSIZ, 2), (json_yanit(ham(finish="length")), 1), (json_yanit(ham(finish="content_filter")), 1),
     (json_yanit(b'{"error": {"code": 402}}'), 1), (json_yanit(b"<html>"), 1), (json_yanit(b" " * 3_000_000), 1),
     (json_yanit(ham(choices=[{"index": 0, "finish_reason": "stop"}])), 1), (json_yanit(b"x", Content_Encoding="gzip"), 1)],
)  # fmt: skip
def test_kullanilamayan_yanit_yedege_gonderilmez(ikili, yanit, adet):
    ikili[0].yanit = yanit
    hata_al(yedekli(ikili, Oturum()))
    assert istekler(ikili) == [adet, 0]


def test_yedek_de_basarisizsa_ucuncu_gecis_olmaz(ikili):
    ikili[0].yanit, ikili[1].yanit, o = json_yanit(b"{}", 503), json_yanit(b"{}", 429), Oturum()
    hata = hata_al(yedekli(ikili, o))
    assert hata.tur == "hiz_siniri" and "gemini" in str(hata) and istekler(ikili) == [1, 1]
    assert maliyet_ozeti(o.kullanim_kayitlari[0]).metin() == "hesaplanamadı (2 istek bilinmiyor)"


@pytest.fixture
def beklemesiz(monkeypatch):
    monkeypatch.setattr("app.oturum.SUNUCU_HATASI_BEKLEMELERI", (0.01, 0.01, 0.01))


def test_yedek_tanimli_degilse_sunucu_hatasi_sinirli_yeniden_denenir(ikili, beklemesiz):
    ikili[0].yanit, o, sayac = json_yanit(b"{}", 503), Oturum(), GunlukSayac()
    assert hata_al(yedekli(ikili, o, sayac, yedek=False)).tur == "sunucu"
    assert istekler(ikili) == [4, 0] and (o.kullanilan_istek, sayac._adet) == (1, 4)


def test_yedeksiz_gecici_sunucu_hatasindan_sonra_yanit_alinir(ikili, beklemesiz):
    hata, o = json_yanit(b"{}", 503), Oturum()
    ikili[0].yanit = sirayla(hata, hata, hata, BASARILI)
    assert iste(yedekli(ikili, o, yedek=False)) == 3 and o.kullanilan_istek == 1
    assert [s for _, s in sonuclar(o)[0]] == ["sunucu", "sunucu", "sunucu", "basarili"]


@pytest.mark.parametrize("durum", [400, 401, 403, 404, 429])
def test_yedeksiz_diger_hatalar_yeniden_denenmez(ikili, beklemesiz, durum):
    ikili[0].yanit = json_yanit(b"{}", durum)
    hata_al(yedekli(ikili, Oturum(), yedek=False))
    assert istekler(ikili) == [1, 0]


def test_gecersiz_ciktiyla_birlikte_de_dort_istek_asilmaz(ikili, beklemesiz):
    hata = json_yanit(b"{}", 503)
    ikili[0].yanit = sirayla(GECERSIZ, hata, GECERSIZ, hata, BASARILI)
    assert hata_al(yedekli(ikili, Oturum(), yedek=False)).tur == "sunucu" and istekler(ikili) == [4, 0]


def test_bekleme_sirasinda_kalkan_izin_yeniden_denemeyi_engeller(ikili, monkeypatch):
    monkeypatch.setattr("app.oturum.SUNUCU_HATASI_BEKLEMELERI", (5.0,))
    ikili[0].yanit, bas = json_yanit(b"{}", 503), time.monotonic()
    istemci = yedekli(ikili, Oturum(), yedek=False).izinle(lambda: time.monotonic() - bas < 0.6)
    assert isinstance(hata_al(istemci), IslemIptalHatasi)
    assert istekler(ikili) == [1, 0] and time.monotonic() - bas < 3


def test_yeniden_deneme_toplam_sureyi_asmaz(ikili, monkeypatch):
    monkeypatch.setattr("app.oturum.SUNUCU_HATASI_BEKLEMELERI", (0.1, 5.0))
    ikili[0].yanit, bas = json_yanit(b"{}", 503), time.monotonic()
    assert hata_al(yedekli(ikili, Oturum(), yedek=False, ayar={"toplam_sure": 1.0})).tur == "sunucu"
    assert istekler(ikili) == [2, 0] and time.monotonic() - bas < 1.5


def en_kotu(ikili):
    ikili[0].yanit, ikili[1].yanit = sirayla(GECERSIZ, json_yanit(b"{}", 503)), GECERSIZ


def test_en_kotu_durumda_dort_istek_ve_tek_analiz_hakki(ikili):
    en_kotu(ikili)
    o, sayac = Oturum(), GunlukSayac()
    assert hata_al(yedekli(ikili, o, sayac)).tur == "gecersiz_cikti"
    assert istekler(ikili) == [2, 2] and (o.kullanilan_istek, sayac._adet) == (1, 4)
    assert [len(analiz) for analiz in o.kullanim_kayitlari] == [4]


def test_cagiran_daha_cok_deneme_istese_de_sinir_korunur(ikili):
    ikili[0].yanit = GECERSIZ
    with pytest.raises(LLMHatasi):
        yedekli(ikili, Oturum()).yapilandirilmis_yanit(Cikti, "s", "k", deneme=9)
    assert istekler(ikili) == [2, 0]


def test_gecersiz_sertifikada_yedege_gecilmez(ikili, monkeypatch):
    import ssl

    def patla(*_, **__):
        raise ssl.SSLCertVerificationError("sertifika")

    monkeypatch.setattr("httpx2.AsyncHTTPTransport.handle_async_request", patla)
    o = Oturum()
    assert hata_al(yedekli(ikili, o)).tur == "sertifika" and sonuclar(o) == [[("openrouter", "sertifika")]]


def test_cagiran_kendi_denetimiyle_sinirlari_atlayamaz(ikili):
    sahte = IstekDenetimi(once=lambda: None, gecerli=lambda: True, kaydet=lambda _: None)
    ikili[0].yanit, o, sayac = GECERSIZ, Oturum(), GunlukSayac()
    with pytest.raises(LLMHatasi):
        yedekli(ikili, o, sayac).yapilandirilmis_yanit(Cikti, "s", "k", denetim=sahte)
    assert sayac._adet == 2 and len(o.kullanim_kayitlari) == 1


def test_islem_sinirlari_istek_katmanindan_bagimsiz_uygulanir():
    """Kütüphane beklenenden çok istek denese bile kapı toplam 4, sağlayıcı başına 2 isteğe izin verir."""
    islem = modul._Islem(Oturum(), KullanimSinirlari(), GunlukSayac(), None)

    def dene(adet=5):
        gecen = 0
        for _ in range(adet):
            try:
                islem.istekten_once()
                gecen += 1
            except KullanimSiniriHatasi:
                pass
        return gecen

    assert dene() == 2
    islem.yedege_gec()
    assert dene() == 2
    islem.yedege_gec()
    assert dene() == 0 and islem._sayac._adet == 3  # İlk isteğin hakkı işlem başında alınır.


def test_islem_siniri_paralel_denemelerde_asilmaz():
    class YavasSayac(GunlukSayac):
        def hak_al(self, sinir):
            time.sleep(0.02)
            return super().hak_al(sinir)

    islem = modul._Islem(Oturum(), KullanimSinirlari(), YavasSayac(), None)

    def dene():
        try:
            islem.istekten_once()
        except KullanimSiniriHatasi:
            return False
        return True

    assert sum(paralel(dene)) == 2


@pytest.mark.parametrize("gunluk, beklenen", [(1, [1, 0]), (2, [2, 0]), (3, [2, 1]), (4, [2, 2])])
def test_gunluk_sinir_islem_ortasinda_dolarsa_yeni_istek_gitmez(ikili, gunluk, beklenen):
    en_kotu(ikili)
    sayac = GunlukSayac()
    hata = hata_al(yedekli(ikili, Oturum(), sayac, gunluk=gunluk))
    assert istekler(ikili) == beklenen and sayac._adet == gunluk
    assert isinstance(hata, KullanimSiniriHatasi) == (gunluk < 4)


def test_paralel_analizlerde_sayac_ve_kayitlar_karismaz(ikili):
    """Tek istemciyi paylaşan 8 analiz: her biri kendi dört istek sınırıyla çalışır."""
    ikili[0].yanit, ikili[1].yanit = json_yanit(b"{}", 503), GECERSIZ
    o, sayac = Oturum(), GunlukSayac()
    istemci = yedekli(ikili, o, sayac)
    assert {h.tur for h in paralel(lambda: hata_al(istemci), adet=8)} == {"gecersiz_cikti"}
    assert istekler(ikili) == [8, 16] and (o.kullanilan_istek, sayac._adet) == (8, 24)
    beklenen = [("openrouter", "sunucu"), ("gemini", "gecersiz_cikti"), ("gemini", "gecersiz_cikti")]
    assert sonuclar(o) == [beklenen] * 8


def test_paralel_oturumlar_gunluk_http_sinirini_asamaz(ikili):
    en_kotu(ikili)
    ikili[0].yanit, oturumlar, sayac = json_yanit(b"{}", 503), [Oturum() for _ in range(8)], GunlukSayac()
    kuyruk = list(oturumlar)
    paralel(lambda: hata_al(yedekli(ikili, kuyruk.pop(), sayac, gunluk=10)), adet=8)
    assert sum(istekler(ikili)) == sayac._adet == 10
    assert sum(len(a) for o in oturumlar for a in o.kullanim_kayitlari) == 10


def test_birincil_ve_yedek_toplaminda_birimler_ayri_kalir(ikili):
    ikili[0].yanit, o = sirayla(json_yanit(ham({"deger": "x"}, usage=USAGE | {"cost": 0.002})), json_yanit(b"{}", 503)), Oturum()
    iste(yedekli(ikili, o))
    ozet = maliyet_ozeti(o.kullanim_kayitlari[0])
    assert (ozet.gercek_kredi, ozet.tahmini_usd, ozet.bilinmeyen) == (Decimal("0.002"), Decimal("0.0008"), 1)
    assert ozet.metin().endswith("maliyeti bilinmeyen 1 istek dahil değil")


# --- İzin ---


def test_izin_yoksa_hak_dusmez_ve_istek_gitmez(ikili):
    o, sayac = Oturum(), GunlukSayac()
    assert isinstance(hata_al(yedekli(ikili, o, sayac).izinle(lambda: False)), IslemIptalHatasi)
    assert istekler(ikili) == [0, 0] and (o.kullanilan_istek, sayac._adet) == (0, 0)


@pytest.mark.parametrize("durum, beklenen", [(GECERSIZ, [1, 0]), (json_yanit(b"{}", 503), [1, 0])])
def test_yanit_gelirken_kalkan_izin_duzeltmeyi_ve_yedegi_engeller(ikili, durum, beklenen):
    izin = [True]

    def yanit(h):
        izin[0] = False
        durum(h)

    ikili[0].yanit, sayac = yanit, GunlukSayac()
    assert isinstance(hata_al(yedekli(ikili, Oturum(), sayac).izinle(lambda: izin[0])), IslemIptalHatasi)
    assert istekler(ikili) == beklenen and sayac._adet == 1


def test_yedek_yanit_beklerken_kalkan_izin_baglantiyi_keser(ikili):
    izin = [True]

    def yavas(h):
        izin[0] = False
        damlatan({"deger": 3}, 5)(h)

    ikili[0].yanit, ikili[1].yanit, o = json_yanit(b"{}", 503), yavas, Oturum()
    bas = time.monotonic()
    assert isinstance(hata_al(yedekli(ikili, o).izinle(lambda: izin[0])), IslemIptalHatasi)
    assert time.monotonic() - bas < 2 and ikili[1].kopan.wait(2) and istekler(ikili) == [1, 1]
    assert sonuclar(o) == [[("openrouter", "sunucu"), ("gemini", "iptal")]]


def test_izin_yalnizca_kopyaya_baglanir(ikili):
    istemci = yedekli(ikili, Oturum())
    hata_al(istemci.izinle(lambda: False))
    assert iste(istemci) == 3


def test_onay_gecerliligi_nesne_ve_yukleme_ile_denetlenir(s):
    o = Oturum()
    assert o.analiz_girdisi() == (None, None, 0)
    o.cv_yukle(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    _, onay, yukleme = o.analiz_girdisi()
    assert o.onay_gecerli(onay, yukleme)
    assert not o.onay_gecerli(onay.model_copy(), yukleme) and not o.onay_gecerli(onay, yukleme + 1)
    o.cv_onayini_geri_al()
    assert not o.onay_gecerli(onay, yukleme) and not o.onay_gecerli(None, yukleme)


def test_cift_tiklanan_onay_suren_analizi_iptal_etmez(s):
    o = Oturum()
    o.cv_yukle(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    onay = o.cv_onayi
    o.cv_onayla(s.onizleme.ozet)
    assert o.cv_onayi is onay


# --- Kayıtların saklanması ---


def test_silme_kayitlari_temizler_gec_biten_islem_geri_yazamaz(ikili):
    o = Oturum()

    def sil(h):
        o.verileri_temizle()
        BASARILI(h)

    istemci = yedekli(ikili, o)
    iste(istemci)
    ikili[0].yanit = sil
    iste(istemci)
    assert o.kullanim_kayitlari == [] and o.kullanilan_istek == 2


def test_kayit_ve_log_kisisel_veri_anahtar_veya_kimlik_icermez(ikili, caplog):
    caplog.set_level(logging.INFO, logger="beai.kullanim")
    hata_govdesi = json.dumps({"error": {"message": KANARYA}, "model": KANARYA, "usage": {"prompt_tokens": KANARYA}})
    ikili[0].yanit = json_yanit(hata_govdesi.encode(), 503)
    ikili[1].yanit, o = json_yanit(ham(model="Sahte-Ad")), Oturum()
    iste(yedekli(ikili, o))
    satirlar = [k.getMessage() for k in caplog.records if k.name == "beai.kullanim"]
    assert len(satirlar) == 2 and "sonuc=sunucu" in satirlar[0] and "sonuc=basarili" in satirlar[1]
    for gizli in (KANARYA, ANAHTAR, "Sahte-Ad", "oturum", "127.0.0.1"):
        assert not [k for k in caplog.records if gizli in k.getMessage()]
    # Yeni alan eklenirse kişisel veri taşıyıp taşımadığı burada bilinçli olarak değerlendirilmelidir.
    assert set(vars(o.kullanim_kayitlari[0][0])) == {
        "saglayici", "istenen_model", "donen_model", "girdi_token", "cikti_token", "toplam_token",
        "sure_ms", "sonuc", "maliyet", "maliyet_kaynagi",
    }  # fmt: skip


# --- Uygulama ayarları ---

YEDEK_ORTAMI = {"LLM_YEDEK_PROVIDER": "gemini", "LLM_YEDEK_API_KEY": "yedek-anahtar", "LLM_YEDEK_MODEL": "y"}


def ortamla(monkeypatch, **ek):
    for ad, deger in (LLM_ORTAMI | ek).items():
        monkeypatch.setenv(ad, deger)
    return modul.istemci_olustur(Oturum())


def test_onaylanan_sinirlar_uygulanir(monkeypatch):
    istemci = ortamla(monkeypatch, **YEDEK_ORTAMI)
    for a, sure in ((istemci.ayarlar, 240), (istemci.yedek.ayarlar, 60)):
        assert (a.toplam_sure, a.zaman_asimi, a.max_tokens) == (sure, sure, 16_000)
    assert istemci.saglayici_adlari == ("OpenRouter", "Google Gemini")
    assert (modul.AZAMI_ANALIZ_ISTEGI, modul.AZAMI_SAGLAYICI_ISTEGI) == (4, 2)
    assert "yedek-anahtar" not in repr(istemci) and ANAHTAR not in repr(istemci)


def test_ortam_degerleri_sinirlari_dusurebilir_ama_asamaz(monkeypatch):
    a = ortamla(monkeypatch, LLM_TOTAL_TIMEOUT="500", LLM_TIMEOUT="400", LLM_MAX_TOKENS="99999").ayarlar
    assert (a.toplam_sure, a.zaman_asimi, a.max_tokens) == (240, 240, 16_000)
    a = ortamla(monkeypatch, LLM_TOTAL_TIMEOUT="40", LLM_TIMEOUT="30", LLM_MAX_TOKENS="500").ayarlar
    assert (a.toplam_sure, a.zaman_asimi, a.max_tokens) == (40, 30, 500)


def test_yedeksiz_istemci_tek_saglayici_adi_verir(monkeypatch):
    istemci = ortamla(monkeypatch)
    assert istemci.yedek is None and istemci.saglayici_adlari == ("OpenRouter",)


def test_yarim_yedek_ayari_sessizce_yok_sayilmaz(monkeypatch):
    with pytest.raises(LLMYapilandirmaHatasi, match="LLM_YEDEK"):
        ortamla(monkeypatch, LLM_YEDEK_PROVIDER="gemini")


# --- Açık aktarım izni ---


def onayli(s):
    o = Oturum()
    o.cv_yukle(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    return o


def test_izin_onaysiz_baska_metne_veya_bilinmeyen_saglayiciya_verilemez(s):
    o = Oturum()
    with pytest.raises(OturumHatasi):
        o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.cv_yukle(s.onizleme)
    with pytest.raises(OturumHatasi):
        o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.cv_onayla(s.onizleme.ozet)
    for ozet, saglayicilar in ((cv_onizleme_hazirla("Başka").ozet, SAGLAYICI), (s.onizleme.ozet, ()),
                               (s.onizleme.ozet, ("Bilinmeyen",))):  # fmt: skip
        with pytest.raises(OturumHatasi):
            o.aktarim_izni_ver(ozet, SURUM, saglayicilar)
    assert o.aktarim_izni is None
    izin = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, ("OpenRouter", "Google Gemini"))
    assert izin.onay is o.cv_onayi and izin.onizleme_ozeti == s.onizleme.ozet
    assert (izin.metin_surumu, izin.saglayicilar) == (SURUM, ("OpenRouter", "Google Gemini"))
    assert s.onizleme.maskeli_metin not in repr(izin)


@pytest.mark.parametrize(
    "degistir",
    [
        lambda o: o.cv_yukle(cv_onizleme_hazirla("Beceriler: Java")),  # yeni CV
        lambda o: o.cv_yukle(o.onizleme),  # aynı metin yeniden yüklendi
        lambda o: o.cv_degistir(o.onizleme.ozet, cv_onizleme_hazirla("Ek maskeli CV")),  # ek maskeleme
        lambda o: o.cv_degistir(o.onizleme.ozet, None),  # ret
        Oturum.cv_onayini_geri_al,
        Oturum.aktarim_iznini_geri_cek,
        Oturum.verileri_temizle,
    ],
)
def test_izin_cv_onay_veya_oturum_degisince_gecersiz_olur(dolu, degistir):
    izin, onay, yukleme = dolu.aktarim_izni, dolu.cv_onayi, dolu.yukleme_sayisi
    assert dolu.izin_gecerli(izin, onay, yukleme)
    degistir(dolu)
    assert dolu.aktarim_izni is None and not dolu.izin_gecerli(izin, onay, yukleme)
    assert bos(dolu, "cikarim", *SONUCLAR)


def test_yeniden_onaylanan_ayni_metin_icin_yeni_izin_gerekir(s):
    o = onayli(s)
    izin = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.cv_onayini_geri_al()
    o.cv_onayla(s.onizleme.ozet)
    assert o.aktarim_izni is None and not o.izin_gecerli(izin, o.cv_onayi, o.yukleme_sayisi)


def test_ayni_izin_yenilenmez_farkli_izin_sonucu_siler(s):
    o = onayli(s)
    izin = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=izin)
    assert o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI) is izin and o.cikarim is not None
    for surum, saglayicilar in (("yeni-surum", SAGLAYICI), ("yeni-surum", ("OpenRouter", "Google Gemini"))):
        yeni = o.aktarim_izni_ver(s.onizleme.ozet, surum, saglayicilar)
        assert yeni is not izin and o.cikarim is None and not o.izin_gecerli(izin, o.cv_onayi, o.yukleme_sayisi)
        izin = yeni


def test_izin_geri_cekilince_sonuc_silinir_gec_kalan_geri_cekme_yeni_izni_silmez(s):
    o = onayli(s)
    eski = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=eski)
    o.aktarim_iznini_geri_cek()
    assert o.aktarim_izni is None and o.cikarim is None and o.cv_onayi is not None
    yeni = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    assert yeni is not eski
    o.aktarim_iznini_geri_cek(eski)
    assert o.aktarim_izni is yeni


def test_cikarim_yalnizca_basladigi_izne_kaydedilir(s):
    o = onayli(s)
    eski = o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    o.aktarim_iznini_geri_cek()
    with pytest.raises(OturumHatasi, match="Aktarım izni"):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=eski)
    o.aktarim_izni_ver(s.onizleme.ozet, SURUM, SAGLAYICI)
    with pytest.raises(OturumHatasi):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=eski)
    assert o.cikarim is None


def test_cikarim_izin_verilmeden_kaydedilemez(s):
    o = onayli(s)
    with pytest.raises(TypeError):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet)
    with pytest.raises(TypeError):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi)
    # Oturumda geçerli izin olsa bile kayıt, izni kendisi doğrular.
    izin_al(o)
    with pytest.raises(OturumHatasi, match="Aktarım izni"):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=None)
    assert o.cikarim is None


def test_cikarim_baska_oturumun_izniyle_kaydedilemez(s):
    o, baska = onayli(s), onayli(s)
    izin_al(o)
    with pytest.raises(OturumHatasi, match="Aktarım izni"):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=izin_al(baska))
    assert o.cikarim is None and baska.cikarim is None


def test_cikarim_onay_degisince_eski_izinle_kaydedilemez(s):
    o = onayli(s)
    eski = izin_al(o)
    o.cv_onayini_geri_al()
    o.cv_onayla(s.onizleme.ozet)
    for izin in (eski, None):
        with pytest.raises(OturumHatasi):
            o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=izin)
    yeni = izin_al(o)
    with pytest.raises(OturumHatasi):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=eski)
    assert o.cikarim is None
    # Güncel nesnelere ait olmayan, elle kurulmuş izin de kabul edilmez.
    sahte = modul.AktarimIzni(o.cv_onayi, s.onizleme.ozet, SURUM, SAGLAYICI)
    with pytest.raises(OturumHatasi, match="Aktarım izni"):
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, izin=sahte)
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi, izin=yeni)
    assert o.cikarim is not None and o.aktarim_izni is yeni


def test_saglayici_adlari_istemci_kurmadan_okunur(monkeypatch):
    def yasak(*_, **__):
        raise AssertionError("istemci kurulmamalı")

    for hedef in ("app.oturum.SinirliIstemci", "app.oturum.istemci_olustur", "openai.OpenAI"):
        monkeypatch.setattr(hedef, yasak)
    assert modul.saglayici_adlarini_oku(LLM_ORTAMI) == ("OpenRouter",)
    assert modul.saglayici_adlarini_oku(LLM_ORTAMI | YEDEK_ORTAMI) == ("OpenRouter", "Google Gemini")
    for ad, deger in (LLM_ORTAMI | YEDEK_ORTAMI).items():
        monkeypatch.setenv(ad, deger)
    assert modul.saglayici_adlarini_oku() == ("OpenRouter", "Google Gemini")


@pytest.mark.parametrize(
    "ortam", [{}, {"LLM_PROVIDER": "openrouter"}, LLM_ORTAMI | {"LLM_YEDEK_PROVIDER": "gemini"}]
)
def test_saglayici_ayari_eksikse_anahtar_icermeyen_hata_verir(ortam):
    with pytest.raises(LLMYapilandirmaHatasi) as hata:
        modul.saglayici_adlarini_oku(ortam)
    assert ANAHTAR not in str(hata.value)
