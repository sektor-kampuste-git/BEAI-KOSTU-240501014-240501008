"""Maskelemeden kaçtığı görülen kişisel veri biçimleri için regresyon testleri. Bütün örnekler uydurmadır."""

import re
import time

import pytest

from core.cv_analiz import CVGuvenlikHatasi, cv_onizleme_hazirla
from core.cv_model import CVYapisi
from core.kisisel_veri import (
    _IBAN_YAPILARI,
    kisisel_veri_kalmis,
    kisisel_verileri_maskele,
    ozel_nitelikli_verileri_maskele,
)


def maskele(metin):
    return cv_onizleme_hazirla(metin).maskeli_metin


@pytest.mark.parametrize(
    "metin, gizli",
    [
        ("İsim: Örnek Aday", "Örnek"),
        ("Adı: Örnek\nSoyadı: Kişi", "Kişi"),
        ("First Name: Sample", "Sample"),
        ("Tel: +49 151 23456789", "23456789"),
        ("Bana +44 20 7946 0958 numarasından ulaşın", "7946"),
        ("0049 (151) 234-567-89", "234"),
        ("Telefon: 0151 2345678", "2345678"),
        ("aday [at] ornek.test", "ornek"),
        ("aday(at)ornek(dot)test", "ornek"),
        ("DE00 0000 0000 0000 0000 00", "0000"),
        ("Doğum Tarihi 01.02.1990", "1990"),
        ("Doğum yılı: 1990", "1990"),
        ("Doğum Yeri / Yılı: Ankara 1990", "Ankara"),
        ("Doğum tarihi 1 Mart 1990", "Mart"),
        ("Örnek Mah. Deneme Cad. No: 12/3 Kadıköy", "Kadıköy"),
        ("Python | Deneme Sokak No 5, İzmir", "İzmir"),
        ("Pasaport No: U00000000", "U0000"),
        ("Medeni durum: Evli", "Evli"),
        ("Askerlik Durumu: Tamamlandı", "Tamamlandı"),
        ("Uyruk: Örnek", "Örnek"),
    ],
)
def test_kacak_bicimler_maskelenir(metin, gizli):
    # İlk satırdaki ad kuralı karışmasın diye metin bir başlığın altında verilir.
    sonuc = maskele(f"İletişim Bilgileri\nBeceriler: SQL\n{metin}")
    assert gizli not in sonuc and "MASKELENDI" in sonuc and "Beceriler: SQL" in sonuc


@pytest.mark.parametrize(
    "metin, kalan",
    [
        ("Ayşe Örnekkaya\nBackend Geliştirici", "\nBackend Geliştirici"),
        ("AYŞE NUR ÖRNEKKAYA\nVeri Analisti", "\nVeri Analisti"),
        ("Zzadı Örnekkaya | Veri Analisti", " | Veri Analisti"),  # Bilinmeyen ad, ilk satır
        ("ÖZGEÇMİŞ\nMehmet Örnekkaya\nPython", "ÖZGEÇMİŞ\n"),
        ("Beceriler\nSQL\nReferanslar\n- Mehmet Örnekkaya - Müdür", " - Müdür"),
    ],
)
def test_etiketsiz_aday_ve_referans_adi_gizlenir(metin, kalan):
    sonuc = maskele(metin)
    assert "Örnekkaya" not in sonuc and "ÖRNEKKAYA" not in sonuc
    assert "[AD_SOYAD_MASKELENDI]" in sonuc and kalan in sonuc


def test_ilk_satirdaki_ad_metnin_devaminda_da_gizlenir():
    assert maskele("Selin Örnekkaya\nPython\nSelin Örnekkaya, 2024").count("[AD_SOYAD_MASKELENDI]") == 2


@pytest.mark.parametrize(
    "metin",
    [
        "Backend Geliştirici\nPython",
        "Satış Danışmanı, 2019-2021",
        "Proje Adı: Deneme\nPython",
        "Deneme Yazılım\n01.2021 - 01.2025",
        "ISO27001 ve ISO9001 denetimi",
        "Uygulama 1.200.000 kullanıcıya ulaştı, +100000 satır kod",
        "İngilizce B2 | Almanca A1",
        "İş Deneyimi\nMehmet Deneme Holding\nMağaza sorumlusu",
        "Cadde mağazasında 1 numaralı satış",
    ],
)
def test_mesleki_bilgi_maskelenmez(metin):
    assert maskele(metin) == metin


@pytest.mark.parametrize("metin", ["Ayşe Örnekkaya\nPython", "Tel: +49 151 23456789", "Medeni durum: Evli"])
def test_maskeleme_yeniden_uygulaninca_degismez(metin):
    """Onay ekranı metni yeniden hazırlayıp karşılaştırır; ikinci geçiş metni değiştirmemelidir."""
    onizleme = cv_onizleme_hazirla(metin)
    assert cv_onizleme_hazirla(onizleme.maskeli_metin) == onizleme


