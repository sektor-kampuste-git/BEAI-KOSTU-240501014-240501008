"""app/akis.py testleri. CV'ler sentetik, model sahtedir; ağ kullanılmaz."""

import re
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event

import pytest
from streamlit.testing.v1 import AppTest

import app.akis as akis
from app.akis import (
    BILGILENDIRME_SURUMU,
    AnalizSuruyorHatasi,
    AnalizTakibi,
    analiz_gorunumu,
    analizi_baslat,
    cv_analiz_et,
)
from app.oturum import Oturum, OturumHatasi
from core.cv_analiz import CVCikarimSonucu, cv_onizleme_hazirla
from core.cv_model import CVYapisi
from core.llm import LLMHatasi, LLMYapilandirmaHatasi
from core.rag import Gereksinim, IlanGereksinimleri, kanitlari_dogrula, manuel_ilan_olustur
from tests.test_llm_yerel_sunucu import ANAHTAR, damlatan, ham, json_yanit
from tests.test_oturum import ikili, istekler, paralel, sinirli, sonuclar, yedekli  # noqa: F401

SURE = 10  # İş parçacıklarını beklemenin üst sınırı (sn)
A = cv_onizleme_hazirla("Beceriler: Python")
B = cv_onizleme_hazirla("Beceriler: Java")


def cv(beceri):
    return CVYapisi(teknik_beceriler=[{"ad": beceri}])


def beceriler(gorunum):
    return [b.ad for b in gorunum.cikarim.cv.teknik_beceriler]


def izin_ver(o, onizleme=A, saglayicilar=("OpenRouter",)):
    return o.aktarim_izni_ver(onizleme.ozet, BILGILENDIRME_SURUMU, saglayicilar)


def yukle(o, onizleme):
    o.cv_ayarla(onizleme)
    o.cv_onayla(onizleme.ozet)
    izin_ver(o, onizleme)


@pytest.fixture(autouse=True)
def ayar(monkeypatch):
    """Sağlayıcı ayarının yerine geçer; testler `ayar["adlar"]` ile değiştirir. Gerçek ayar okunmaz."""
    durum = {"adlar": ("OpenRouter",)}
    monkeypatch.setattr(akis, "saglayici_adlarini_oku", lambda: durum["adlar"])
    return durum


@pytest.fixture
def o():
    oturum = Oturum()
    yukle(oturum, A)
    return oturum


@pytest.fixture
def takip():
    return AnalizTakibi()


class Model:
    """Çağrıları sayan sahte model; `bekle` verilirse yanıtı o olaya kadar geciktirir."""

    def __init__(self, yanit, bekle=None):
        self.yanit, self.bekle, self.basladi, self.cagri = yanit, bekle, Event(), 0

    def __call__(self, **_):
        self.cagri += 1
        self.basladi.set()
        if self.bekle is not None:
            assert self.bekle.wait(SURE)
        if isinstance(self.yanit, BaseException):
            raise self.yanit
        return self.yanit


@contextmanager
def suren_analiz(o, takip, yanit):
    """A'nın analizini model yanıtında bekletir; `bitir()` yanıtı verip işin sonucunu döndürür."""
    devam = Event()
    model = Model(yanit, devam)
    with ThreadPoolExecutor(1) as havuz:
        is_ = havuz.submit(cv_analiz_et, o, sinirli(o, yanit=model), takip)

        def bitir():
            devam.set()
            return is_.exception(SURE)

        try:
            assert model.basladi.wait(SURE)
            yield bitir
        finally:
            devam.set()


# --- Temel akış ---


def test_durumlar_sirayla_ilerler(takip):
    o = Oturum()
    assert analiz_gorunumu(o, takip).durum == "cv_yok"
    o.cv_ayarla(A)
    assert analiz_gorunumu(o, takip).durum == "onay_bekliyor"
    o.cv_onayla(A.ozet)
    assert analiz_gorunumu(o, takip).durum == "izin_bekliyor"
    izin_ver(o)
    assert analiz_gorunumu(o, takip).durum == "hazir"
    assert cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip) is None
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "tamamlandi" and gorunum.cikarim is o.cikarim and beceriler(gorunum) == ["Python"]
    assert "Python" not in repr(gorunum)


def test_onaysiz_cv_modele_gonderilmez(takip):
    o, model = Oturum(), Model(cv("Python"))
    for hazirla in (lambda: None, lambda: o.cv_ayarla(A), lambda: (o.cv_onayla(A.ozet), o.cv_onayini_geri_al())):
        hazirla()
        with pytest.raises(OturumHatasi, match="onaylayın"):
            cv_analiz_et(o, sinirli(o, yanit=model), takip)
    assert model.cagri == o.kullanilan_istek == 0


def test_onay_baska_cvye_aitse_modele_gonderilmez(takip):
    """Girdiler okunurken CV değişirse eski önizleme yeni onayla eşleşebilir."""
    o, model = Oturum(), Model(cv("Python"))
    yukle(o, B)
    o.onizleme = A
    with pytest.raises(OturumHatasi):
        cv_analiz_et(o, sinirli(o, yanit=model), takip)
    assert model.cagri == 0


# --- Risk B: analiz sürerken girdinin değişmesi ---


def test_analiz_surerken_cv_degisirse_eski_sonuc_yazilmaz_ve_gosterilmez(o, takip):
    with suren_analiz(o, takip, cv("Python")) as bitir:
        assert analiz_gorunumu(o, takip).durum == "suruyor"
        yukle(o, B)
        assert analiz_gorunumu(o, takip).durum == "hazir"
        hata = bitir()
    assert isinstance(hata, OturumHatasi) and o.cikarim is None
    # Eski analizin reddi yeni CV'nin hatası gibi de gösterilmez.
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "hazir" and gorunum.cikarim is None and gorunum.hata is None


def test_gec_biten_eski_analiz_yeni_cvnin_sonucunu_bozmaz(o, takip):
    with suren_analiz(o, takip, cv("Python")) as bitir:
        yukle(o, B)
        # Farklı CV'nin analizi eskisinin bitmesini beklemez.
        cv_analiz_et(o, sinirli(o, yanit=Model(cv("Java"))), takip)
        assert isinstance(bitir(), OturumHatasi)
    assert beceriler(analiz_gorunumu(o, takip)) == ["Java"]


def test_eski_cvnin_model_hatasi_yeni_cvde_gosterilmez(o, takip):
    with suren_analiz(o, takip, RuntimeError("x")) as bitir:
        yukle(o, B)
        assert isinstance(bitir(), LLMHatasi)
    assert analiz_gorunumu(o, takip).durum == "hazir"


def test_gec_gelen_eski_hata_yeni_cvnin_hatasini_silmez(o, takip):
    with suren_analiz(o, takip, RuntimeError("x")) as bitir:
        yukle(o, B)
        with pytest.raises(LLMHatasi):
            cv_analiz_et(o, sinirli(o, oturum=0), takip)
        assert isinstance(bitir(), LLMHatasi)
    assert "sınırına ulaştınız" in analiz_gorunumu(o, takip).hata


@pytest.mark.parametrize("islem, durum", [("cv_onayini_geri_al", "onay_bekliyor"), ("verileri_temizle", "cv_yok")])
def test_analiz_surerken_onay_veya_veri_silinirse_sonuc_yazilmaz(o, takip, islem, durum):
    with suren_analiz(o, takip, cv("Python")) as bitir:
        getattr(o, islem)()
        assert isinstance(bitir(), OturumHatasi)
    assert o.cikarim is None and analiz_gorunumu(o, takip).durum == durum


def yeniden_yukle(o):
    o.cv_yukle(cv_onizleme_hazirla(A.maskeli_metin))
    o.cv_onayla(A.ozet)
    izin_ver(o)


def yeniden_onayla(o):
    o.cv_onayini_geri_al()
    o.cv_onayla(A.ozet)
    izin_ver(o)


@pytest.mark.parametrize("islem", [yeniden_yukle, yeniden_onayla])
def test_eski_analiz_ayni_metnin_yeni_onayina_yazilmaz(o, takip, islem):
    with suren_analiz(o, takip, cv("Python")) as bitir:
        islem(o)
        assert isinstance(bitir(), OturumHatasi)
    assert o.cikarim is None and analiz_gorunumu(o, takip).durum == "hazir"
    cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip)
    assert analiz_gorunumu(o, takip).durum == "tamamlandi"


@pytest.mark.parametrize("islem", [yeniden_yukle, yeniden_onayla])
@pytest.mark.parametrize("surerken", [True, False])
def test_eski_analizin_hatasi_ayni_metnin_yeni_onayinda_gosterilmez(o, takip, islem, surerken):
    with suren_analiz(o, takip, RuntimeError("x")) as bitir:
        if surerken:
            islem(o)
        assert isinstance(bitir(), LLMHatasi)
    if not surerken:
        assert analiz_gorunumu(o, takip).durum == "hata"
        islem(o)
    assert analiz_gorunumu(o, takip).durum == "hazir"


