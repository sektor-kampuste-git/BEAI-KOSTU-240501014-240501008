"""app/oturum.py testleri. Veriler sentetiktir; gerçek API çağrısı yoktur."""

import inspect
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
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
from core.llm import LLMHatasi, LLMIstemcisi, LLMYapilandirmaHatasi, ayarlari_yukle
from core.rag import kanitlari_dogrula, manuel_ilan_olustur
from core.uyum_skoru import uyum_skoru_hesapla
from tests.test_basvuru_paketi import BUGUN, karar, olustur, senaryo

MAIN = Path(__file__).resolve().parent.parent / "app" / "main.py"
ANAHTAR = "sk-test-gizli-anahtar-123"
LLM_ORTAMI = {"LLM_PROVIDER": "openrouter", "LLM_API_KEY": ANAHTAR, "LLM_MODEL": "m"}
SONUCLAR = ("uyum", "referans_tarihi", "oneriler", "paket")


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


@pytest.fixture
def dolu(s):
    """Bütün adımları tamamlanmış oturum."""
    o = Oturum()
    o.cv_ayarla(s.onizleme)
    o.cv_onayla(s.onizleme.ozet)
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet)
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
    dolu.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet)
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
        lambda: o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet),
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
        o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=eski)
    assert o.cikarim is None
    o.cikarim_kaydet(cikarim_yap(s.cv), s.onizleme.ozet, onay=o.cv_onayi)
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
        onizleme, onay = o.onizleme, o.cv_onayi
        o.cikarim_kaydet(cv_bilgilerini_cikar(onizleme, sinirli(o, yanit=yavas_model), onay), onizleme.ozet)

    o.cv_ayarla(a)
    o.cv_onayla(a.ozet)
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
    dolu.cikarim_kaydet(cikarim_yap(s.cv), yeni.ozet)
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
    dolu.cikarim_kaydet(cikarim_yap(CVYapisi(teknik_beceriler=[{"ad": "Java"}, {"ad": "Python"}])), yeni.ozet)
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
    o.duraklat = True

    def cv_degistir():
        assert denetim_gecti.wait(SURE)
        o.cv_ayarla(b)
        cv_degisti.set()

    with ThreadPoolExecutor(2) as havuz:
        isler = [havuz.submit(cv_degistir), havuz.submit(o.cikarim_kaydet, cikarim_yap(CVYapisi()), a.ozet)]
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