def test_model_ciktisi_yeni_bicimleri_de_reddeder():
    assert kisisel_veri_kalmis("+49 151 23456789")
    with pytest.raises(ValueError):
        CVYapisi(teknik_beceriler=[{"ad": "Doğum tarihi 1990"}])


def test_ilan_metnindeki_ayrimci_sart_gorunur_kalir():
    """Özel nitelikli bilgi yalnızca CV'de gizlenir; ilandaki ayrımcı şart ayrıca elenir ve kullanıcı onu görebilir."""
    assert kisisel_verileri_maskele("Cinsiyet: Kadın") == "Cinsiyet: Kadın"


@pytest.mark.parametrize(
    "parca",
    ["mah ", "tel: ", "0 ", "no ", "A b ", "doğum yeri ", "DE12A1B2", "x [at] y", "+1 ", "Ab ", "\t", "+", "%", "a+", "._+-",
     "x@", "a at b dot ", "GT12 AB12 ", "+49 (", "cep tel ", "medeni ", "medeni durum ", "kan grubu ", "adı: a\n", "\u00a0"],
)
def test_uzun_tekrarli_metin_hizli_islenir(parca):
    basla = time.perf_counter()
    try:
        maskele((parca * 100_000)[:100_000])
    except CVGuvenlikHatasi:
        pass  # Reddedilmesi de geçerlidir; önemli olan takılmamasıdır.
    assert time.perf_counter() - basla < 5


# --- Yabancı IBAN: ülke yapısı ve uzunluğu ---


def sentetik_iban(ulke, saglamali=False):
    """Ülke yapısına uyan, yalnızca 0 ve A'dan oluşan uydurma IBAN."""
    govde = "".join({"n": "0", "a": "A", "c": "0"}[tur] * int(adet) for adet, tur in re.findall(r"(\d+)([nac])", _IBAN_YAPILARI[ulke]))
    kontrol = "00"
    if saglamali:
        kontrol = f"{98 - int(''.join(str(int(k, 36)) for k in govde + ulke + '00')) % 97:02d}"
    return ulke + kontrol + govde


def dortlu(metin, ayirici=" "):
    return ayirici.join(metin[i : i + 4] for i in range(0, len(metin), 4))


@pytest.mark.parametrize("ulke", sorted(_IBAN_YAPILARI))
def test_kayitli_her_ulkenin_ibani_maskelenir(ulke):
    iban = sentetik_iban(ulke, saglamali=True)
    for yazim in (iban, dortlu(iban), dortlu(iban, "-"), dortlu(iban, "\u00a0"), dortlu(iban).lower()):
        assert kisisel_verileri_maskele(f"Hesap {yazim}, banka") == "Hesap [IBAN_MASKELENDI], banka"


@pytest.mark.parametrize("ulke, uzunluk", [("NO", 15), ("BE", 16), ("DE", 22), ("GB", 22), ("FR", 27), ("MT", 31), ("RU", 33)])
def test_iban_uzunluklari_kayitla_aynidir(ulke, uzunluk):
    assert len(sentetik_iban(ulke)) == uzunluk


def test_saglamasi_tutmayan_iban_da_maskelenir_kisa_olanlar_etiket_ister():
    """Yazım hatalı IBAN da kişisel veridir. 16 haneye kadar olanlar yıl dizilerine benzediği için etiket aranır."""
    assert kisisel_verileri_maskele(dortlu(sentetik_iban("DE"))) == "[IBAN_MASKELENDI]"
    assert kisisel_verileri_maskele(f"IBAN: {dortlu(sentetik_iban('BE'))}") == "IBAN: [IBAN_MASKELENDI]"
    assert kisisel_verileri_maskele("BE23 2023 2024 2025") == "BE23 2023 2024 2025"


# --- Telefon ve e-posta biçimleri ---


@pytest.mark.parametrize(
    "metin",
    [
        "+49 (0)151 2345 6789", "+1 (212) 555-0100", "+994 50 000 00 00", "+49.151.23456789", "+44\u00a020\u00a07946\u00a00958",
        "Tel 0151 2345678", "Tel.: 0151 2345678", "Handy: 0151 2345678", "Phone (home): 020 7946 0958", "Cep Telefonu: 0 532 000 00 00",
    ],
)  # fmt: skip
def test_telefon_yazimlari_maskelenir(metin):
    sonuc = kisisel_verileri_maskele(metin)
    assert sonuc.endswith("[TELEFON_MASKELENDI]") and not re.search(r"\d", sonuc)


@pytest.mark.parametrize(
    "eposta",
    [
        "aday[@]ornek.test", "aday (@) ornek.test", "aday <at> ornek.test", "aday _at_ ornek.test", "aday at ornek dot test",
        "aday [et] ornek [nokta] test", "aday.soyad @ ornek.test", "ışıl.aday@ornek.test", "aday@ornek.test",
    ],
)  # fmt: skip
def test_eposta_yazimlari_cumle_sonunda_da_maskelenir(eposta):
    assert kisisel_verileri_maskele(f"Yazın: {eposta}.") == "Yazın: [EPOSTA_MASKELENDI]."