def test_analiz_surerken_ilan_degisikligi_cv_sonucunu_engellemez(o, takip):
    with suren_analiz(o, takip, cv("Python")) as bitir:
        o.ilan_ayarla(manuel_ilan_olustur("- Java."))
        assert bitir() is None
    assert analiz_gorunumu(o, takip).durum == "tamamlandi"


def test_gorunum_okunurken_cv_degisirse_karisik_sonuc_donmez(takip):
    """Önizleme A iken okuma başlar; sonuç okunmadan hemen önce B yüklenip analiz edilir."""

    class Degisen(Oturum):
        degistir = False

        def __getattribute__(self, ad):
            if ad == "cikarim" and object.__getattribute__(self, "degistir"):
                self.degistir = False
                yukle(self, B)
                cv_analiz_et(self, sinirli(self, yanit=Model(cv("Java"))), takip)
                self.cv_onayini_geri_al()
            return object.__getattribute__(self, ad)

    o = Degisen()
    yukle(o, A)
    o.degistir = True
    # Tutarlılık denetimi olmasaydı A'nın eski onayıyla "hazir" dönerdi.
    assert analiz_gorunumu(o, takip).durum == "onay_bekliyor" and o.onizleme is B


# --- Çift tıklama ve eşzamanlı analiz ---


def test_cift_tiklama_ikinci_istek_gondermez(o, takip):
    model = Model(cv("Python"))
    with suren_analiz(o, takip, cv("Python")) as bitir:
        with pytest.raises(AnalizSuruyorHatasi):
            cv_analiz_et(o, sinirli(o, yanit=model), takip)
        # Reddedilen tıklama süren analizin durumunu bozmaz.
        assert analiz_gorunumu(o, takip).durum == "suruyor"
        assert bitir() is None
    assert model.cagri == 0 and o.kullanilan_istek == 1
    assert analiz_gorunumu(o, takip).durum == "tamamlandi"


def test_analiz_bittikten_sonraki_tiklama_istek_gondermez(o, takip):
    cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip)
    onceki, model = o.cikarim, Model(cv("Python"))
    cv_analiz_et(o, sinirli(o, yanit=model), takip)
    assert model.cagri == 0 and o.cikarim is onceki and o.kullanilan_istek == 1


def test_ayni_anda_gelen_tiklamalardan_yalnizca_biri_istek_gonderir(o, takip):
    model = Model(cv("Python"))
    istemci = sinirli(o, yanit=model)

    def tikla():
        try:
            cv_analiz_et(o, istemci, takip)
        except AnalizSuruyorHatasi:
            pass

    paralel(tikla)
    assert model.cagri == o.kullanilan_istek == 1 and o.cikarim is not None


def test_farkli_oturumlar_ayni_cvyi_birbirini_beklemeden_analiz_eder(o, takip):
    diger, diger_takip = Oturum(), AnalizTakibi()
    yukle(diger, A)
    with suren_analiz(o, takip, cv("Python")):
        assert analiz_gorunumu(diger, diger_takip).durum == "hazir"
        cv_analiz_et(diger, sinirli(diger, yanit=Model(cv("Python"))), diger_takip)
        assert analiz_gorunumu(diger, diger_takip).durum == "tamamlandi" and o.cikarim is None


# --- Hatalar ---


def test_model_hatasi_gosterilir_ve_yeniden_denenebilir(o, takip):
    with pytest.raises(LLMHatasi):
        cv_analiz_et(o, sinirli(o, yanit=Model(RuntimeError("gizli-ayrinti"))), takip)
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "hata" and "gizli-ayrinti" not in gorunum.hata
    cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip)
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "tamamlandi" and gorunum.hata is None


def test_kullanim_siniri_mesaji_gosterilir(o, takip):
    model = Model(cv("Python"))
    with pytest.raises(LLMHatasi):
        cv_analiz_et(o, sinirli(o, yanit=model, oturum=0), takip)
    assert "sınırına ulaştınız" in analiz_gorunumu(o, takip).hata and model.cagri == 0


def test_beklenmeyen_hata_ayrintisi_gosterilmez_ve_analiz_kilitli_kalmaz(o, takip, monkeypatch):
    def patla(*_):
        raise RuntimeError("CV içeriği: Python")

    monkeypatch.setattr("app.akis.cv_bilgilerini_cikar", patla)
    with pytest.raises(RuntimeError):
        cv_analiz_et(o, sinirli(o), takip)
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "hata" and "Python" not in gorunum.hata


def test_betik_durdurulursa_analiz_suruyor_kalmaz(o, takip):
    """Streamlit'in betiği durdurma istisnaları BaseException türündedir."""

    class Durdur(BaseException):
        pass

    with pytest.raises(Durdur), takip.calistir(A.ozet):
        raise Durdur
    assert analiz_gorunumu(o, takip).durum == "hazir"


# --- Streamlit oturumu ---


def _uygulama():
    import streamlit as st

    from app.akis import analiz_takibi_al

    st.session_state.setdefault("ilk", analiz_takibi_al())
    assert analiz_takibi_al() is st.session_state["ilk"]


def test_takip_yeniden_calistirmada_korunur_ve_oturumlar_arasinda_paylasilmaz():
    ilk, ikinci = (AppTest.from_function(_uygulama).run().run() for _ in range(2))
    assert not ilk.exception and not ikinci.exception
    assert ilk.session_state["ilk"] is not ikinci.session_state["ilk"]


def _silme_uygulamasi():
    import streamlit as st

    from app.akis import analiz_takibi_al, oturum_verilerini_sil
    from app.oturum import oturum_al
    from app.yukleme import yukleme_takibi_al

    oturum_al(), analiz_takibi_al(), yukleme_takibi_al()
    st.text_input("ifade", key="ek_ifade")
    if oturum_al().onizleme is not None:
        st.checkbox("incelendi", key=f"incelendi_{oturum_al().onizleme.ozet}")
    st.button("Sil", on_click=oturum_verilerini_sil)


def test_silme_ozet_dahil_butun_oturum_verisini_kaldirir():
    at = AppTest.from_function(_silme_uygulamasi, default_timeout=30).run()
    oturum, takip = at.session_state["beai_oturum"], at.session_state["beai_analiz_takibi"]
    yukle(oturum, A)
    with pytest.raises(LLMHatasi):
        cv_analiz_et(oturum, sinirli(oturum, yanit=Model(RuntimeError("x"))), takip)
    oturum.ilan_ayarla(manuel_ilan_olustur("- Gizli ilan."))
    at.run()
    at.checkbox[0].check()
    at.text_input[0].input("Gizli Aday").run()
    at.session_state["beai_inceleme_mesaji"] = ("Gizli mesaj", "hata")

    def dokum():
        durum = at.session_state._state.filtered_state
        return repr({ad: getattr(deger, "__dict__", deger) for ad, deger in durum.items()})

    assert A.ozet in dokum() and "Gizli Aday" in dokum()
    at.button[0].click().run()
    assert not at.exception
    assert not any(gizli in dokum() for gizli in (A.ozet, A.maskeli_metin, "Gizli"))
    # Aynı nesne kalır: süren işlemler silinmiş oturumu görür ve kullanım sınırı sıfırlanmaz.
    assert at.session_state["beai_oturum"] is oturum and oturum == Oturum(kullanilan_istek=1)


def test_silinince_suren_analiz_ve_yukleme_geri_yazamaz():
    at = AppTest.from_function(_silme_uygulamasi, default_timeout=30).run()
    oturum, takip = at.session_state["beai_oturum"], at.session_state["beai_analiz_takibi"]
    yukleme = at.session_state["beai_yukleme_takibi"]
    yukle(oturum, A)
    sira = yukleme.basla(yukleme.anahtar)
    with suren_analiz(oturum, takip, RuntimeError("x")) as bitir:
        at.button[0].click().run()
        assert isinstance(bitir(), LLMHatasi)
    yukleme.bitir(sira, oturum, B)
    at.run()
    assert oturum == Oturum(kullanilan_istek=1)
    assert at.session_state["beai_yukleme_takibi"].durum == "bos"
    # Geç gelen hata, özetle birlikte yalnızca bırakılmış eski takipte kalır.
    assert at.session_state["beai_analiz_takibi"] is not takip


# --- Canlı onay denetimi (yerel sahte sunucularla) ---


def cv_yaniti(beceri):
    return json_yanit(ham({"teknik_beceriler": [{"ad": beceri}]}))


def test_onayli_cv_gercek_http_yolundan_analiz_edilir(ikili, o, takip):  # noqa: F811
    ikili[0].yanit, ikili[1].yanit = json_yanit(b"{}", 503), cv_yaniti("Python")
    cv_analiz_et(o, yedekli(ikili, o), takip)
    assert beceriler(analiz_gorunumu(o, takip)) == ["Python"] and istekler(ikili) == [1, 1]
    for sunucu in ikili:
        # İki sağlayıcıya da yalnızca onaylanan maskeli metin gider.
        assert sunucu.govdeler[0]["messages"][-1]["content"].count(A.maskeli_metin) == 1


