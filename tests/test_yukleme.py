"""Yükleme akışı: ham dosyanın silinmesi, sıra, oturum ayrımı ve gizlilik."""

import gc
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.formparsers import MultiPartParser
from streamlit.runtime.memory_uploaded_file_manager import MemoryUploadedFileManager
from streamlit.runtime.uploaded_file_manager import UploadedFile, UploadedFileRec
from streamlit.testing.v1 import AppTest

from app import yukleme
from app.oturum import Oturum
from app.yukleme import YuklemeHatasi, YuklemeTakibi, dosyayi_isle, onizleme_uret
from core.cv_analiz import CVCikarimSonucu, cv_onizleme_hazirla
from core.cv_metin import MAX_DOSYA_BOYUTU
from core.cv_model import CVYapisi
from tests.test_cv_isci import yavas_pdf
from tests.test_cv_metin import _ornek_docx, _ornek_pdf

KOK = Path(__file__).resolve().parent.parent
GIZLI_AD = "Gizli_Aday_Adi.pdf"
GIZLI_METIN = "gizli.aday@example.test"


@pytest.fixture
def depo(monkeypatch):
    """Gerçek Streamlit deposu; dosyayı o oturuma ekleyen işlevi de taşır."""
    yonetici = MemoryUploadedFileManager("/yukle")
    baglam = threading.local()
    monkeypatch.setattr(
        yukleme, "get_script_run_ctx",
        lambda: SimpleNamespace(uploaded_file_mgr=yonetici, session_id=getattr(baglam, "oturum", "o1")),
    )  # fmt: skip

    def ekle(icerik, ad=GIZLI_AD, oturum="o1"):
        baglam.oturum = oturum
        kayit = UploadedFileRec(file_id=f"{oturum}-{time.monotonic_ns()}", name=ad, type="", data=icerik)
        yonetici.add_file(oturum, kayit)
        return UploadedFile(kayit, None)

    return SimpleNamespace(
        ekle=ekle, baglam=baglam, adet=lambda: sum(len(dosyalar) for dosyalar in yonetici.file_storage.values())
    )


def yukle(depo, icerik, oturum, takip, ad=GIZLI_AD):
    dosya = depo.ekle(icerik, ad)
    dosyayi_isle(dosya, takip.anahtar, oturum, takip)
    return dosya


# --- Ham dosyanın bırakılması ---


@pytest.mark.parametrize("icerik", [_ornek_pdf(f"Python {GIZLI_METIN}"), b"%PDF- bozuk", b""])
def test_ham_dosya_basarida_ve_hatada_depodan_silinir_ve_kapatilir(depo, icerik):
    oturum, takip = Oturum(), YuklemeTakibi()
    dosya = yukle(depo, icerik, oturum, takip)
    assert depo.adet() == 0 and dosya.closed
    assert takip.durum == ("tamamlandi" if len(icerik) > 100 else "hata")


def test_ham_dosya_islem_baslamadan_once_silinir(depo, monkeypatch):
    gorulen = []

    def uret(uzanti, icerik):
        gorulen.append((uzanti, depo.adet()))
        return cv_onizleme_hazirla("Python")

    monkeypatch.setattr(yukleme, "onizleme_uret", uret)
    yukle(depo, _ornek_pdf(), Oturum(), YuklemeTakibi(), ad="CV.PDF")
    assert gorulen == [(".pdf", 0)]


def test_islem_bitince_ham_baytlara_python_referansi_kalmaz(depo):
    class Izlenen(bytes):
        """Çöp toplayıcının listesinde bulunabilen `bytes`."""

    class Dosya:
        name, file_id = GIZLI_AD, "x"

        def getvalue(self):
            return Izlenen(_ornek_pdf())

        def close(self):
            pass

    takip = YuklemeTakibi()
    dosyayi_isle(Dosya(), takip.anahtar, Oturum(), takip)
    gc.collect()
    assert takip.durum == "tamamlandi"
    assert not any(type(nesne) is Izlenen for nesne in gc.get_objects())


def test_depodan_silinemeyen_dosya_islenmez(monkeypatch):
    monkeypatch.setattr(yukleme, "get_script_run_ctx", lambda: None)
    monkeypatch.setattr(yukleme, "onizleme_uret", lambda *_: pytest.fail("dosya işlendi"))
    oturum, takip = Oturum(), YuklemeTakibi()
    dosya = UploadedFile(UploadedFileRec("1", GIZLI_AD, "", _ornek_pdf()), None)
    dosyayi_isle(dosya, takip.anahtar, oturum, takip)
    assert takip.durum == "hata" and oturum.onizleme is None


