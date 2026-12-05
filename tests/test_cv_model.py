from datetime import date

import pytest
from pydantic import ValidationError

from core.cv_model import (
    CVYapisi,
    GuvenliCVDogrulamaHatasi,
    IsDeneyimi,
    KisiselBilgiler,
    cv_yapisi_dogrula,
    guvenli_model_dogrula,
)


def test_bos_cv_eksik_bilgileri_kabul_eder():
    cv = CVYapisi()

    assert cv.kisisel_bilgiler.profesyonel_unvan is None
    assert cv.egitim_bilgileri == []
    assert cv.is_deneyimleri == []
    assert cv.teknik_beceriler == []
    assert cv.projeler == []
    assert cv.sertifikalar == []
    assert cv.yabanci_diller == []


def test_cv_modeli_tum_bolumleri_saklayabilir():
    cv = CVYapisi(
        kisisel_bilgiler={
            "profesyonel_unvan": "Veri Analisti",
            "konum_sehir": "Örnekşehir",
            "profesyonel_ozet": "Python ve raporlama deneyimi.",
        },
        egitim_bilgileri=[
            {
                "kurum": "Örnek Üniversite",
                "program": "Bilgisayar Mühendisliği",
                "derece": "Lisans",
                "baslangic_tarihi": "2020-09-01",
                "bitis_tarihi": "2024-06-15",
            }
        ],
        is_deneyimleri=[
            {
                "kurum": "Örnek Teknoloji",
                "pozisyon": "Stajyer Geliştirici",
                "aciklama": "Python ile sentetik veri işleme çalışmaları.",
                "baslangic_tarihi": "2023-06-01",
                "bitis_tarihi": "2023-09-01",
            }
        ],
        teknik_beceriler=[{"ad": "Python", "seviye": "Orta"}],
        projeler=[
            {
                "ad": "Örnek Analiz Projesi",
                "aciklama": "Sentetik verileri görselleştirir.",
                "teknolojiler": ["Python", "pandas"],
                "baslangic_tarihi": "2024-01-01",
                "bitis_tarihi": "2024-04-01",
            }
        ],
        sertifikalar=[
            {
                "ad": "Örnek Python Sertifikası",
                "veren_kurum": "Örnek Akademi",
                "verilis_tarihi": "2024-05-01",
            }
        ],
        yabanci_diller=[{"dil": "İngilizce", "seviye": "B2"}],
    )

    assert cv.egitim_bilgileri[0].bitis_tarihi == date(2024, 6, 15)
    assert cv.projeler[0].teknolojiler == ["Python", "pandas"]
    assert cv.yabanci_diller[0].seviye == "B2"


@pytest.mark.parametrize(
    "hassas_deger",
    [
        "12345678901",
        "0555 000 00 00",
        "aday.ornek@example.test",
        "TR" + "0" * 24,
    ],
)
def test_ham_hassas_veri_ana_modelde_reddedilir(hassas_deger):
    with pytest.raises(ValidationError, match="Maskelenmemiş hassas veri"):
        CVYapisi(
            kisisel_bilgiler={"profesyonel_ozet": f"Aday bilgisi: {hassas_deger}"}
        )


def test_ham_hassas_veri_ic_ice_alt_modelde_reddedilir():
    with pytest.raises(ValidationError, match="Maskelenmemiş hassas veri"):
        CVYapisi(
            is_deneyimleri=[
                {
                    "kurum": "Örnek Kurum",
                    "aciklama": "İletişim: aday.ornek@example.test",
                }
            ]
        )


def test_ham_hassas_veri_liste_elemaninda_reddedilir():
    with pytest.raises(ValidationError, match="Maskelenmemiş hassas veri"):
        CVYapisi(
            projeler=[
                {
                    "ad": "Örnek Proje",
                    "teknolojiler": ["Python", "0555 000 00 00"],
                }
            ]
        )