@pytest.mark.parametrize(
    "islem",
    [Oturum.cv_onayini_geri_al, Oturum.aktarim_iznini_geri_cek, Oturum.verileri_temizle, yeniden_onayla, yeniden_yukle,
     lambda o: o.cv_yukle(A), lambda o: yukle(o, B)],
)  # fmt: skip
@pytest.mark.parametrize("yanit", [json_yanit(b"{}", 503), json_yanit(ham({"x": 1})), damlatan({}, 5), cv_yaniti("Python")])
def test_onay_degisince_butun_gonderimler_durur(ikili, o, takip, islem, yanit):  # noqa: F811
    """Aynı metin yeniden yüklenip onaylansa bile eski analiz yeni istek gönderemez."""

    def degistir(h):
        islem(o)
        yanit(h)

    ikili[0].yanit = degistir
    with pytest.raises(OturumHatasi) as hata:
        cv_analiz_et(o, yedekli(ikili, o), takip)
    assert istekler(ikili) == [1, 0] and o.cikarim is None and o.kullanilan_istek == 1
    assert hata.value.__cause__ is None and ANAHTAR not in str(hata.value)
    assert analiz_gorunumu(o, takip).durum in ("cv_yok", "onay_bekliyor", "izin_bekliyor", "hazir")


def test_farkli_oturumlarin_analizi_birbirini_iptal_etmez(ikili, o, takip):  # noqa: F811
    diger = Oturum()
    yukle(diger, A)

    def yanit(h):
        diger.cv_onayini_geri_al()
        cv_yaniti("Python")(h)

    ikili[0].yanit = yanit
    cv_analiz_et(o, yedekli(ikili, o), takip)
    assert o.cikarim is not None and len(sonuclar(o)) == 1 and sonuclar(diger) == []


# --- Tek giriş noktası: analizi_baslat ---


@pytest.fixture
def baslatici(monkeypatch):
    """Sağlayıcı adlarını ve istemciyi sahteler; kurulan istemci sayısını ve model çağrılarını sayar."""
    durum = {"adlar": ("OpenRouter",), "kurulan": 0, "model": Model(cv("Python")), "istemci": None}

    def kur(oturum):
        durum["kurulan"] += 1
        return durum["istemci"](oturum) if durum["istemci"] else sinirli(oturum, yanit=durum["model"])

    monkeypatch.setattr(akis, "saglayici_adlarini_oku", lambda: durum["adlar"])
    monkeypatch.setattr(akis, "istemci_olustur", kur)
    return durum


def test_izinli_analiz_baslar_ve_sonuc_gosterilir(o, takip, baslatici):
    analizi_baslat(o, takip)
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "tamamlandi" and beceriler(gorunum) == ["Python"]
    assert baslatici["kurulan"] == 1 and baslatici["model"].cagri == 1


@pytest.mark.parametrize(
    "hazirla",
    [
        lambda o: None,
        lambda o: o.cv_ayarla(A),
        lambda o: (o.cv_ayarla(A), o.cv_onayla(A.ozet)),  # onay var, izin yok
        lambda o: (yukle(o, A), o.aktarim_iznini_geri_cek()),
        lambda o: (o.cv_ayarla(A), o.cv_onayla(A.ozet), o.aktarim_izni_ver(A.ozet, "eski-surum", ("OpenRouter",))),
    ],
)  # fmt: skip
def test_onay_veya_izin_yoksa_istemci_kurulmaz_istek_gitmez(takip, baslatici, hazirla):
    o = Oturum()
    hazirla(o)
    with pytest.raises(OturumHatasi) as hata:
        analizi_baslat(o, takip)
    assert baslatici["kurulan"] == 0 and baslatici["model"].cagri == 0 and o.cikarim is None
    assert A.maskeli_metin not in str(hata.value)


def test_yapilandirmadaki_saglayici_izinden_farkliysa_istek_gitmez(o, takip, baslatici):
    baslatici["adlar"] = ("OpenRouter", "Google Gemini")
    with pytest.raises(OturumHatasi, match="sağlayıcı") as hata:
        analizi_baslat(o, takip)
    assert baslatici["kurulan"] == 0 and baslatici["model"].cagri == 0
    assert o.aktarim_izni is None and analiz_gorunumu(o, takip).durum == "izin_bekliyor"
    assert hata.value.__cause__ is None and A.maskeli_metin not in str(hata.value)
    # Yeni izinsiz deneme de istek göndermez.
    baslatici["adlar"] = ("OpenRouter",)
    with pytest.raises(OturumHatasi):
        analizi_baslat(o, takip)
    assert baslatici["model"].cagri == 0


def test_istemcinin_gercek_saglayicisi_izinden_farkliysa_http_istegi_gitmez(ikili, o, takip, baslatici):  # noqa: F811
    baslatici["istemci"] = lambda oturum: yedekli(ikili, oturum)  # OpenRouter + Google Gemini
    with pytest.raises(OturumHatasi, match="sağlayıcı"):
        analizi_baslat(o, takip)
    assert istekler(ikili) == [0, 0] and o.aktarim_izni is None and o.kullanilan_istek == 0


def test_iki_saglayiciya_izin_verilince_gercek_http_yolundan_analiz_edilir(ikili, takip, baslatici):  # noqa: F811
    o = Oturum()
    o.cv_ayarla(A)
    o.cv_onayla(A.ozet)
    izin_ver(o, A, ("OpenRouter", "Google Gemini"))
    baslatici["adlar"] = ("OpenRouter", "Google Gemini")
    baslatici["istemci"] = lambda oturum: yedekli(ikili, oturum)
    ikili[0].yanit, ikili[1].yanit = json_yanit(b"{}", 503), cv_yaniti("Python")
    analizi_baslat(o, takip)
    assert beceriler(analiz_gorunumu(o, takip)) == ["Python"] and istekler(ikili) == [1, 1]


def test_yapilandirma_eksikse_istek_gitmez_ve_izin_korunur(o, takip, monkeypatch):
    def eksik():
        raise LLMYapilandirmaHatasi("LLM_PROVIDER tanımlı değil.")

    monkeypatch.setattr(akis, "saglayici_adlarini_oku", eksik)
    monkeypatch.setattr(akis, "istemci_olustur", lambda _: pytest.fail("istemci kurulmamalı"))
    with pytest.raises(LLMYapilandirmaHatasi):
        analizi_baslat(o, takip)
    assert o.cikarim is None and o.aktarim_izni is not None


def test_izin_geri_cekilince_suren_analiz_durur_ve_yeni_istek_gitmez(o, takip, baslatici):
    with suren_analiz(o, takip, cv("Python")) as bitir:
        o.aktarim_iznini_geri_cek()
        assert isinstance(bitir(), OturumHatasi)
    assert o.cikarim is None and analiz_gorunumu(o, takip).durum == "izin_bekliyor"
    with pytest.raises(OturumHatasi):
        analizi_baslat(o, takip)
    assert baslatici["model"].cagri == 0


def test_akis_sonucu_basladigi_izinle_kaydeder(o, takip, baslatici, monkeypatch):
    kayitlar, kaydet = [], Oturum.cikarim_kaydet

    def izle(self, *args, **kwargs):
        kayitlar.append(kwargs.get("izin"))
        return kaydet(self, *args, **kwargs)

    monkeypatch.setattr(Oturum, "cikarim_kaydet", izle)
    izin = o.aktarim_izni
    analizi_baslat(o, takip)
    assert kayitlar == [izin] and kayitlar[0] is o.aktarim_izni and o.cikarim is not None


def test_gec_gelen_yanit_yenilenen_izne_kaydedilmez(o, takip):
    """Yanıt beklenirken izin geri çekilip aynı onay için yeniden verilir; eski analiz yeni izne yazamaz."""
    with suren_analiz(o, takip, cv("Python")) as bitir:
        o.aktarim_iznini_geri_cek()
        yeni = izin_ver(o)
        assert isinstance(bitir(), OturumHatasi)
    assert o.aktarim_izni is yeni and o.cikarim is None and analiz_gorunumu(o, takip).durum == "hazir"


def test_izin_geri_cekilince_tamamlanan_sonuc_silinir_yeni_analiz_yeni_izin_ister(o, takip, baslatici):
    analizi_baslat(o, takip)
    assert analiz_gorunumu(o, takip).durum == "tamamlandi"
    o.aktarim_iznini_geri_cek()
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "izin_bekliyor" and gorunum.cikarim is None and o.cikarim is None
    with pytest.raises(OturumHatasi):
        analizi_baslat(o, takip)
    izin_ver(o)
    analizi_baslat(o, takip)
    assert analiz_gorunumu(o, takip).durum == "tamamlandi" and baslatici["model"].cagri == 2


def test_eski_izinle_alinan_hata_yeni_izinde_gosterilmez(o, takip, baslatici):
    baslatici["model"] = Model(RuntimeError("Gizli ayrıntı"))
    with pytest.raises(LLMHatasi):
        analizi_baslat(o, takip)
    assert analiz_gorunumu(o, takip).durum == "hata"
    o.aktarim_iznini_geri_cek()
    izin_ver(o)
    assert analiz_gorunumu(o, takip).durum == "hazir"