def test_web_sunucusu_izin_verilen_dosyayi_diske_tasirmaz():
    assert MultiPartParser.spool_max_size > MAX_DOSYA_BOYUTU
    with tempfile.SpooledTemporaryFile(max_size=MultiPartParser.spool_max_size) as gecici:
        gecici.write(b"x" * MAX_DOSYA_BOYUTU)
        assert not gecici._rolled


# --- Ayrı işlem ---


def test_ham_metin_ana_islemde_olusturulmaz(monkeypatch):
    for ad in ("cv_dosyasindan_metin_cikar", "_pdf_metin_cikar", "_docx_metin_cikar"):
        monkeypatch.setattr(f"core.cv_metin.{ad}", lambda *_: pytest.fail("ana işlemde okundu"))
    assert "[EPOSTA_MASKELENDI]" in onizleme_uret(".pdf", _ornek_pdf(f"Python {GIZLI_METIN}")).maskeli_metin


def test_islem_api_anahtarini_ve_dosya_adini_almaz(depo, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "SENTETIK_ANAHTAR")
    gercek, cagrilar = subprocess.run, []

    def izle(komut, **secenekler):
        cagrilar.append((komut, secenekler))
        return gercek(komut, **secenekler)

    monkeypatch.setattr(subprocess, "run", izle)
    yukle(depo, _ornek_pdf(), Oturum(), YuklemeTakibi())
    ((komut, secenekler),) = cagrilar
    assert set(secenekler["env"]) <= {"LD_LIBRARY_PATH", "SYSTEMROOT"}
    assert "Gizli" not in " ".join(komut) and komut[-1] == ".pdf"


