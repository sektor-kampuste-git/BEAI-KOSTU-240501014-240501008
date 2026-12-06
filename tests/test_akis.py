"""app/akis.py testleri. CV'ler sentetik, model sahtedir; ağ kullanılmaz."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event

import pytest
from streamlit.testing.v1 import AppTest

from app.akis import AnalizSuruyorHatasi, AnalizTakibi, analiz_gorunumu, cv_analiz_et
from app.oturum import Oturum, OturumHatasi
from core.cv_analiz import cv_onizleme_hazirla
from core.cv_model import CVYapisi
from core.llm import LLMHatasi
from core.rag import manuel_ilan_olustur
from tests.test_oturum import paralel, sinirli

SURE = 10  # İş parçacıklarını beklemenin üst sınırı (sn)
A = cv_onizleme_hazirla("Beceriler: Python")
B = cv_onizleme_hazirla("Beceriler: Java")


def cv(beceri):
    return CVYapisi(teknik_beceriler=[{"ad": beceri}])


def beceriler(gorunum):
    return [b.ad for b in gorunum.cikarim.cv.teknik_beceriler]


def yukle(o, onizleme):
    o.cv_ayarla(onizleme)
    o.cv_onayla(onizleme.ozet)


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