def test_ic_ice_listelerdeki_ham_iban_reddedilir():
    with pytest.raises(ValidationError, match="Maskelenmemiş hassas veri"):
        CVYapisi(
            egitim_bilgileri=[
                {"kurum": "Örnek Üniversite", "program": "TR" + "0" * 24}
            ]
        )


def test_maskelenmis_hassas_veri_etiketleri_kabul_edilir():
    cv = CVYapisi(
        kisisel_bilgiler={
            "profesyonel_ozet": "Telefon [TELEFON_MASKELENDI], e-posta [EPOSTA_MASKELENDI]"
        },
        projeler=[
            {
                "aciklama": "TCKN [TCKN_MASKELENDI], IBAN [IBAN_MASKELENDI]",
                "teknolojiler": ["Python"],
            }
        ],
    )

    assert "[TELEFON_MASKELENDI]" in cv.kisisel_bilgiler.profesyonel_ozet
    assert "[IBAN_MASKELENDI]" in cv.projeler[0].aciklama


def test_modelde_tanimlanmayan_alan_ana_modelde_reddedilir():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CVYapisi(kaynak_dosya="cv.pdf")


def test_modelde_tanimlanmayan_alan_alt_modelde_reddedilir():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CVYapisi(kisisel_bilgiler={"telefon": "maskeli olsa bile alan yok"})


def test_gecersiz_tarih_reddedilir():
    with pytest.raises(ValidationError):
        CVYapisi(egitim_bilgileri=[{"baslangic_tarihi": "2024-02-30"}])


@pytest.mark.parametrize("yil", [1899, 2101])
def test_mantiksiz_tarih_yili_reddedilir(yil):
    with pytest.raises(ValidationError, match="Tarih yılı"):
        CVYapisi(
            is_deneyimleri=[
                {"baslangic_tarihi": date(yil, 1, 1).isoformat()}
            ]
        )


def test_bitis_tarihi_baslangictan_once_olamaz():
    with pytest.raises(ValidationError, match="Bitiş tarihi"):
        CVYapisi(
            projeler=[
                {
                    "baslangic_tarihi": "2024-05-01",
                    "bitis_tarihi": "2024-04-30",
                }
            ]
        )


def test_hassas_deger_hata_mesajina_yazilmaz():
    eposta = "aday.ornek@example.test"
    with pytest.raises(ValidationError) as hata:
        CVYapisi(kisisel_bilgiler={"profesyonel_ozet": eposta})

    assert eposta not in str(hata.value)


def test_guvenli_ana_model_hatasinin_str_errors_ve_json_ciktilari_veri_sizdirmaz():
    hassas_degerler = [
        "12345678901",
        "0555 000 00 00",
        "aday.ornek@example.test",
        "TR" + "0" * 24,
    ]
    metin = " | ".join(hassas_degerler)

    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula(
            {"kisisel_bilgiler": {"profesyonel_ozet": metin}}
        )

    ciktilar = [str(hata.value), str(hata.value.errors()), hata.value.json()]
    for hassas_deger in hassas_degerler:
        assert all(hassas_deger not in cikti for cikti in ciktilar)

    hata_detayi = hata.value.errors()[0]
    assert set(hata_detayi) == {"loc", "type", "msg"}
    assert hata_detayi["type"] == "value_error"


def test_guvenli_alt_model_hatasi_ham_veriyi_disari_vermez():
    eposta = "aday.ornek@example.test"
    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        guvenli_model_dogrula(IsDeneyimi, {"aciklama": f"İletişim: {eposta}"})

    assert eposta not in str(hata.value)
    assert eposta not in str(hata.value.errors())
    assert eposta not in hata.value.json()


def test_guvenli_dogrulama_model_construct_ile_olusturulani_yeniden_tarar():
    eposta = "aday.ornek@example.test"
    dogrulanmamis_model = KisiselBilgiler.model_construct(profesyonel_ozet=eposta)

    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        guvenli_model_dogrula(KisiselBilgiler, dogrulanmamis_model)

    assert eposta not in str(hata.value)
    assert eposta not in str(hata.value.errors())
    assert eposta not in hata.value.json()


