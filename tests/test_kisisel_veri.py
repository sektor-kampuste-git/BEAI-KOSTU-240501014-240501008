import re
import time

import pytest

from core.kisisel_veri import _DESENLER, kisisel_verileri_maskele


@pytest.mark.parametrize(
    "tckn",
    [
        "12345678901",
        "123 456 789 01",
        "123-456-789-01",
        "123.456.789.01",
        "123 4567 8901",
    ],
)
def test_tckn_farkli_yazimlarda_maskelenir(tckn):
    sonuc = kisisel_verileri_maskele(f"TCKN: {tckn}")
    assert sonuc == "TCKN: [TCKN_MASKELENDI]"
    assert tckn not in sonuc


@pytest.mark.parametrize(
    "telefon",
    [
        "+90 555 000 00 00",
        "0090 (555) 000-00-00",
        "0555 000 00 00",
        "5550000000",
        "(0555) 000 00 00",
    ],
)
def test_telefon_farkli_yazimlarda_maskelenir(telefon):
    sonuc = kisisel_verileri_maskele(f"Telefon: {telefon}")
    assert sonuc == "Telefon: [TELEFON_MASKELENDI]"
    assert telefon not in sonuc


@pytest.mark.parametrize(
    "eposta",
    [
        "aday.ornek@example.test",
        "Aday.Ornek+cv@Example.Test",
    ],
)
def test_eposta_farkli_yazimlarda_maskelenir(eposta):
    sonuc = kisisel_verileri_maskele(f"E-posta: {eposta}")
    assert sonuc == "E-posta: [EPOSTA_MASKELENDI]"
    assert eposta not in sonuc


@pytest.mark.parametrize(
    "iban",
    [
        "TR00 0000 0000 0000 0000 0000 00",
        "tr00-0000-0000-0000-0000-0000-00",
        "TR" + "0" * 24,
    ],
)
def test_iban_farkli_yazimlarda_maskelenir(iban):
    sonuc = kisisel_verileri_maskele(f"IBAN: {iban}")
    assert sonuc == "IBAN: [IBAN_MASKELENDI]"
    assert iban not in sonuc


def test_birden_cok_veri_turunu_tek_metinde_maskeler():
    metin = (
        "Örnek: 123 456 789 01; 0555 123 45 67; "
        "aday.ornek@example.test; TR00 0000 0000 0000 0000 0000 00"
    )
    sonuc = kisisel_verileri_maskele(metin)

    assert sonuc == (
        "Örnek: [TCKN_MASKELENDI]; [TELEFON_MASKELENDI]; "
        "[EPOSTA_MASKELENDI]; [IBAN_MASKELENDI]"
    )


def test_eposta_icindeki_tckn_benzeri_dizi_tek_eslesme_olarak_maskelenir():
    metin = "aday+12345678901@example.test"
    assert kisisel_verileri_maskele(metin) == "[EPOSTA_MASKELENDI]"


@pytest.mark.parametrize(
    "metin",
    [
        "2024 yılı için 1.200 başvuru alındı.",
        "Normal rapor: 2024 123 45 67 tamamlandı.",
        "Sürüm 3.12.1 ve proje kodu 123-45 korunuyor.",
    ],
)
def test_normal_sayi_metni_yanlislikla_maskelenmez(metin):
    assert kisisel_verileri_maskele(metin) == metin


def test_kisisel_veri_olmayan_metni_degistirmez():
    metin = "Örnek CV metni: Python, veri analizi ve takım çalışması."
    assert kisisel_verileri_maskele(metin) == metin


def test_metin_disindaki_girdiye_anlasilir_hata_verir():
    with pytest.raises(TypeError, match="metin türünde"):
        kisisel_verileri_maskele(None)


@pytest.mark.parametrize(
    "metin,beklenen",
    [
        (
            "Ad Soyad: Örnek Aday",
            "Ad Soyad: [AD_SOYAD_MASKELENDI]",
        ),
        (
            "Adı Soyadı: Örnek Aday",
            "Adı Soyadı: [AD_SOYAD_MASKELENDI]",
        ),
        (
            "Full Name: Sample Candidate",
            "Full Name: [AD_SOYAD_MASKELENDI]",
        ),
        (
            "Doğum Tarihi: 01.01.2000",
            "Doğum Tarihi: [DOGUM_TARIHI_MASKELENDI]",
        ),
        (
            "Date of Birth: 2000-01-01",
            "Date of Birth: [DOGUM_TARIHI_MASKELENDI]",
        ),
        (
            "Adres: Örnek Mahallesi, Örnek Sokak",
            "Adres: [ADRES_MASKELENDI]",
        ),
        (
            "Address: Sample Street",
            "Address: [ADRES_MASKELENDI]",
        ),
        (
            "https://www.linkedin.com/in/ornek-aday",
            "[LINKEDIN_MASKELENDI]",
        ),
        (
            "https://github.com/ornek-aday",
            "[GITHUB_MASKELENDI]",
        ),
    ],
)
def test_yeni_kisisel_veri_turleri_maskelenir(metin, beklenen):
    assert kisisel_verileri_maskele(metin) == beklenen


def test_mesleki_bilgiler_ve_tarihler_korunur():
    metin = (
        "Beceriler: Python, SQL\n"
        "Eğitim: Bilgisayar Mühendisliği\n"
        "Başlangıç Tarihi: 01.09.2022\n"
        "Bitiş Tarihi: 15.06.2026\n"
        "Kurum: Örnek Teknoloji"
    )

    assert kisisel_verileri_maskele(metin) == metin


def test_maskeleme_tekrarlandiginda_sonuc_degismez():
    metin = (
        "Ad Soyad: Örnek Aday\n"
        "Doğum Tarihi: 01.01.2000\n"
        "Adres: Örnek Sokak\n"
        "E-posta: aday@example.test\n"
        "Telefon: 0555 000 00 00\n"
        "https://github.com/ornek-aday"
    )

    sonuc = kisisel_verileri_maskele(metin)

    assert kisisel_verileri_maskele(sonuc) == sonuc


@pytest.mark.parametrize(
    "metin",
    [
        f"{on}{ara}{govde}"
        for on in ("+90", "0090", "+90 0", "+90 - 0 ", "0090.0.", "0", "")
        for ara in ("", " ", "  ", "-", ". ")
        for govde in ("532 000 00 00", "(532) 000-00-00", "0532 000 00 00", "(0212)0000000", "5320000000")
    ],
)
def test_telefon_deseni_onceki_yazimla_ayni_yerleri_bulur(metin):
    eski = re.compile(
        r"(?<!\w)(?:(?:\+90|0090)[\s.-]*0?[\s.-]*|)?"
        r"\(?0?(?:5\d{2}|[2-4]\d{2})\)?[\s.-]*\d{3}"
        r"[\s.-]*\d{2}[\s.-]*\d{2}\)?(?!\w)"
    )
    yeni = dict(_DESENLER)["TELEFON"]
    for aday in (metin, f"Tel: {metin}, ofis", f"x{metin}", f"{metin}1"):
        assert [m.span() for m in yeni.finditer(aday)] == [m.span() for m in eski.finditer(aday)]


@pytest.mark.parametrize("dolgu", [" ", ".-", " 0", "\n"])
def test_uzun_ayiricilar_maskelemeyi_yavaslatmaz(dolgu):
    """Regresyon: "0090" ardından gelen 100 bin boşluk iki dakikadan uzun sürüyordu."""
    metin = "0090" + dolgu * (99_000 // len(dolgu))
    baslangic = time.perf_counter()
    kisisel_verileri_maskele(metin)
    assert time.perf_counter() - baslangic < 5