def test_yeni_cvde_eski_analiz_gosterilmez(o, takip, baslatici):
    analizi_baslat(o, takip)
    yukle(o, B)
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "hazir" and gorunum.cikarim is None and o.cikarim is None


# --- Analiz sürerken sağlayıcı veya bilgilendirme sürümü değişirse ---


def ayari_degistir(ayar, monkeypatch, degisiklik):
    if degisiklik == "saglayici":
        ayar["adlar"] = ("OpenRouter", "Google Gemini")
    else:
        monkeypatch.setattr(akis, "BILGILENDIRME_SURUMU", "yeni-surum")


def kayitlari_izle(monkeypatch):
    kayitlar, kaydet = [], Oturum.cikarim_kaydet

    def izle(self, *args, **kwargs):
        kayitlar.append(kwargs.get("izin"))
        return kaydet(self, *args, **kwargs)

    monkeypatch.setattr(Oturum, "cikarim_kaydet", izle)
    return kayitlar


def yanit_beklenirken_degisince_durur(ikili, o, takip, ayar, monkeypatch, degisiklik, yanit):  # noqa: F811
    """Değişiklik, birincil sağlayıcı isteği aldıktan sonra ve yanıt vermeden önce yapılır."""
    kayitlar = kayitlari_izle(monkeypatch)

    def degistir(h):
        ayari_degistir(ayar, monkeypatch, degisiklik)
        yanit(h)

    ikili[0].yanit = degistir
    with pytest.raises(OturumHatasi) as hata:
        cv_analiz_et(o, yedekli(ikili, o), takip)
    # Yedek, düzeltme veya yeniden deneme isteği gitmez; geç gelen yanıt kayda ulaşmaz.
    assert istekler(ikili) == [1, 0] and o.kullanilan_istek == 1
    assert kayitlar == [] and o.cikarim is None and o.aktarim_izni is None and o.cv_onayi is not None
    assert hata.value.__cause__ is None and ANAHTAR not in str(hata.value)
    assert analiz_gorunumu(o, takip).durum == "izin_bekliyor"
    # Yeni açık izin verilmeden analiz yeniden başlatılamaz.
    with pytest.raises(OturumHatasi, match="izin"):
        analizi_baslat(o, takip)
    assert istekler(ikili) == [1, 0]


YANITLAR = [json_yanit(b"{}", 503), json_yanit(ham({"x": 1})), damlatan({}, 5), cv_yaniti("Python")]


@pytest.mark.parametrize("yanit", YANITLAR)
def test_analiz_surerken_saglayici_degisirse_istek_ve_kayit_durur(ikili, o, takip, ayar, monkeypatch, yanit):  # noqa: F811
    yanit_beklenirken_degisince_durur(ikili, o, takip, ayar, monkeypatch, "saglayici", yanit)


@pytest.mark.parametrize("yanit", YANITLAR)
def test_analiz_surerken_bilgilendirme_surumu_degisirse_istek_ve_kayit_durur(  # noqa: F811
    ikili, o, takip, ayar, monkeypatch, yanit
):
    yanit_beklenirken_degisince_durur(ikili, o, takip, ayar, monkeypatch, "surum", yanit)


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_son_istekten_sonra_degisiklik_olursa_sonuc_kaydedilmez(o, takip, ayar, monkeypatch, degisiklik):
    """Son HTTP denetimi geçtikten sonra, kayıttan önce yapılan değişiklik de yakalanır."""
    kayitlar = kayitlari_izle(monkeypatch)

    def cikar(*_):
        ayari_degistir(ayar, monkeypatch, degisiklik)
        return CVCikarimSonucu(cv=cv("Python"), dogrulanamayan_alanlar=[])

    monkeypatch.setattr(akis, "cv_bilgilerini_cikar", cikar)
    with pytest.raises(OturumHatasi):
        cv_analiz_et(o, sinirli(o), takip)
    assert kayitlar == [] and o.cikarim is None and o.aktarim_izni is None


def test_sonuc_okunurken_ayar_okunamazsa_istek_durur(o, takip, monkeypatch):
    def eksik():
        raise LLMYapilandirmaHatasi("LLM_PROVIDER tanımlı değil.")

    with suren_analiz(o, takip, cv("Python")) as bitir:
        monkeypatch.setattr(akis, "saglayici_adlarini_oku", eksik)
        assert isinstance(bitir(), OturumHatasi)
    assert o.cikarim is None and o.aktarim_izni is None


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_tamamlanan_analiz_degisiklikten_sonra_gosterilmez_ve_silinir(o, takip, ayar, monkeypatch, degisiklik):
    cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip)
    assert analiz_gorunumu(o, takip).durum == "tamamlandi"
    ayari_degistir(ayar, monkeypatch, degisiklik)
    gorunum = analiz_gorunumu(o, takip)
    assert gorunum.durum == "izin_bekliyor" and gorunum.cikarim is None and "geri çekildi" in gorunum.hata
    assert o.cikarim is None and o.aktarim_izni is None and o.cv_onayi is not None
    # Güncel bilgilerle verilen yeni izin, yeni analiz ister.
    if degisiklik == "saglayici":
        izin_ver(o, saglayicilar=ayar["adlar"])
    else:
        o.aktarim_izni_ver(A.ozet, "yeni-surum", ("OpenRouter",))
    assert analiz_gorunumu(o, takip).durum == "hazir"


# --- İlan seçimi: yerel arama, manuel ilan, gereksinim görünümü ---


@pytest.fixture
def modelsiz(monkeypatch):
    """İlan akışında istemci, embedding veya gereksinim çıkarımı kullanılırsa test başarısız olur."""
    cagrilar = []

    def yasak(*_, **__):
        cagrilar.append("yasak")
        raise AssertionError("ilan akışı modele veya embedding sağlayıcısına istek göndermemeli")

    for hedef in ("core.llm.LLMIstemcisi.__init__", "core.llm.LLMIstemcisi.yapilandirilmis_yanit",
                  "core.llm.LLMIstemcisi.embed", "app.oturum.ilan_indeksi", "app.akis.istemci_olustur",
                  "core.rag.ilan_gereksinimlerini_cikar", "core.cv_analiz.cv_arama_sorgusu"):  # fmt: skip
        monkeypatch.setattr(hedef, yasak)
    # Embedding ayarlı olsa bile arama yerel kalmalıdır.
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setenv("EMBEDDING_API_KEY", "sahte-anahtar")
    yield cagrilar
    assert cagrilar == []


def test_ilan_aramasi_kullanici_sorgusuyla_yerel_yapilir(modelsiz):
    sonuclar = akis.ilan_ara("  Veri   Analisti ")
    assert "ILN-004" in [ilan.id for ilan, _ in sonuclar] and len(sonuclar) <= 5
    assert all(ilan.kaynak == "sentetik" and atif.ilan_id == ilan.id and atif.alinti for ilan, atif in sonuclar)
    assert not akis._yerel_ilan_indeksi().hibrit_aktif


@pytest.mark.parametrize("sorgu", ["", "   ", "\n\t", "a" * (akis.ARAMA_SINIRI + 1)])
def test_bos_veya_cok_uzun_sorgu_reddedilir(modelsiz, sorgu):
    with pytest.raises(OturumHatasi) as hata:
        akis.ilan_ara(sorgu)
    assert "a" * 20 not in str(hata.value)


def test_ilan_akisi_cv_sorgusu_veya_gereksinim_cikarimi_kullanmaz():
    kaynak = Path(akis.__file__).read_text(encoding="utf-8")
    for yasak in (r"cv_arama_sorgusu", r"ilan_gereksinimlerini_cikar", r"(?<!\w)ilan_indeksi\(", r"embedder\s*="):
        assert not re.search(yasak, kaynak), yasak


def test_secilen_ilan_oturuma_kaydedilir_bilinmeyen_ilan_reddedilir(modelsiz):
    o = Oturum()
    for kimlik in ("ILN-999", "MAN-000000000000", ""):
        with pytest.raises(OturumHatasi):
            akis.ilan_sec(o, kimlik)
    assert o.ilan is None
    ilan = akis.ilan_sec(o, "ILN-004")
    gorunum = akis.ilan_gorunumu(o)
    assert o.ilan is ilan and gorunum.ilan is ilan
    assert gorunum.gereksinimler is o.gereksinimler and o.gereksinimler.ilan_id == "ILN-004"


def gereksinim_kaydet(o, ilan):
    o.gereksinimleri_kaydet(
        kanitlari_dogrula(
            ilan,
            IlanGereksinimleri(
                ilan_id=ilan.id,
                zorunlu_beceriler=[Gereksinim(ifade="SQL", kanit="SQL, Excel ve Power BI ile raporlama konusunda yetkinlik.")],
            ),
        )
    )
    return o.gereksinimler