def test_guvenli_dogrulama_sayi_turundeki_tckn_adayini_reddeder():
    tckn = 12345678901
    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula({"kisisel_bilgiler": {"profesyonel_ozet": tckn}})

    for cikti in (str(hata.value), str(hata.value.errors()), hata.value.json()):
        assert str(tckn) not in cikti


def test_guvenli_hata_alan_yolunu_ve_hata_turunu_korur():
    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula(
            {"egitim_bilgileri": [{"baslangic_tarihi": "2024-02-30"}]}
        )

    ayrinti = hata.value.errors()[0]
    assert ayrinti["loc"] == ("egitim_bilgileri", 0, "baslangic_tarihi")
    assert ayrinti["type"]
    assert "egitim_bilgileri.0.baslangic_tarihi" in str(hata.value)


def test_guvenli_hata_ham_pydantic_hatasini_context_olarak_tasimasin():
    ham_cv_metni = "CV için ayrıştırılmamış örnek metin"
    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula({"raw_cv_text": ham_cv_metni})

    assert hata.value.__context__ is None
    assert ham_cv_metni not in str(hata.value)
    assert ham_cv_metni not in str(hata.value.errors())
    assert ham_cv_metni not in hata.value.json()


def test_pydantic_include_input_false_ciktilari_inputu_disarida_tutar():
    eposta = "aday.ornek@example.test"
    with pytest.raises(ValidationError) as hata:
        CVYapisi(kisisel_bilgiler={"profesyonel_ozet": eposta})

    assert eposta not in str(hata.value)
    guvenli_errors = hata.value.errors(include_input=False)
    guvenli_json = hata.value.json(include_input=False)
    assert eposta not in str(guvenli_errors)
    assert eposta not in guvenli_json


def test_dogrudan_pydantic_hatasi_errors_ve_json_inputu_tasiyabilir():
    """Modeli doğrudan çağırmak yerleşik input içeren hatayı üretir."""
    eposta = "aday.ornek@example.test"
    with pytest.raises(ValidationError) as hata:
        IsDeneyimi(aciklama=f"İletişim: {eposta}")

    assert eposta in str(hata.value.errors())
    assert eposta in hata.value.json()


@pytest.mark.parametrize(
    "veri",
    [
        {"SENTETIK_GIZLI_ALAN": "ornek"},
        {
            "kisisel_bilgiler": {
                "SENTETIK_GIZLI_ALAN": "ornek"
            }
        },
        {
            "is_deneyimleri": [
                {"SENTETIK_GIZLI_ALAN": "ornek"}
            ]
        },
    ],
)
def test_bilinmeyen_alan_adi_hata_ciktisina_sizmaz(veri):
    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula(veri)

    ciktilar = [
        str(hata.value),
        str(hata.value.errors()),
        hata.value.json(),
    ]

    for cikti in ciktilar:
        assert "SENTETIK_GIZLI_ALAN" not in cikti
        assert "[BILINMEYEN_ALAN]" in cikti

    assert hata.value.__context__ is None


@pytest.mark.parametrize(
    "metin",
    [
        "Ad Soyad: Örnek Aday",
        "Doğum Tarihi: 01.01.2000",
        "Adres: Örnek Sokak",
        "https://linkedin.com/in/ornek-aday",
        "https://github.com/ornek-aday",
    ],
)
def test_yeni_kisisel_veri_turleri_modelde_reddedilir(metin):
    with pytest.raises(GuvenliCVDogrulamaHatasi) as hata:
        cv_yapisi_dogrula({
            "kisisel_bilgiler": {
                "profesyonel_ozet": metin
            }
        })

    for cikti in (
        str(hata.value),
        str(hata.value.errors()),
        hata.value.json(),
    ):
        assert metin not in cikti