def test_etiketli_bosluklu_eposta_maskelenir():
    assert kisisel_verileri_maskele("E-posta: aday @ ornek.test") == "E-posta: [EPOSTA_MASKELENDI]"


# --- Özel nitelikli bilgi etiketleri ---


@pytest.mark.parametrize(
    "metin",
    [
        "Medeni Hali: Bekar", "MEDENİ DURUM: EVLİ", "Medeni durum - Evli", "Medeni Durum\tEvli", "Marital Status: Single",
        "ASKERLİK DURUMU: MUAF", "Askerlik - Tecilli", "Military Service: Completed", "CİNSİYET: KADIN", "Cinsiyeti: Erkek", "Gender / Sex: F",
        "Uyruğu: Örnek", "T.C. Vatandaşlığı: Örnek", "Citizenship: Sample", "Kan grubu 0 Rh (+)", "Kan Grubu: AB Rh-", "Engel durumu: Yok",
        "Dini inancı: Örnek", "Etnik köken: Örnek", "Sendika üyeliği: Örnek", "Çocuk sayısı: 2", "Sağlık durumu: Kronik örnek", "Boy / Kilo: 180 / 75",
        "Din: İslam", "Milliyet: T.C.", "Doğum Yeri: Örnekşehir",
    ],
)  # fmt: skip
def test_ozel_nitelikli_etiket_yazimlari_gizlenir(metin):
    sonuc = maskele(f"Kişisel Bilgiler\nBeceriler: SQL\n{metin}")
    son = sonuc.split("\n")[-1]
    assert son.endswith("_MASKELENDI]") and metin not in sonuc and maskele(sonuc) == sonuc


# --- Mesleki içerik korunur ---


@pytest.mark.parametrize(
    "metin",
    [
        # Ürün, mikrodenetleyici ve sürüm kodları IBAN değildir.
        "DE10 NANO FPGA Kartı", "CH32 V003 RISC mikrodenetleyici", "AT28 C256 EEPROM ve AT89 S52 kart", "FR44 4000 SERIES ürün",
        "SE16 2024 RELEASE NOTES", "IT42 2020 2021 2022 kodlu ders", "GB12 0000 GDDR6 ekran", "md12 kubernetes docker terraform ansible",
        # Sayılar, yıllar ve modeller telefon değildir.
        "+10 000 000 indirme", "+200 000 000 istek", "Mobil: 10 000 000 kullanıcı", "Mobile: 2019 2020 2021", "Phone: 1000 2000 3000 modelleri",
        "Cep: 2 500 000 kullanıcı", "IP 192.168.10.1, Python 3.12.1", "CVE-2024-12345 bulgusu",
        # Bağlaç, şirket ve teknoloji adları e-posta değildir.
        "Backend Developer @ Ornek.com", "Konuşmacı (at) node.js", "Kubernetes (at) edge. Sonra", "Docker [at] scale 2.0", "C# (at) work",
        # Proje ve alan adları özel nitelikli bilgi veya kişi adı değildir.
        "Gender: bias analizi projesi", "Dini: metin sınıflandırma", "Din: ayarlanabilir DIN 41612 konnektör", "Cinsiyet eşitliği projesi: eğitim",
        "Sağlık durumu: izleme uygulaması", "Milliyet: 2019-2021 muhabir", "Boy: 5 kişilik ekip", "Medeni hukuk dersi: 90",
        "Askerlik - Bilgi işlem, 2018", "Name: Entity Recognition", "Adı: Stok Takip Sistemi", "Projeler\nAdı: Kelebek", "Doğum yeri 2 projesi",
    ],
)  # fmt: skip
def test_mesleki_icerik_ve_proje_adlari_degismez(metin):
    assert ozel_nitelikli_verileri_maskele(kisisel_verileri_maskele(metin)) == metin


def test_kisi_adi_etiketi_proje_istisnasindan_etkilenmez():
    metin = "Projeler\nAdı: Kelebek\n\nReferanslar\nAdı: Örnek Kişi\nAd Soyad: Örnek Sistem"
    assert kisisel_verileri_maskele(metin).split("\n")[1:] == [
        "Adı: Kelebek", "", "Referanslar", "Adı: [AD_SOYAD_MASKELENDI]", "Ad Soyad: [AD_SOYAD_MASKELENDI]",
    ]  # fmt: skip


def test_birlesik_metin_ikinci_geciste_degismez():
    metin = "\n".join(
        ["Tel.: 0151 2345678 | aday (at) ornek.test", dortlu(sentetik_iban("GB")), "Medeni durum - Evli, Askerlik: Yapıldı",
         "Doğum Yeri / Yılı: Örnekşehir 1990", "Kan grubu 0 Rh (+)", "DE10 NANO, +10 000 000 indirme"]
    )  # fmt: skip
    ilk = ozel_nitelikli_verileri_maskele(kisisel_verileri_maskele(metin))
    assert ozel_nitelikli_verileri_maskele(kisisel_verileri_maskele(ilk)) == ilk and "DE10 NANO, +10 000 000" in ilk