def test_ilan_degisince_eski_gereksinimler_gecersizlesir(modelsiz):
    o = Oturum()
    gereksinimler = gereksinim_kaydet(o, akis.ilan_sec(o, "ILN-004"))
    assert akis.ilan_gorunumu(o).gereksinimler is gereksinimler and gereksinimler.zorunlu_beceriler
    akis.ilan_sec(o, "ILN-004")  # Aynı ilan yeniden seçilirse sonuçlar korunur.
    assert akis.ilan_gorunumu(o).gereksinimler is gereksinimler
    for degistir, beklenen in ((lambda: akis.ilan_sec(o, "ILN-005"), "ILN-005"),
                               (lambda: akis.manuel_ilan_ekle(o, baslik="A", sirket="", pozisyon="", aciklama="SQL"), None)):
        eski = gereksinim_kaydet(o, akis.ilan_sec(o, "ILN-004"))
        degistir()
        yeni = akis.ilan_gorunumu(o).gereksinimler
        # Eski ilanın gereksinimleri kalmaz; sentetik ilan kendi hazır verisini, manuel ilan hiçbir veri almaz.
        assert yeni is o.gereksinimler and yeni is not eski
        assert (yeni.ilan_id if yeni is not None else None) == beklenen


def test_manuel_ilan_maskelenir_ve_yalnizca_oturuma_kaydedilir(modelsiz):
    o = Oturum()
    ilan = akis.manuel_ilan_ekle(
        o, baslik=" Veri  Mühendisi ", sirket="", pozisyon="Kıdemli",
        aciklama="Python aranır.\nBaşvuru: ik@ornek.com veya 0532 123 45 67 · TCKN 10000000146",
    )  # fmt: skip
    assert o.ilan is ilan and ilan.kaynak == "manuel" and ilan.baslik == "Veri Mühendisi" and ilan.sirket == "Belirtilmedi"
    assert ilan.metin.startswith("Pozisyon: Kıdemli\nPython aranır.")
    for gizli in ("ik@ornek.com", "0532 123 45 67", "10000000146"):
        assert gizli not in ilan.metin
    # Manuel ilan ortak arama dizinine girmez; başka oturum onu göremez.
    assert all(i.kaynak == "sentetik" for i, _ in akis.ilan_ara("veri mühendisi python"))
    assert ilan not in akis.sentetik_ilanlar()


@pytest.mark.parametrize(
    "alanlar, mesaj",
    [
        ({"baslik": "", "aciklama": "Python"}, "İlan başlığı"),
        ({"baslik": "Analist", "aciklama": "  \n "}, "İlan açıklaması"),
        ({"baslik": "A" * (akis.MANUEL_ALAN_SINIRI + 1), "aciklama": "Python"}, "çok uzun"),
        ({"baslik": "Analist", "aciklama": "P" * (akis.MANUEL_ACIKLAMA_SINIRI + 1)}, "çok uzun"),
    ],
)
def test_manuel_ilan_alanlari_denetlenir(modelsiz, alanlar, mesaj):
    o = Oturum()
    with pytest.raises(OturumHatasi, match=mesaj) as hata:
        akis.manuel_ilan_ekle(o, sirket="", pozisyon="", **alanlar)
    assert o.ilan is None and "AAAAAAAAAA" not in str(hata.value) and "PPPPPPPPPP" not in str(hata.value)


def test_ilan_akisi_istek_hakki_kullanmaz_ve_gereksinim_cikarmaz(modelsiz):
    o = Oturum()
    yukle(o, A)
    akis.ilan_ara("backend")
    akis.ilan_sec(o, "ILN-001")
    akis.manuel_ilan_ekle(o, baslik="Analist", sirket="", pozisyon="", aciklama="SQL bilgisi")
    assert o.kullanilan_istek == 0 and o.gereksinimler is None and o.kullanim_kayitlari == []
    assert o.cikarim is None and o.aktarim_izni is not None  # CV akışına dokunulmaz.


# --- Statik ilan gereksinimleri ---


def test_sentetik_ilan_secilince_hazir_gereksinimler_bagimsiz_kopya_olarak_kaydedilir(modelsiz):
    o, diger = Oturum(), Oturum()
    akis.ilan_sec(o, "ILN-004")
    akis.ilan_sec(diger, "ILN-004")
    ortak = akis._statik_gereksinimler()["ILN-004"]
    g = o.gereksinimler
    assert g == ortak and g is not ortak and g is not diger.gereksinimler
    assert g.zorunlu_beceriler[0] is not ortak.zorunlu_beceriler[0]
    assert [m.ifade for m in g.zorunlu_beceriler] == ["SQL", "Excel", "Power BI"]
    assert (g.min_deneyim_yili, g.deneyim_kaniti) == (2, "En az 2 yıl ilgili deneyim.")
    # Bir oturumdaki değişiklik ortak veriyi ve diğer oturumu etkilemez.
    g.zorunlu_beceriler.clear()
    assert ortak.zorunlu_beceriler and diger.gereksinimler.zorunlu_beceriler
    assert o.kullanilan_istek == diger.kullanilan_istek == 0


def test_statik_veri_tek_onbellekten_okunur(modelsiz, monkeypatch):
    akis._statik_gereksinimler()
    monkeypatch.setattr(akis, "statik_gereksinimleri_yukle", lambda *_: pytest.fail("önbellek kullanılmadı"))
    o = Oturum()
    for kimlik in ("ILN-001", "ILN-021", "ILN-001"):
        akis.ilan_sec(o, kimlik)
    assert o.gereksinimler.ilan_id == "ILN-001"
    assert akis._statik_gereksinimler()["ILN-021"].min_deneyim_yili == 0


def test_manuel_ilan_statik_gereksinim_almaz(modelsiz):
    o = Oturum()
    akis.ilan_sec(o, "ILN-004")
    # Başlığı sentetik ilanla aynı olsa da manuel ilan hazır veriyle eşleştirilmez.
    akis.manuel_ilan_ekle(o, baslik="Veri Analisti", sirket="", pozisyon="", aciklama="SQL, Excel ve Power BI")
    assert o.ilan.kaynak == "manuel" and o.gereksinimler is None and akis.ilan_gorunumu(o).gereksinimler is None


def test_hazir_veri_yuklenemezse_eski_veya_kismi_gereksinim_yazilmaz(modelsiz, monkeypatch):
    o = Oturum()
    akis.ilan_sec(o, "ILN-004")

    def bozuk():
        raise ValueError("bozuk veri")

    monkeypatch.setattr(akis, "_statik_gereksinimler", bozuk)
    with pytest.raises(OturumHatasi) as hata:
        akis.ilan_sec(o, "ILN-005")
    assert str(hata.value) == akis.GEREKSINIM_GOSTERILEMEDI
    assert o.ilan.id == "ILN-005" and o.gereksinimler is None and akis.ilan_gorunumu(o).gereksinimler is None


# --- Uyum puanı ---

ILAN = "ILN-001"  # Zorunlu becerileri arasında Python bulunan sentetik ilan


@pytest.fixture
def analizli(o, takip):
    """A'nın analizi tamamlanmış, ILN-001 seçilmiş oturum. Model sahtedir, ağ kullanılmaz."""
    cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip)
    akis.ilan_sec(o, ILAN)
    assert analiz_gorunumu(o, takip).durum == "tamamlandi" and o.gereksinimler.ilan_id == ILAN
    return o


def hesaplarken(monkeypatch, islem):
    """Puan hesaplandıktan sonra, kayıttan önce `islem`i çalıştırır."""
    gercek = akis.uyum_skoru_hesapla

    def araya_gir(*args, **kwargs):
        sonuc = gercek(*args, **kwargs)
        islem()
        return sonuc

    monkeypatch.setattr(akis, "uyum_skoru_hesapla", araya_gir)


def test_uyum_puani_hesaplanir_ve_kaydedilir(analizli, takip):
    istek = analizli.kullanilan_istek
    uyum = akis.uyum_hesapla(analizli, takip)
    assert analizli.uyum is uyum and uyum.ilan_id == ILAN and uyum.durum == "hesaplandi"
    assert 0 <= uyum.skor <= 100
    # Puan yalnızca CV'de kanıtı olan maddeye verilir.
    assert [d.gereksinim for d in uyum.guclu_yonler] == ["Python"] and uyum.guclu_yonler[0].cv_kanitlari
    assert akis.uyum_gorunumu(analizli, takip) is uyum
    # Puan yerelde hesaplanır; istek hakkı kullanılmaz, CV ve ilan durumu korunur.
    assert analizli.kullanilan_istek == istek
    assert analizli.cikarim is not None and analizli.aktarim_izni is not None