def _calisiyor(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sinyalleri gerekir")
def test_suresi_dolan_islem_oldurulur_ve_uygulama_calismaya_devam_eder(tmp_path, monkeypatch):
    """İşlemci kullanmadan bekleyen ve SIGTERM'i yok sayan işlem de sonlandırılmalıdır."""
    isci, pid_yolu = tmp_path / "isci.py", tmp_path / "pid"
    isci.write_text(
        "import os, signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        f"open({str(pid_yolu)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n",
        encoding="utf-8",
    )
    with monkeypatch.context() as gecici:
        gecici.setattr(yukleme, "_ISCI", isci)
        gecici.setattr(yukleme, "ISLEM_SURESI_SN", 2)
        baslangic = time.monotonic()
        with pytest.raises(YuklemeHatasi, match="güvenli sınırlar") as hata:
            onizleme_uret(".pdf", b"x" * 5_000_000)
        assert time.monotonic() - baslangic < 10
    assert hata.value.__cause__ is None and hata.value.__context__ is None
    assert not _calisiyor(int(pid_yolu.read_text()))
    assert "Sample" in onizleme_uret(".pdf", _ornek_pdf()).maskeli_metin


def test_cok_yavas_dosya_reddedilir_ve_sonraki_dosya_okunur():
    baslangic = time.monotonic()
    with pytest.raises(YuklemeHatasi, match="güvenli sınırlar"):
        onizleme_uret(".pdf", yavas_pdf())
    assert time.monotonic() - baslangic < yukleme.ISLEM_SURESI_SN + 5
    assert onizleme_uret(".docx", _ornek_docx()).maskeli_metin


@pytest.mark.parametrize("kod", ["print('bozuk')", "raise SystemExit(3)", "print('[]')", "print('{}')"])
def test_beklenmeyen_islem_ciktisi_guvenle_reddedilir(depo, tmp_path, monkeypatch, kod):
    isci = tmp_path / "isci.py"
    isci.write_text(kod, encoding="utf-8")
    monkeypatch.setattr(yukleme, "_ISCI", isci)
    oturum, takip = Oturum(), YuklemeTakibi()
    yukle(depo, _ornek_pdf(), oturum, takip)
    assert takip.durum == "hata" and takip.hata and oturum.onizleme is None


def test_ayni_anda_calisan_islem_sayisi_sinirlidir(monkeypatch):
    monkeypatch.setattr(yukleme, "_ESZAMANLI", threading.BoundedSemaphore(1))
    monkeypatch.setattr(yukleme, "_SIRA_BEKLEME_SN", 0.05)
    with yukleme._ESZAMANLI, pytest.raises(YuklemeHatasi, match="çok sayıda"):
        onizleme_uret(".pdf", _ornek_pdf())
    assert onizleme_uret(".pdf", _ornek_pdf())


# --- Oturum ve sıra ---


def dolu_oturum():
    oturum = Oturum()
    oturum.cv_ayarla(cv_onizleme_hazirla("Önceki CV: Java"))
    oturum.cv_onayla(oturum.onizleme.ozet)
    oturum.cikarim_kaydet(
        CVCikarimSonucu(cv=CVYapisi(), dogrulanamayan_alanlar=[]), oturum.onizleme.ozet,
        izin=oturum.aktarim_izni_ver(oturum.onizleme.ozet, "test-surumu", ("OpenRouter",)),
    )  # fmt: skip
    return oturum


def test_reddedilen_dosya_onceki_cvyi_ve_sonucu_korur(depo):
    oturum, takip = dolu_oturum(), YuklemeTakibi()
    onceki = (oturum.onizleme, oturum.cv_onayi, oturum.cikarim)
    yukle(depo, b"%PDF- bozuk", oturum, takip)
    assert takip.durum == "hata"
    assert all(a is b for a, b in zip(onceki, (oturum.onizleme, oturum.cv_onayi, oturum.cikarim), strict=True))


def test_yeni_gecerli_cv_eski_onayi_ve_sonucu_siler(depo):
    oturum, takip = dolu_oturum(), YuklemeTakibi()
    yukle(depo, _ornek_pdf("Yeni CV"), oturum, takip)
    assert "Yeni CV" in oturum.onizleme.maskeli_metin and oturum.cv_onayi is oturum.cikarim is None


def test_ayni_cv_yeniden_yuklenince_eski_onay_ve_sonuc_silinir(depo):
    oturum, takip = Oturum(), YuklemeTakibi()
    yukle(depo, _ornek_pdf("Python"), oturum, takip)
    ozet = oturum.onizleme.ozet
    oturum.cv_onayla(ozet)
    oturum.cikarim_kaydet(
        CVCikarimSonucu(cv=CVYapisi(), dogrulanamayan_alanlar=[]), ozet,
        izin=oturum.aktarim_izni_ver(ozet, "test-surumu", ("OpenRouter",)),
    )  # fmt: skip
    yukle(depo, _ornek_pdf("Python"), oturum, takip)
    assert oturum.onizleme.ozet == ozet and oturum.cv_onayi is oturum.cikarim is None


@pytest.mark.parametrize("son_gecerli", [True, False])
def test_gec_biten_eski_yukleme_yenisinin_sonucunu_ezmez(depo, monkeypatch, son_gecerli):
    basladi, devam = threading.Event(), threading.Event()

    def uret(_uzanti, icerik):
        if icerik == b"eski":
            basladi.set()
            assert devam.wait(10)
        elif not son_gecerli:
            raise YuklemeHatasi("Yeni dosya reddedildi.")
        return cv_onizleme_hazirla(icerik.decode())

    monkeypatch.setattr(yukleme, "onizleme_uret", uret)
    oturum, takip = Oturum(), YuklemeTakibi()
    eski = threading.Thread(target=yukle, args=(depo, b"eski", oturum, takip))
    eski.start()
    assert basladi.wait(10) and takip.durum == "suruyor"
    yukle(depo, b"yeni", oturum, takip)
    devam.set()
    eski.join(10)
    assert depo.adet() == 0
    if son_gecerli:
        assert takip.durum == "tamamlandi" and oturum.onizleme.maskeli_metin == "yeni"
    else:
        assert takip.hata == "Yeni dosya reddedildi." and oturum.onizleme is None


@pytest.mark.parametrize("gecerli", [True, False])
def test_iptal_edilen_yukleme_silinen_oturuma_yazamaz(depo, monkeypatch, gecerli):
    basladi, devam = threading.Event(), threading.Event()

    def uret(*_):
        basladi.set()
        assert devam.wait(10)
        if not gecerli:
            raise YuklemeHatasi("Dosya reddedildi.")
        return cv_onizleme_hazirla("Python")

    monkeypatch.setattr(yukleme, "onizleme_uret", uret)
    oturum, takip = Oturum(), YuklemeTakibi()
    is_ = threading.Thread(target=yukle, args=(depo, b"cv", oturum, takip))
    is_.start()
    assert basladi.wait(10)
    eski_anahtar = takip.anahtar
    takip.iptal_et()
    oturum.verileri_temizle()
    devam.set()
    is_.join(10)
    assert oturum == Oturum() and (takip.durum, takip.hata) == ("bos", None) and depo.adet() == 0
    # Yükleme alanı boşalır ve yeni dosya kabul edilir.
    assert takip.anahtar != eski_anahtar and takip.basla(takip.anahtar) is not None


def test_ayni_dosya_iki_betikte_bir_kez_islenir(depo, monkeypatch):
    adet = []
    monkeypatch.setattr(yukleme, "onizleme_uret", lambda *_: adet.append(1) or cv_onizleme_hazirla("Python"))
    oturum, takip = Oturum(), YuklemeTakibi()
    dosya, anahtar = depo.ekle(_ornek_pdf()), takip.anahtar
    dosyayi_isle(dosya, anahtar, oturum, takip)
    dosyayi_isle(dosya, anahtar, oturum, takip)
    assert adet == [1] and takip.durum == "tamamlandi"


def test_kullanicilarin_es_zamanli_yuklemeleri_karismaz(depo):
    kisiler = {ad: (Oturum(), YuklemeTakibi()) for ad in ("bir", "iki", "uc", "dort")}

    def calis(ad):
        oturum, takip = kisiler[ad]
        dosyayi_isle(depo.ekle(_ornek_pdf(f"Kisi {ad}"), oturum=ad), takip.anahtar, oturum, takip)

    isler = [threading.Thread(target=calis, args=(ad,)) for ad in kisiler]
    for is_ in isler:
        is_.start()
    for is_ in isler:
        is_.join(60)
    assert {ad: oturum.onizleme.maskeli_metin for ad, (oturum, _) in kisiler.items()} == {
        ad: f"Kisi {ad}" for ad in kisiler
    }
    assert depo.adet() == 0


# --- Gizlilik ve arayüz ---


@pytest.mark.parametrize("hata", [RuntimeError(GIZLI_METIN), ValueError(GIZLI_METIN), None])
def test_loglarda_ve_durumda_dosya_adi_veya_icerik_yoktur(depo, monkeypatch, caplog, capfd, hata):
    caplog.set_level(logging.DEBUG)
    if hata is not None:
        monkeypatch.setattr(yukleme, "onizleme_uret", lambda *_: (_ for _ in ()).throw(hata))
    oturum, takip = Oturum(), YuklemeTakibi()
    yukle(depo, _ornek_pdf(f"Python {GIZLI_METIN}"), oturum, takip)
    cikti = capfd.readouterr()
    gorunen = caplog.text + cikti.out + cikti.err + repr(vars(takip)) + repr(takip) + repr(vars(oturum))
    assert GIZLI_METIN not in gorunen and "Gizli_Aday" not in gorunen
    assert takip.durum == ("tamamlandi" if hata is None else "hata")


@pytest.fixture
def at():
    return AppTest.from_file(str(KOK / "app" / "main.py"), default_timeout=60).run()


def html(at):
    return "".join(h.proto.body for h in at.get("html") if not h.proto.body.startswith(("<style>", "<script>")))


def sec(at, ad, icerik):
    at.file_uploader[0].set_value((ad, icerik, "application/pdf")).run()
    assert not at.exception
    return at


def test_arayuz_dosyayi_okur_alani_bosaltir_ve_metni_gostermez(at):
    ilk_anahtar = at.file_uploader[0].key
    sec(at, GIZLI_AD, _ornek_pdf(f"Python {GIZLI_METIN}"))
    oturum = at.session_state["beai_oturum"]
    assert oturum.onizleme.maskeli_metin == "Python [EPOSTA_MASKELENDI]" and oturum.cv_onayi is None
    assert oturum.kullanilan_istek == 0
    assert "okundu ve maskelendi" in html(at)
    # Metin ana sayfada değil, bağlantının açtığı inceleme ekranında gösterilir.
    assert [b.proto.page for b in at.get("page_link") if b.proto.label == "Maskeli metni incele"] == ["analizler"]
    assert "EPOSTA_MASKELENDI" not in html(at) and "Gizli_Aday" not in html(at) and not at.button
    assert at.file_uploader[0].key != ilk_anahtar and not at.file_uploader[0].value
    assert ilk_anahtar not in at.session_state
    assert "Gizli_Aday" not in repr(at.session_state)


def test_arayuz_hatada_onceki_cvnin_korundugunu_soyler(at):
    sec(at, "a.pdf", b"%PDF- bozuk")
    assert 'role="alert"' in html(at) and "korunuyor" not in html(at)
    sec(at, "a.pdf", _ornek_pdf("Python"))
    assert 'role="alert"' not in html(at)
    sec(at, "b.docx", b"bozuk")
    assert "Önceki CV’niz korunuyor." in html(at)
    assert at.session_state["beai_oturum"].onizleme.maskeli_metin == "Python"
