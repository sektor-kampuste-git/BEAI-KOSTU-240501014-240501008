"""CV işleme modüllerinin birlikte çalışma testleri."""

import pytest

from core.cv_metin import cv_dosyasindan_metin_cikar
from core.kisisel_veri import kisisel_verileri_maskele
from core.cv_model import (
    cv_yapisi_dogrula,
    GuvenliCVDogrulamaHatasi,
)
from tests.test_cv_metin import _ornek_pdf, _ornek_docx


@pytest.mark.parametrize("uzanti", ["pdf", "docx"])
def test_cv_okuma_maskeleme_ve_model_dogrulama(uzanti):
    ham_metin = (
        "Python SQL; "
        "aday@example.test; "
        "0555 000 00 00"
    )

    icerik = (
        _ornek_pdf(ham_metin)
        if uzanti == "pdf"
        else _ornek_docx(ham_metin)
    )

    metin = cv_dosyasindan_metin_cikar(
        f"ornek.{uzanti}", icerik
    )

    maskeli_metin = kisisel_verileri_maskele(metin)

    assert "aday@example.test" not in maskeli_metin
    assert "0555 000 00 00" not in maskeli_metin

    assert "[EPOSTA_MASKELENDI]" in maskeli_metin
    assert "[TELEFON_MASKELENDI]" in maskeli_metin

    assert "Python" in maskeli_metin
    assert "SQL" in maskeli_metin

    # LLM katmanı henüz hazır olmadığı için
    # yapılandırılmış çıktı sentetik olarak oluşturulur.
    cv = cv_yapisi_dogrula({
        "kisisel_bilgiler": {
            "profesyonel_ozet": maskeli_metin
        }
    })

    assert (
        cv.kisisel_bilgiler.profesyonel_ozet
        == maskeli_metin
    )


def test_maskelenmemis_cv_model_tarafindan_reddedilir():
    icerik = _ornek_docx(
        "E-posta: aday@example.test"
    )

    ham_metin = cv_dosyasindan_metin_cikar(
        "ornek.docx", icerik
    )

    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula({
            "kisisel_bilgiler": {
                "profesyonel_ozet": ham_metin
            }
        })

    assert "aday@example.test" not in str(hata.value)
    assert "aday@example.test" not in hata.value.json()


def test_docx_kisisel_alanlar_ve_mesleki_bilgiler():
    ham_metin = (
        "Ad Soyad: Örnek Aday\n"
        "Doğum Tarihi: 01.01.2000\n"
        "Adres: Örnek Sokak\n"
        "Beceriler: Python, SQL"
    )

    metin = cv_dosyasindan_metin_cikar(
        "ornek.docx", _ornek_docx(ham_metin)
    )

    sonuc = kisisel_verileri_maskele(metin)

    assert "Örnek Aday" not in sonuc
    assert "01.01.2000" not in sonuc
    assert "Örnek Sokak" not in sonuc

    assert "[AD_SOYAD_MASKELENDI]" in sonuc
    assert "[DOGUM_TARIHI_MASKELENDI]" in sonuc
    assert "[ADRES_MASKELENDI]" in sonuc

    assert "Beceriler: Python, SQL" in sonuc