@pytest.mark.parametrize("hazirla", ["cv_yok", "onay_yok", "izin_yok", "analiz_yok"])
def test_cv_analizi_tamamlanmadan_uyum_hesaplanmaz(takip, hazirla):
    o = Oturum()
    if hazirla != "cv_yok":
        o.cv_ayarla(A)
    if hazirla in ("izin_yok", "analiz_yok"):
        o.cv_onayla(A.ozet)
    if hazirla == "analiz_yok":
        izin_ver(o)
    akis.ilan_sec(o, ILAN)
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(o, takip)
    assert str(hata.value) == akis.UYUM_ANALIZ_YOK
    assert o.uyum is None and o.referans_tarihi is None and akis.uyum_gorunumu(o, takip) is None


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_ayar_degisince_eski_izinle_uyum_hesaplanmaz(analizli, takip, ayar, monkeypatch, degisiklik):
    ayari_degistir(ayar, monkeypatch, degisiklik)
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(analizli, takip)
    assert str(hata.value) == akis.UYUM_ANALIZ_YOK
    assert analizli.uyum is None and analizli.aktarim_izni is None and analizli.cikarim is None
    assert analiz_gorunumu(analizli, takip).durum == "izin_bekliyor"


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_ayar_hesaplama_sirasinda_degisirse_uyum_kaydedilmez(analizli, takip, ayar, monkeypatch, degisiklik):
    hesaplarken(monkeypatch, lambda: ayari_degistir(ayar, monkeypatch, degisiklik))
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(analizli, takip)
    assert str(hata.value) == akis.UYUM_ESKIDI
    assert analizli.uyum is None and analizli.referans_tarihi is None
    assert analizli.aktarim_izni is None and analizli.cikarim is None


def test_izin_hesaplama_sirasinda_geri_cekilirse_uyum_kaydedilmez(analizli, takip, monkeypatch):
    hesaplarken(monkeypatch, lambda: analizli.aktarim_iznini_geri_cek(analizli.aktarim_izni))
    with pytest.raises(OturumHatasi):
        akis.uyum_hesapla(analizli, takip)
    assert analizli.uyum is None and analizli.cikarim is None


def test_manuel_ilanda_uyum_hesaplanmaz(analizli, takip):
    akis.manuel_ilan_ekle(analizli, baslik="Backend Geliştirici", sirket="", pozisyon="", aciklama="Python ve Django")
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(analizli, takip)
    assert str(hata.value) == akis.UYUM_GEREKSINIM_YOK
    assert analizli.uyum is None and akis.uyum_gorunumu(analizli, takip) is None


def test_ilan_secilmeden_uyum_hesaplanmaz(o, takip):
    cv_analiz_et(o, sinirli(o, yanit=Model(cv("Python"))), takip)
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(o, takip)
    assert str(hata.value) == akis.UYUM_ILAN_YOK and o.uyum is None


@pytest.mark.parametrize(
    "degistir",
    [
        pytest.param(lambda o: akis.ilan_sec(o, "ILN-005"), id="baska_ilan"),
        pytest.param(lambda o: o.gereksinimleri_kaydet(o.gereksinimler.model_copy(deep=True)), id="yeni_gereksinim"),
        pytest.param(lambda o: akis.manuel_ilan_ekle(o, baslik="X", sirket="", pozisyon="", aciklama="Python"),
                     id="manuel_ilan"),
    ],
)
def test_hesaplama_sirasinda_ilan_degisirse_uyum_kaydedilmez(analizli, takip, monkeypatch, degistir):
    hesaplarken(monkeypatch, lambda: degistir(analizli))
    with pytest.raises(OturumHatasi):
        akis.uyum_hesapla(analizli, takip)
    assert analizli.uyum is None and analizli.referans_tarihi is None
    assert akis.uyum_gorunumu(analizli, takip) is None


def test_hesaplama_sirasinda_cv_degisirse_uyum_kaydedilmez(analizli, takip, monkeypatch):
    hesaplarken(monkeypatch, lambda: yukle(analizli, B))
    with pytest.raises(OturumHatasi):
        akis.uyum_hesapla(analizli, takip)
    assert analizli.uyum is None and analizli.cikarim is None


@pytest.mark.parametrize(
    "degistir",
    [
        pytest.param(lambda o: yukle(o, B), id="yeni_cv"),
        pytest.param(yeniden_onayla, id="ayni_metin_yeni_onay"),
        pytest.param(lambda o: o.aktarim_iznini_geri_cek(o.aktarim_izni), id="izin_geri_cekildi"),
    ],
)
def test_hesaplamadan_sonra_cv_degisirse_eski_uyum_gosterilmez(analizli, takip, degistir):
    akis.uyum_hesapla(analizli, takip)
    degistir(analizli)
    assert akis.uyum_gorunumu(analizli, takip) is None
    assert analizli.uyum is None and analizli.referans_tarihi is None


def test_yeni_cv_analiz_edilse_de_eski_uyum_gosterilmez(analizli, takip):
    akis.uyum_hesapla(analizli, takip)
    yukle(analizli, B)
    cv_analiz_et(analizli, sinirli(analizli, yanit=Model(cv("Java"))), takip)
    assert analiz_gorunumu(analizli, takip).durum == "tamamlandi"
    assert akis.uyum_gorunumu(analizli, takip) is None


def test_hesaplamadan_sonra_ilan_degisirse_eski_uyum_gosterilmez(analizli, takip):
    akis.uyum_hesapla(analizli, takip)
    akis.ilan_sec(analizli, "ILN-005")
    assert akis.uyum_gorunumu(analizli, takip) is None and analizli.uyum is None
    # Aynı ilana dönülse de eski sonuç geri gelmez; yeniden hesaplanması gerekir.
    akis.ilan_sec(analizli, ILAN)
    assert akis.uyum_gorunumu(analizli, takip) is None


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_hesaplamadan_sonra_ayar_degisirse_eski_uyum_gosterilmez(analizli, takip, ayar, monkeypatch, degisiklik):
    akis.uyum_hesapla(analizli, takip)
    ayari_degistir(ayar, monkeypatch, degisiklik)
    assert akis.uyum_gorunumu(analizli, takip) is None
    assert analizli.uyum is None and analizli.aktarim_izni is None


def test_referans_tarihi_hesaplamayla_birlikte_saklanir(analizli, takip, monkeypatch):
    gun = akis.date(2026, 6, 15)
    tarihler = []
    gercek = akis.uyum_skoru_hesapla

    class SabitTarih(akis.date):
        @classmethod
        def today(cls):
            return gun

    def izle(*args, referans_tarihi, **kwargs):
        tarihler.append(referans_tarihi)
        return gercek(*args, referans_tarihi=referans_tarihi, **kwargs)

    monkeypatch.setattr(akis, "date", SabitTarih)
    monkeypatch.setattr(akis, "uyum_skoru_hesapla", izle)
    uyum = akis.uyum_hesapla(analizli, takip)
    assert tarihler == [gun] and analizli.referans_tarihi == gun and analizli.uyum is uyum


# --- Güncel uyum sonucu yeniden hesaplanmaz ---


def cagrilari_say(monkeypatch):
    """Puanlama motoru ve kayıt çağrılarını sayar; gerçek davranış değişmez."""
    sayac = {"hesapla": 0, "kaydet": 0}
    hesapla, kaydet = akis.uyum_skoru_hesapla, Oturum.uyum_kaydet

    def say_hesapla(*args, **kwargs):
        sayac["hesapla"] += 1
        return hesapla(*args, **kwargs)

    def say_kaydet(self, *args, **kwargs):
        sayac["kaydet"] += 1
        return kaydet(self, *args, **kwargs)

    monkeypatch.setattr(akis, "uyum_skoru_hesapla", say_hesapla)
    monkeypatch.setattr(Oturum, "uyum_kaydet", say_kaydet)
    return sayac


def test_guncel_uyum_varsa_ayni_sonuc_doner_ve_yeniden_hesaplanmaz(analizli, takip, monkeypatch):
    sayac = cagrilari_say(monkeypatch)
    ilk = akis.uyum_hesapla(analizli, takip)
    tarih = analizli.referans_tarihi
    assert sayac == {"hesapla": 1, "kaydet": 1}
    for _ in range(2):  # Çift tıklama ve sonraki yeniden çalıştırma
        assert akis.uyum_hesapla(analizli, takip) is ilk
    assert sayac == {"hesapla": 1, "kaydet": 1}
    assert analizli.uyum is ilk and analizli.referans_tarihi is tarih


def test_yeniden_tiklama_oneri_ve_paketi_silmez(analizli, takip, monkeypatch):
    akis.uyum_hesapla(analizli, takip)
    # Yalnızca kimliği izlenen işaret nesneleri: amaç, yeniden tıklamanın bunlara dokunmadığını görmek.
    oneriler, paket = object(), object()
    analizli.oneriler, analizli.paket = oneriler, paket
    sayac = cagrilari_say(monkeypatch)
    akis.uyum_hesapla(analizli, takip)
    assert sayac == {"hesapla": 0, "kaydet": 0}
    assert analizli.oneriler is oneriler and analizli.paket is paket


@pytest.mark.parametrize(
    "degistir, ilan_id",
    [
        pytest.param(lambda o: akis.ilan_sec(o, "ILN-005"), "ILN-005", id="baska_ilan"),
        pytest.param(lambda o: (akis.ilan_sec(o, "ILN-005"), akis.ilan_sec(o, ILAN)), ILAN, id="ayni_ilana_donus"),
        pytest.param(lambda o: o.gereksinimleri_kaydet(o.gereksinimler.model_copy(deep=True)), ILAN,
                     id="yeni_gereksinim"),
    ],
)
def test_ilan_degisince_eski_sonuc_donmez_yeniden_hesaplanir(analizli, takip, monkeypatch, degistir, ilan_id):
    eski = akis.uyum_hesapla(analizli, takip)
    degistir(analizli)
    sayac = cagrilari_say(monkeypatch)
    yeni = akis.uyum_hesapla(analizli, takip)
    assert yeni is not eski and yeni.ilan_id == ilan_id and analizli.uyum is yeni
    assert sayac == {"hesapla": 1, "kaydet": 1}


