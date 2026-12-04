import pytest

from core.kisisel_veri import kisisel_verileri_maskele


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