@pytest.mark.parametrize("islem", [yeniden_yukle, yeniden_onayla])
def test_cv_degisince_eski_sonuc_donmez_yeni_analizle_yeniden_hesaplanir(analizli, takip, monkeypatch, islem):
    eski = akis.uyum_hesapla(analizli, takip)
    islem(analizli)
    # Yeni analiz tamamlanmadan eski sonuç da yeni sonuç da verilmez.
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(analizli, takip)
    assert str(hata.value) == akis.UYUM_ANALIZ_YOK and analizli.uyum is None
    cv_analiz_et(analizli, sinirli(analizli, yanit=Model(cv("Python"))), takip)
    sayac = cagrilari_say(monkeypatch)
    yeni = akis.uyum_hesapla(analizli, takip)
    assert yeni is not eski and analizli.uyum is yeni and sayac == {"hesapla": 1, "kaydet": 1}


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_ayar_degisince_eski_sonuc_donmez(analizli, takip, ayar, monkeypatch, degisiklik):
    akis.uyum_hesapla(analizli, takip)
    ayari_degistir(ayar, monkeypatch, degisiklik)
    sayac = cagrilari_say(monkeypatch)
    with pytest.raises(OturumHatasi) as hata:
        akis.uyum_hesapla(analizli, takip)
    assert str(hata.value) == akis.UYUM_ANALIZ_YOK
    assert sayac == {"hesapla": 0, "kaydet": 0} and analizli.uyum is None


# --- CV önerileri ---


@pytest.fixture
def uyumlu(analizli, takip):
    """Uyum puanı hesaplanmış oturum (ILN-001, sentetik CV, sahte model)."""
    akis.uyum_hesapla(analizli, takip)
    assert analizli.uyum is not None and analizli.referans_tarihi is not None
    return analizli


def oneri_cagrilari(monkeypatch, araya_gir=None):
    """Öneri motoru çağrılarını ve argümanlarını kaydeder; `araya_gir` üretimden sonra çalışır."""
    cagrilar, gercek = [], akis.cv_onerileri_uret

    def izle(*args, **kwargs):
        cagrilar.append((args, kwargs))
        sonuc = gercek(*args, **kwargs)
        if araya_gir is not None:
            araya_gir()
        return sonuc

    monkeypatch.setattr(akis, "cv_onerileri_uret", izle)
    return cagrilar


def test_guncel_uyum_yokken_oneri_uretilmez(analizli, takip, monkeypatch):
    cagrilar = oneri_cagrilari(monkeypatch)
    with pytest.raises(OturumHatasi) as hata:
        akis.onerileri_uret(analizli, takip)
    assert str(hata.value) == akis.ONERI_UYUM_YOK
    assert cagrilar == [] and analizli.oneriler is None and akis.oneri_gorunumu(analizli, takip) is None


def test_guncel_uyumla_kurali_oneriler_uretilir_ve_uyuma_bagli_kaydedilir(uyumlu, takip, monkeypatch):
    cagrilar = oneri_cagrilari(monkeypatch)
    uyum = uyumlu.uyum
    oneriler = akis.onerileri_uret(uyumlu, takip)
    assert uyumlu.oneriler is oneriler and uyumlu.uyum is uyum
    assert oneriler.ilan_id == ILAN and oneriler.uyum_skoru == uyum.skor and oneriler.oneriler
    assert oneriler.model_durumu == "kullanilmadi" and all(o.karar == "beklemede" for o in oneriler.oneriler)
    # Her öneri uyumdaki bir değerlendirmeye dayanır.
    assert {o.kaynak.gereksinim for o in oneriler.oneriler} <= {d.gereksinim for d in uyum.degerlendirmeler}
    assert akis.oneri_gorunumu(uyumlu, takip) is oneriler
    ((args, kwargs),) = cagrilar
    assert args[4] is uyum and args[0] is uyumlu.cikarim.cv and args[3] is uyumlu.gereksinimler


def test_oneri_motoru_istemcisiz_ve_oturumdaki_referans_tarihiyle_cagrilir(analizli, takip, monkeypatch):
    gun = akis.date(2026, 6, 15)

    class SabitTarih(akis.date):
        @classmethod
        def today(cls):
            return gun

    class ErtesiYil(akis.date):
        @classmethod
        def today(cls):
            return gun.replace(year=2027)

    monkeypatch.setattr(akis, "date", SabitTarih)
    akis.uyum_hesapla(analizli, takip)
    # Uyumdan sonra "bugün" değişse de öneri, uyumun hesaplandığı tarihle üretilir.
    monkeypatch.setattr(akis, "date", ErtesiYil)
    cagrilar = oneri_cagrilari(monkeypatch)
    akis.onerileri_uret(analizli, takip)
    ((_, kwargs),) = cagrilar
    assert kwargs["istemci"] is None
    assert kwargs["referans_tarihi"] is analizli.referans_tarihi and kwargs["referans_tarihi"] == gun


def test_ayni_oneriler_tekrar_istenince_ayni_nesne_doner(uyumlu, takip, monkeypatch):
    ilk = akis.onerileri_uret(uyumlu, takip)
    cagrilar = oneri_cagrilari(monkeypatch)
    sayac = cagrilari_say(monkeypatch)
    for _ in range(2):
        assert akis.onerileri_uret(uyumlu, takip) is ilk
    assert cagrilar == [] and sayac == {"hesapla": 0, "kaydet": 0} and uyumlu.oneriler is ilk


def test_tekrar_uretim_kullanici_kararlarini_korur(uyumlu, takip, monkeypatch):
    from core.cv_oneri import oneri_karari_ver

    oneriler = akis.onerileri_uret(uyumlu, takip)
    kararli = oneri_karari_ver(oneriler, oneriler.oneriler[0].id, "red")
    uyumlu.onerileri_kaydet(kararli, uyum=uyumlu.uyum)
    cagrilar = oneri_cagrilari(monkeypatch)
    assert akis.onerileri_uret(uyumlu, takip) is kararli
    assert cagrilar == [] and uyumlu.oneriler is kararli and uyumlu.oneriler.oneriler[0].karar == "red"


@pytest.mark.parametrize(
    "degistir",
    [
        pytest.param(lambda o: yukle(o, B), id="yeni_cv"),
        pytest.param(yeniden_onayla, id="ayni_metin_yeni_onay"),
        pytest.param(lambda o: akis.ilan_sec(o, "ILN-005"), id="baska_ilan"),
        pytest.param(lambda o: o.gereksinimleri_kaydet(o.gereksinimler.model_copy(deep=True)), id="yeni_gereksinim"),
        pytest.param(lambda o: o.aktarim_iznini_geri_cek(o.aktarim_izni), id="izin_geri_cekildi"),
    ],
)
def test_cv_ilan_veya_uyum_degisince_eski_oneriler_donmez(uyumlu, takip, degistir):
    akis.onerileri_uret(uyumlu, takip)
    degistir(uyumlu)
    assert akis.oneri_gorunumu(uyumlu, takip) is None and uyumlu.oneriler is None


@pytest.mark.parametrize("degisiklik", ["saglayici", "surum"])
def test_ayar_degisince_eski_oneriler_donmez(uyumlu, takip, ayar, monkeypatch, degisiklik):
    akis.onerileri_uret(uyumlu, takip)
    ayari_degistir(ayar, monkeypatch, degisiklik)
    assert akis.oneri_gorunumu(uyumlu, takip) is None
    assert uyumlu.oneriler is None and uyumlu.aktarim_izni is None
    with pytest.raises(OturumHatasi) as hata:
        akis.onerileri_uret(uyumlu, takip)
    assert str(hata.value) == akis.ONERI_UYUM_YOK


def test_ilan_degisip_uyum_yeniden_hesaplaninca_yeni_oneriler_uretilir(uyumlu, takip):
    eski = akis.onerileri_uret(uyumlu, takip)
    akis.ilan_sec(uyumlu, "ILN-005")
    akis.uyum_hesapla(uyumlu, takip)
    yeni = akis.onerileri_uret(uyumlu, takip)
    assert yeni is not eski and yeni.ilan_id == "ILN-005" and uyumlu.oneriler is yeni


@pytest.mark.parametrize(
    "degistir",
    [
        pytest.param(lambda o: yukle(o, B), id="yeni_cv"),
        pytest.param(lambda o: akis.ilan_sec(o, "ILN-005"), id="baska_ilan"),
        pytest.param(lambda o: o.gereksinimleri_kaydet(o.gereksinimler.model_copy(deep=True)), id="yeni_gereksinim"),
        pytest.param(lambda o: o.aktarim_iznini_geri_cek(o.aktarim_izni), id="izin_geri_cekildi"),
    ],
)
def test_uretim_sirasinda_cv_veya_ilan_degisirse_oneriler_kaydedilmez(uyumlu, takip, monkeypatch, degistir):
    oneri_cagrilari(monkeypatch, lambda: degistir(uyumlu))
    with pytest.raises(OturumHatasi) as hata:
        akis.onerileri_uret(uyumlu, takip)
    assert str(hata.value) == akis.ONERI_ESKIDI
    assert uyumlu.oneriler is None and akis.oneri_gorunumu(uyumlu, takip) is None


def test_uretim_sirasinda_baska_calistirma_kaydettiyse_kararlar_ezilmez(uyumlu, takip, monkeypatch):
    from core.cv_oneri import cv_onerileri_uret, oneri_karari_ver

    o = uyumlu
    temel = cv_onerileri_uret(
        o.cikarim.cv, o.onizleme, o.ilan, o.gereksinimler, o.uyum, referans_tarihi=o.referans_tarihi
    )
    kararli = oneri_karari_ver(temel, temel.oneriler[0].id, "kabul")
    oneri_cagrilari(monkeypatch, lambda: o.onerileri_kaydet(kararli, uyum=o.uyum))
    assert akis.onerileri_uret(o, takip) is kararli and o.oneriler is kararli


@pytest.mark.parametrize(
    "hata",
    [ValueError(f"Uyum sonucu: {A.maskeli_metin} sk-test-gizli"), akis.CVGuvenlikHatasi("Beceriler: Python")],
)
def test_oneri_dogrulama_hatalari_guvenli_mesaja_cevrilir(uyumlu, takip, monkeypatch, hata):
    def patla(*_, **__):
        raise hata

    monkeypatch.setattr(akis, "cv_onerileri_uret", patla)
    with pytest.raises(OturumHatasi) as yakalanan:
        akis.onerileri_uret(uyumlu, takip)
    mesaj = str(yakalanan.value)
    assert mesaj == akis.ONERI_URETILEMEDI
    assert "Python" not in mesaj and "sk-test" not in mesaj and yakalanan.value.__cause__ is None
    assert uyumlu.oneriler is None


def test_oneri_gorunumu_uretim_veya_kayit_yapmaz(uyumlu, takip, monkeypatch):
    yasak = {"aktif": True}
    uret, kaydet = akis.cv_onerileri_uret, Oturum.onerileri_kaydet

    def izinli_uret(*args, **kwargs):
        assert not yasak["aktif"], "görünüm öneri üretti"
        return uret(*args, **kwargs)

    def izinli_kaydet(self, *args, **kwargs):
        assert not yasak["aktif"], "görünüm öneri kaydetti"
        return kaydet(self, *args, **kwargs)

    monkeypatch.setattr(akis, "cv_onerileri_uret", izinli_uret)
    monkeypatch.setattr(Oturum, "onerileri_kaydet", izinli_kaydet)
    assert akis.oneri_gorunumu(uyumlu, takip) is None and uyumlu.oneriler is None
    yasak["aktif"] = False
    oneriler = akis.onerileri_uret(uyumlu, takip)
    yasak["aktif"] = True
    assert akis.oneri_gorunumu(uyumlu, takip) is oneriler and uyumlu.oneriler is oneriler


def test_oneri_uretimi_model_embedding_ag_veya_kullanim_hakki_kullanmaz(uyumlu, takip, monkeypatch):
    def yasak(*_, **__):
        raise AssertionError("öneri üretimi modele, embedding'e veya ağa erişmemeli")

    for hedef in ("core.llm.LLMIstemcisi.__init__", "core.llm.LLMIstemcisi.yapilandirilmis_yanit",
                  "core.llm.LLMIstemcisi.embed", "app.akis.istemci_olustur", "app.akis.cv_analiz_et"):  # fmt: skip
        monkeypatch.setattr(hedef, yasak)
    monkeypatch.setattr(socket.socket, "connect", yasak)
    monkeypatch.setattr(socket, "getaddrinfo", yasak)
    istek, kayitlar = uyumlu.kullanilan_istek, list(uyumlu.kullanim_kayitlari)
    assert akis.onerileri_uret(uyumlu, takip).oneriler
    assert uyumlu.kullanilan_istek == istek and uyumlu.kullanim_kayitlari == kayitlar


# --- Öneri kararları ve hazırlık paketi ---


@pytest.fixture
def onerili(uyumlu, takip):
    akis.onerileri_uret(uyumlu, takip)
    return uyumlu


def kabul_et(o, takip):
    return akis.oneri_karari(o, takip, o.oneriler.oneriler[0].id, "kabul")


def paketle(o, takip):
    taslak = akis.paket_taslagi(o, takip)
    return akis.paket_olustur(o, takip, taslak.ozet, dusuk_uyum_onayi=True)


def test_karar_kaydedilir_digerleri_ve_uyum_degismez(onerili, takip):
    once, uyum = onerili.oneriler, onerili.uyum
    sonuc = kabul_et(onerili, takip)
    assert onerili.oneriler is sonuc and sonuc.oneriler[0].karar == "kabul"
    assert sonuc.oneriler[1:] == once.oneriler[1:] and onerili.uyum is uyum


def test_eski_ekranin_karari_yeni_ilana_yazilmaz(onerili, takip):
    eski = onerili.oneriler.oneriler[0].id
    akis.ilan_sec(onerili, "ILN-004")
    with pytest.raises(OturumHatasi):
        akis.oneri_karari(onerili, takip, eski, "kabul")
    akis.uyum_hesapla(onerili, takip)
    yeni = akis.onerileri_uret(onerili, takip)
    with pytest.raises(OturumHatasi):
        akis.oneri_karari(onerili, takip, eski, "kabul")
    assert onerili.oneriler is yeni and not yeni.kabul_edilenler


def test_ayni_anda_verilen_iki_karar_da_korunur(onerili, takip, monkeypatch):
    """İkinci betik araya girerse ilk karar ezilmez; güncel sonuç üzerinden yeniden uygulanır."""
    ilk, ikinci = (o.id for o in onerili.oneriler.oneriler[:2])
    gercek, araya_girildi = akis.oneri_karari_ver, []

    def araya_gir(sonuc, oneri_id, karar):
        yeni = gercek(sonuc, oneri_id, karar)
        if not araya_girildi:
            araya_girildi.append(True)
            akis.oneri_karari(onerili, takip, ikinci, "red")
        return yeni

    monkeypatch.setattr(akis, "oneri_karari_ver", araya_gir)
    akis.oneri_karari(onerili, takip, ilk, "kabul")
    assert [o.karar for o in onerili.oneriler.oneriler[:2]] == ["kabul", "red"]


def test_oneri_veya_kabul_yokken_paket_olusmaz(uyumlu, takip):
    with pytest.raises(OturumHatasi, match="önce önerileri"):
        akis.paket_taslagi(uyumlu, takip)
    akis.onerileri_uret(uyumlu, takip)
    with pytest.raises(OturumHatasi, match="Kabul edilmiş"):
        paketle(uyumlu, takip)
    assert uyumlu.paket is None


def test_paket_gosterilen_taslagin_onayiyla_olusur(onerili, takip):
    kabul_et(onerili, takip)
    taslak = akis.paket_taslagi(onerili, takip)
    assert onerili.paket is None and taslak.durum == "esik_alti"
    with pytest.raises(OturumHatasi, match="eşiğin altında"):
        akis.paket_olustur(onerili, takip, taslak.ozet)
    with pytest.raises(OturumHatasi, match="aynı değil"):
        akis.paket_olustur(onerili, takip, "0" * 64, dusuk_uyum_onayi=True)
    paket = paketle(onerili, takip)
    assert akis.paket_gorunumu(onerili, takip) is paket is onerili.paket


@pytest.mark.parametrize(
    "degistir",
    [
        pytest.param(lambda o, t: akis.oneri_karari(o, t, o.oneriler.oneriler[1].id, "red"), id="karar"),
        pytest.param(lambda o, t: akis.ilan_sec(o, "ILN-004"), id="ilan"),
        pytest.param(lambda o, t: yukle(o, B), id="cv"),
        pytest.param(lambda o, t: o.aktarim_iznini_geri_cek(o.aktarim_izni), id="izin_geri_cekildi"),
    ],
)
def test_girdi_degisince_eski_paket_gosterilmez(onerili, takip, degistir):
    kabul_et(onerili, takip)
    paketle(onerili, takip)
    degistir(onerili, takip)
    assert akis.paket_gorunumu(onerili, takip) is None and onerili.paket is None


def test_karar_ve_paket_istek_hakki_kullanmaz(onerili, takip, monkeypatch):
    istek = onerili.kullanilan_istek
    monkeypatch.setattr(socket.socket, "connect", lambda *_: pytest.fail("ağ kullanıldı"))
    kabul_et(onerili, takip)
    paketle(onerili, takip)
    assert onerili.kullanilan_istek == istek
