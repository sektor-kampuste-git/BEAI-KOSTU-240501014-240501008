from io import BytesIO

from docx import Document
import pytest

from core.cv_model import CVYapisi
from core.cv_yapilandir import cv_dosyasindan_yapilandir, cv_metininden_yapilandir


def _bellekte_pdf_olustur(metin: str) -> bytes:
    """Sentetik ve kişisel veri içermeyen tek sayfalık PDF üretir."""
    akis = ("BT\n/F1 12 Tf\n72 720 Td\n(" + metin + ") Tj\nET\n").encode("ascii")
    nesneler = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(akis)).encode("ascii") + b" >>\nstream\n"
        + akis
        + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    konumlar = [0]
    for sira, nesne in enumerate(nesneler, start=1):
        konumlar.append(len(pdf))
        pdf.extend(f"{sira} 0 obj\n".encode("ascii"))
        pdf.extend(nesne + b"\nendobj\n")

    xref_baslangici = len(pdf)
    pdf.extend(f"xref\n0 {len(konumlar)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for konum in konumlar[1:]:
        pdf.extend(f"{konum:010} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(konumlar)} /Root 1 0 R >>\n"
        f"startxref\n{xref_baslangici}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def test_turkce_basliklarla_bolumleri_modelde_yapilandirir():
    metin = """KİŞİSEL BİLGİLER
Unvan: Veri Analisti
Şehir: Örnekşehir

EĞİTİM BİLGİLERİ
Kurum: Örnek Üniversitesi
Program: Bilgisayar Mühendisliği
Başlangıç Tarihi: 2020-09-01
Bitiş Tarihi: 2024-06-15

İŞ DENEYİMİ
Kurum: Örnek Teknoloji
Pozisyon: Stajyer Geliştirici
Açıklama: Python ile sentetik veri işleme.
Başlangıç Tarihi: 2023-06-01
Bitiş Tarihi: 2023-09-01

TEKNİK BECERİLER
- Python, SQL
- pandas

PROJELER
Proje: Örnek Analiz
Açıklama: Sentetik verileri raporlar.
Teknolojiler: Python, pandas

SERTİFİKALAR
Sertifika: Örnek Python Sertifikası
Veren Kurum: Örnek Akademi
Veriliş Tarihi: 2024-05-01

YABANCI DİLLER
Dil: İngilizce
Seviye: B2
"""

    cv = cv_metininden_yapilandir(metin)

    assert isinstance(cv, CVYapisi)
    assert cv.kisisel_bilgiler.profesyonel_unvan == "Veri Analisti"
    assert cv.egitim_bilgileri[0].program == "Bilgisayar Mühendisliği"
    assert cv.is_deneyimleri[0].pozisyon == "Stajyer Geliştirici"
    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL", "pandas"]
    assert cv.projeler[0].teknolojiler == ["Python", "pandas"]
    assert cv.sertifikalar[0].ad == "Örnek Python Sertifikası"
    assert cv.yabanci_diller[0].seviye == "B2"


def test_ingilizce_baslik_yazimlarini_destekler():
    metin = """Profile
Professional Title: Data Analyst

Education History
Institution: Example University
Program: Data Science

Professional Experience
Company: Example Labs
Position: Junior Analyst

Technical Skills
- Python, SQL

Selected Projects
Project: Sample Dashboard
Technologies: Python, pandas

Certifications
Certificate: Sample Certificate
Issuer: Example Academy

Languages
English - B2
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Data Analyst"
    assert cv.egitim_bilgileri[0].kurum == "Example University"
    assert cv.is_deneyimleri[0].kurum == "Example Labs"
    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL"]
    assert cv.projeler[0].ad == "Sample Dashboard"
    assert cv.sertifikalar[0].veren_kurum == "Example Academy"
    assert cv.yabanci_diller[0].dil == "English"


def test_kisisel_veriler_maskelenip_modelden_cikarilir():
    iban = "TR" + "0" * 24
    metin = f"""Personal Details
Professional Title: Analyst
Summary: Email aday.ornek@example.test; phone 0555 000 00 00.

Projects
Project: Synthetic Example
Description: TCKN 12345678901 and IBAN {iban}.
"""

    cv = cv_metininden_yapilandir(metin)
    cikti = cv.model_dump_json()

    assert "aday.ornek@example.test" not in cikti
    assert "0555 000 00 00" not in cikti
    assert "12345678901" not in cikti
    assert iban not in cikti
    assert "[EPOSTA_MASKELENDI]" not in cikti
    aciklama = cv.projeler[0].aciklama or ""
    assert "12345678901" not in aciklama
    assert iban not in aciklama
    assert "_MASKELENDI" not in aciklama


def test_eksik_ve_taninmayan_bilgileri_bos_birakir():
    metin = """Education
awards and honors
University: This must not be treated as education.

Unknown Section
Position: This must not become work experience.
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.egitim_bilgileri == []
    assert cv.is_deneyimleri == []
    assert cv.teknik_beceriler == []
    assert cv.projeler == []


def test_bos_satirlar_ayri_is_deneyimlerini_korur():
    metin = """Work Experience
Company: Example One
Description: First synthetic role.

Company: Example Two
Position: Analyst
"""

    cv = cv_metininden_yapilandir(metin)

    assert len(cv.is_deneyimleri) == 2
    assert cv.is_deneyimleri[0].kurum == "Example One"
    assert cv.is_deneyimleri[1].kurum == "Example Two"
    assert cv.is_deneyimleri[1].pozisyon == "Analyst"


def test_ardisik_yabanci_dil_satirlari_ayri_kayit_olusturur():
    cv = cv_metininden_yapilandir("Languages\nEnglish - B2\nFrench - B1")

    assert [(dil.dil, dil.seviye) for dil in cv.yabanci_diller] == [
        ("English", "B2"),
        ("French", "B1"),
    ]


def test_birden_fazla_egitim_deneyim_ve_proje_kaydini_ayirir():
    metin = """Education
Institution: Example University A
Program: Computer Science
Institution: Example University B
Program: Data Science

Employment History
Company: Example Company A
Position: Developer
Company: Example Company B
Position: Analyst

Projects
Project: Example Project A
Description: First synthetic project.
Project: Example Project B
Description: Second synthetic project.
"""

    cv = cv_metininden_yapilandir(metin)

    assert [egitim.kurum for egitim in cv.egitim_bilgileri] == [
        "Example University A",
        "Example University B",
    ]
    assert [is_deneyimi.kurum for is_deneyimi in cv.is_deneyimleri] == [
        "Example Company A",
        "Example Company B",
    ]
    assert [proje.ad for proje in cv.projeler] == [
        "Example Project A",
        "Example Project B",
    ]


def test_tekrarlanan_bolum_basliklari_verileri_karistirmaz():
    metin = """Eğitim
Kurum: Örnek Üniversite A
Program: Bilgisayar Bilimi
Eğitim Bilgileri
Kurum: Örnek Üniversite B
Program: Veri Bilimi
"""

    cv = cv_metininden_yapilandir(metin)

    assert [egitim.kurum for egitim in cv.egitim_bilgileri] == [
        "Örnek Üniversite A",
        "Örnek Üniversite B",
    ]


@pytest.mark.parametrize(
    ("baslik", "beklenen_bolum"),
    [
        ("Akademik Geçmiş", "egitim"),
        ("Professional Experience", "deneyim"),
        ("Teknik Yetkinlikler", "beceri"),
        ("Language Skills", "dil"),
    ],
)
def test_turkce_ve_ingilizce_baslik_varyasyonlarini_esler(baslik, beklenen_bolum):
    alan_satirlari = {
        "egitim": "Kurum: Örnek Üniversite",
        "deneyim": "Company: Example Company",
        "beceri": "- Python",
        "dil": "English - B2",
    }
    cv = cv_metininden_yapilandir(f"{baslik}\n{alan_satirlari[beklenen_bolum]}")

    if beklenen_bolum == "egitim":
        assert cv.egitim_bilgileri[0].kurum == "Örnek Üniversite"
    elif beklenen_bolum == "deneyim":
        assert cv.is_deneyimleri[0].kurum == "Example Company"
    elif beklenen_bolum == "beceri":
        assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python"]
    else:
        assert cv.yabanci_diller[0].dil == "English"


def test_tarihleri_yalnizca_acik_tam_tarih_olarak_cikarir():
    metin = """Education
Institution: Example University
Start Date: 2020-09-01
End Date: 2024

Projects
Project: Date Example
Start Date: 31.12.2022
End Date: 2023-02
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.egitim_bilgileri[0].baslangic_tarihi.isoformat() == "2020-09-01"
    assert cv.egitim_bilgileri[0].bitis_tarihi is None
    assert cv.projeler[0].baslangic_tarihi.isoformat() == "2022-12-31"
    assert cv.projeler[0].bitis_tarihi is None


@pytest.mark.parametrize("tarih", ["03/04/2020", "03.04.2020", "03-04-2020"])
def test_iki_yonde_yorumlanabilen_tarihleri_atlar(tarih):
    cv = cv_metininden_yapilandir(
        f"Projects\nProject: Date Example\nStart Date: {tarih}"
    )

    assert cv.projeler[0].baslangic_tarihi is None


@pytest.mark.parametrize(
    ("tarih", "beklenen"),
    [("2020-04-03", "2020-04-03"), ("31.12.2020", "2020-12-31"), ("31/12/2020", "2020-12-31")],
)
def test_acik_tarih_bicimlerini_korumaya_devam_eder(tarih, beklenen):
    cv = cv_metininden_yapilandir(
        f"Projects\nProject: Date Example\nStart Date: {tarih}"
    )

    assert cv.projeler[0].baslangic_tarihi.isoformat() == beklenen


def test_gecersiz_ve_adresi_andiran_tarih_konumlarini_atlar():
    metin = """Personal Details
City: Main Street Apt

Education
Institution: Example University
Start Date: 31.02.2022
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.konum_sehir is None
    assert cv.egitim_bilgileri[0].baslangic_tarihi is None


def test_bos_metin_bos_cv_modeli_doner():
    cv = cv_metininden_yapilandir("  \n ")
    assert cv == CVYapisi()


def test_bos_olmayan_ama_taninmayan_metin_bos_cv_modeli_doner():
    cv = cv_metininden_yapilandir("Bu metinde bilinen bir CV bölümü bulunmuyor.")
    assert cv == CVYapisi()


def test_docx_metinini_cikarip_yapilandirir():
    belge = Document()
    belge.add_paragraph("Technical Skills")
    belge.add_paragraph("- Python, SQL")
    icerik = BytesIO()
    belge.save(icerik)

    cv = cv_dosyasindan_yapilandir("synthetic.docx", icerik.getvalue())

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL"]


def test_pdf_metinini_cikarip_cv_yapilandirir():
    pdf = _bellekte_pdf_olustur("Technical Skills\n- Python, SQL")

    cv = cv_dosyasindan_yapilandir("synthetic.pdf", pdf)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL"]


@pytest.mark.parametrize(
    ("dosya_adi", "icerik", "hata"),
    [
        ("empty.pdf", b"", "Dosya boş"),
        ("broken.pdf", b"%PDF-1.4 invalid", "PDF dosyası bozuk veya okunamıyor"),
        ("unsupported.txt", b"synthetic content", "Desteklenmeyen dosya türü"),
    ],
)
def test_dosya_hatalarinda_anlasilir_mesaj_verir(dosya_adi, icerik, hata):
    with pytest.raises(ValueError, match=hata):
        cv_dosyasindan_yapilandir(dosya_adi, icerik)


# --- Y3: Kontrollü kişisel veri maskeleme -----------------------------------
# Tüm adlar ve adresler sentetiktir.

from core.cv_yapilandir import (  # noqa: E402
    _aday_adlarini_bul,
    _hassas_ozellikleri_maskele,
    _tam_adi_maskele,
)

_SENTETIK_AD = ("Ayşe", "Yılmaz")


def test_y3_acik_ad_etiketinden_aday_adi_bulunur():
    metin = "Ad Soyad: Ayşe Yılmaz\nFull Name: Deniz Nur Kaya\nAdı Soyadı: Can Ak"
    assert _aday_adlarini_bul(metin) == [
        ("Ayşe", "Yılmaz"),
        ("Deniz", "Nur", "Kaya"),
        ("Can", "Ak"),
    ]


def test_y3_etiketsiz_ilk_satir_ve_tek_kelime_ad_sayilmaz():
    metin = "Ayşe Yılmaz\nKişisel Bilgiler\nİsim: Ayşe"
    assert _aday_adlarini_bul(metin) == []


def test_y3_proje_bolumundeki_name_etiketi_kisi_adi_sayilmaz():
    metin = "Projects\nName: Sample Dashboard\nProject: Other"
    assert _aday_adlarini_bul(metin) == []


def test_y3_tam_ad_ters_sira_ve_tum_tekrarlar_maskelenir():
    metin = "Ayşe Yılmaz raporu yazdı. YILMAZ AYŞE onayladı. ayşe   yılmaz sundu."
    sonuc = _tam_adi_maskele(metin, [_SENTETIK_AD])
    assert sonuc == (
        "[AD_MASKELENDI] raporu yazdı. [AD_MASKELENDI] onayladı. "
        "[AD_MASKELENDI] sundu."
    )


def test_y3_tam_ad_maskelenirken_turkce_ek_korunur():
    sonuc = _tam_adi_maskele("Ayşe Yılmaz'ın projesi", [_SENTETIK_AD])
    assert sonuc == "[AD_MASKELENDI]'ın projesi"


def test_y3_tek_basina_ad_soyad_kurum_ve_teknik_terimler_korunur():
    metin = "Ayşe katıldı; Yılmaz Lojistik için Python ve SQL kullanıldı."
    assert _tam_adi_maskele(metin, [_SENTETIK_AD]) == metin


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("1995 doğumlu", "[DOGUM_MASKELENDI]"),
        ("1995'te doğdum", "[DOGUM_MASKELENDI]"),
        ("Doğum tarihi: 01.01.1995", "[DOGUM_MASKELENDI]"),
        ("doğum yılı 1995", "[DOGUM_MASKELENDI]"),
        ("29 yaşında", "[YAS_MASKELENDI]"),
        ("29 years old", "[YAS_MASKELENDI]"),
        ("evli", "[MEDENI_MASKELENDI]"),
        ("Married", "[MEDENI_MASKELENDI]"),
        ("Atatürk Cd. No 12", "[ADRES_MASKELENDI]"),
        # Karar güncellemesi: virgülden sonra cümleyi kapatan ilçe adresin devamıdır.
        ("Moda Mah. Bahariye Cd. No 5 Daire 3, Kadıköy", "[ADRES_MASKELENDI]"),
    ],
)
def test_y3_hassas_ozellikler_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    "metin",
    [
        "3 yaş grubu çocuklara eğitim",
        "single sign-on entegrasyonu",
        "Sokak hayvanları projesi",
        "Sprint No: 5",
        "Mahalle verisi analizi",
        "CAD 2 yıl deneyim",
        "Evliya Çelebi notları",
        "Python ve SQL",
    ],
)
def test_y3_hassas_ozellik_kurallari_yanlis_pozitif_uretmez(metin):
    assert _hassas_ozellikleri_maskele(metin) == metin


def test_y3_yapilandirmada_ad_ve_hassas_ozellikler_cv_alanlarina_gecmez():
    metin = """Ad Soyad: Ayşe Yılmaz

Kişisel Bilgiler
Unvan: Veri Analisti
Profesyonel Özet: Ayşe Yılmaz, 1995 doğumlu, 29 yaşında, evli. Ayşe Yılmaz'ın hedefi analiz.

Projeler
Proje: Şube Raporu
Açıklama: Yılmaz Lojistik için Python ve SQL ile rapor; Atatürk Cd. No 12 şubesi.
"""

    cv = cv_metininden_yapilandir(metin)
    cikti = cv.model_dump_json()

    for hassas in ("Ayşe", "1995", "29 yaşında", "evli", "Atatürk Cd", "No 12"):
        assert hassas not in cikti
    assert "_MASKELENDI" not in cikti
    assert cv.kisisel_bilgiler.profesyonel_unvan == "Veri Analisti"
    aciklama = cv.projeler[0].aciklama
    assert "Yılmaz Lojistik" in aciklama
    assert "Python" in aciklama and "SQL" in aciklama


def test_y3_bilinen_sinir_baska_kisilerin_adlari_maskelenmez():
    """Bilinen sınır: kurallar adayın dışındaki kişi adlarını tespit edemez."""
    metin = """Ad Soyad: Ayşe Yılmaz

Projeler
Proje: Ekip Çalışması
Açıklama: Yöneticim Mehmet Demir ile çalıştım.
"""

    cv = cv_metininden_yapilandir(metin)

    # Bu davranış bir güvence değil, belgelenmiş bir eksikliktir (README "Sınırlar").
    assert "Mehmet Demir" in cv.projeler[0].aciklama


# --- Y3: Adres başlangıcı/bitişi (sentetik adresler) ------------------------


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Cümle başındaki ve sık kullanılan kelimeler adrese dahil edilmez.
        ("Ben Moda Cd. 12/3 adresinde yaşıyorum.", "Ben [ADRES_MASKELENDI] adresinde yaşıyorum."),
        ("Bu Moda Cd. No 5 adresi.", "Bu [ADRES_MASKELENDI] adresi."),
        ("Adres: Atatürk Cd. No 12", "Adres: [ADRES_MASKELENDI]"),
        # Ek almış yer adı sokak adı sayılmaz.
        ("Kadıköy'de Moda Cd. No 5'te oturuyorum.", "Kadıköy'de [ADRES_MASKELENDI] oturuyorum."),
    ],
)
def test_y3_adres_soldaki_adres_disi_kelimeyi_korur(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    "metin",
    [
        "Mustafa Kemal Cd. No 3",
        "Kazım Karabekir Paşa Cd. No 3 Daire 2",
    ],
)
def test_y3_cok_kelimeli_sokak_adi_tam_maskelenir(metin):
    sonuc = _hassas_ozellikleri_maskele(metin)
    assert sonuc == "[ADRES_MASKELENDI]"
    for kelime in metin.split():
        assert kelime not in sonuc


@pytest.mark.parametrize(
    "metin",
    [
        "Cumhuriyet Mah. 1234 Sk. No: 5",
        "Moda Mah. Bahariye Cd. No 5",
    ],
)
def test_y3_adres_zinciri_tek_parca_maskelenir(metin):
    assert _hassas_ozellikleri_maskele(metin) == "[ADRES_MASKELENDI]"


def test_y3_virgulle_ayrilan_iki_adres_ayri_maskelenir():
    sonuc = _hassas_ozellikleri_maskele("Moda Cd. No 5, Bahariye Sk. No 3")
    assert sonuc == "[ADRES_MASKELENDI], [ADRES_MASKELENDI]"


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("Atatürk Cd. No 12/3 Kat 2 34710 Kadıköy, tel", "[ADRES_MASKELENDI], tel"),
        ("Bağdat Caddesi No:45 Kadıköy/İstanbul", "[ADRES_MASKELENDI]"),
        ("Bağdat Caddesi No:45 34728 Kadıköy İstanbul", "[ADRES_MASKELENDI]"),
    ],
)
def test_y3_adres_blogundaki_posta_kodu_ve_ilce_il_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Virgülden sonra ilçe adı bir cümlenin parçasıysa ("… ilçesinde") korunur.
        ("Moda Mah. Bahariye Cd. No 5 Daire 3, Kadıköy ilçesinde",
         "[ADRES_MASKELENDI], Kadıköy ilçesinde"),
        # Virgül olmadan, posta kodu veya ilçe/il biçimi yoksa cümledeki ilçe korunur.
        ("Atatürk Cd. No 12 Kadıköy ilçesinde", "[ADRES_MASKELENDI] Kadıköy ilçesinde"),
    ],
)
def test_y3_adresten_sonra_cumle_icinde_gecen_ilce_korunur(metin, beklenen):
    """Adresten sonra gelen ilçe, adresin parçası değil cümlenin parçasıysa korunur.

    Önceki "virgülden sonraki ilçe her zaman korunur" kuralı kaldırıldı; virgülden
    sonra yalnızca yer adı geliyorsa artık adresin devamı sayılır. Bağımsız
    virgül sonrası bilgi için ayrıca bkz.
    test_y3_adresten_bagimsiz_virgul_sonrasi_korunur ve
    test_y3_birden_fazla_adres_ve_noktali_virgul_araliklari_karistirmaz.
    """
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    "metin",
    [
        "Kadıköy ilçesinde 3 yıl çalıştım.",
        "İstanbul/Ankara ofisleri",
    ],
)
def test_y3_adres_terimi_olmadan_sehir_ve_ilce_korunur(metin):
    assert _hassas_ozellikleri_maskele(metin) == metin


# --- Y3: Virgülden sonraki adres devamı (sentetik) --------------------------


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Sokak terimi olmadan da No + Daire/Kat birlikteyse açık adrestir.
        ("No 5 Daire 3, Kadıköy", "[ADRES_MASKELENDI]"),
        ("No 12/3 Kat 2 34710 Kadıköy, tel: [TELEFON_MASKELENDI]",
         "[ADRES_MASKELENDI], tel: [TELEFON_MASKELENDI]"),
        # Virgülden sonra cümleyi kapatan tek yer adı adresin devamıdır.
        ("Atatürk Cd. No 12, Kadıköy", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12, Kadıköy.", "[ADRES_MASKELENDI]."),
        ("Atatürk Cd. No 12, Kadıköy, İstanbul", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12, Kadıköy/İstanbul", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12, 34710 Kadıköy", "[ADRES_MASKELENDI]"),
    ],
)
def test_y3_virgul_sonrasi_adres_devami_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    "metin",
    [
        "Kadıköy ilçesinde 3 yıl çalıştım.",
        "İstanbul ve Ankara ofisleri",
        "Sprint No: 5, Kadıköy projesi",
        "Sprint No: 5, Kadıköy",
        "Toplantı No 3, Ankara",
    ],
)
def test_y3_adres_olmayan_virgul_sonrasi_yer_adi_korunur(metin):
    assert _hassas_ozellikleri_maskele(metin) == metin


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Virgülden sonraki kısım yalnızca yer adı değilse adresin devamı sayılmaz.
        ("Atatürk Cd. No 12, Kadıköy projesinde çalıştım.",
         "[ADRES_MASKELENDI], Kadıköy projesinde çalıştım."),
        ("Atatürk Cd. No 12, tel: [TELEFON_MASKELENDI]",
         "[ADRES_MASKELENDI], tel: [TELEFON_MASKELENDI]"),
        ("Atatürk Cd. No 12, Ben oradayım.", "[ADRES_MASKELENDI], Ben oradayım."),
    ],
)
def test_y3_adresten_bagimsiz_virgul_sonrasi_korunur(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("Moda Cd. No 5, Kadıköy, Bahariye Sk. No 3",
         "[ADRES_MASKELENDI], [ADRES_MASKELENDI]"),
        ("Moda Cd. No 5; Kadıköy", "[ADRES_MASKELENDI]; Kadıköy"),
    ],
)
def test_y3_birden_fazla_adres_ve_noktali_virgul_araliklari_karistirmaz(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


# --- Y3: Yalnız gösterge adresleri için ek doğrulama (sentetik) -------------


@pytest.mark.parametrize(
    "metin",
    [
        "No 12, Mehmet.",
        # "Toplantı No" gibi bir kelimeden sonra gelen gösterge adres sayılmaz.
        "Toplantı No 3 Kat 2",
        "Toplantı No 3 Kat 2, Ankara",
        # Satır başında olsa da No + Kat tek başına yeterli kanıt değildir.
        "No 3 Kat 2",
        "Sprint No 3 Daire planı",
    ],
)
def test_y3_yeterince_dogrulanmayan_gosterge_dizisi_korunur(metin):
    assert _hassas_ozellikleri_maskele(metin) == metin


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("No 5 Daire 3, Kadıköy", "[ADRES_MASKELENDI]"),
        ("No 12/3 Kat 2 34710 Kadıköy, tel", "[ADRES_MASKELENDI], tel"),
        ("Atatürk Cd. No 12, Kadıköy", "[ADRES_MASKELENDI]"),
        ("Adres: No 5 Daire 3", "Adres: [ADRES_MASKELENDI]"),
        ("No 3 Kat 2, Kadıköy/İstanbul", "[ADRES_MASKELENDI]"),
    ],
)
def test_y3_dogrulanmis_gosterge_adresi_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


# --- Y3: Virgül sonrası yer adı doğrulaması (il/ilçe listesi) ---------------


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("Atatürk Cd. No 12, Kadıköy.", "[ADRES_MASKELENDI]."),
        ("Atatürk Cd. No 12, Mamak", "[ADRES_MASKELENDI]"),
        # Büyük harf, ASCII yazım ve İ/ı farkı mevcut normalizasyonla eşlenir.
        ("Atatürk Cd. No 12, IĞDIR", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12, Kadikoy", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12, Istanbul", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12, Gölbaşı, Ankara", "[ADRES_MASKELENDI]"),
        ("No 5 Daire 3, Karşıyaka/İzmir", "[ADRES_MASKELENDI]"),
    ],
)
def test_y3_virgul_sonrasi_dogrulanmis_il_ilce_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("Atatürk Cd. No 12, Mehmet.", "[ADRES_MASKELENDI], Mehmet."),
        ("Atatürk Cd. No 12, Ayşe", "[ADRES_MASKELENDI], Ayşe"),
        ("Atatürk Cd. No 12, Teknopark", "[ADRES_MASKELENDI], Teknopark"),
        # İlçe/İl biçiminde her iki parça da listede olmalı.
        ("Atatürk Cd. No 12, Narnia/Atlantis", "[ADRES_MASKELENDI], Narnia/Atlantis"),
        ("Atatürk Cd. No 12, Kadıköy/Atlantis", "[ADRES_MASKELENDI], Kadıköy/Atlantis"),
        # İkinci parça yer adı değilse yalnızca doğrulanan ilk parça eklenir.
        ("Atatürk Cd. No 12, Kadıköy, Mehmet", "[ADRES_MASKELENDI], Mehmet"),
        # Doğrulanmış yer adı olmadan gösterge dizisi yeterli kanıt değildir.
        ("No 3 Kat 2, Mehmet", "No 3 Kat 2, Mehmet"),
    ],
)
def test_y3_virgul_sonrasi_dogrulanmamis_ad_korunur(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    "metin",
    [
        "Kadıköy, İstanbul ofisinde çalıştım.",
        "Ankara, İzmir ve Bursa şubeleri",
        "Kadıköy'de toplantı yaptık.",
    ],
)
def test_y3_adres_disindaki_il_ilce_kullanimi_korunur(metin):
    assert _hassas_ozellikleri_maskele(metin) == metin


def test_y3_il_ilce_listesi_kaynakla_tutarli():
    from core.cv_yapilandir import _IL_ILCE

    assert len(_IL_ILCE) == 81
    assert sum(len(ilceler) for ilceler in _IL_ILCE.values()) == 922
    assert "MAMAK" in _IL_ILCE["ANKARA"]
    assert "MERKEZ" not in {ilce for ilceler in _IL_ILCE.values() for ilce in ilceler}


# --- Y3: Türkçe karakterleri koruyan yer adı eşleştirmesi ------------------


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("Atatürk Cd. No 12, Çan.", "[ADRES_MASKELENDI]."),
        ("Atatürk Cd. No 12, ÇAN.", "[ADRES_MASKELENDI]."),
        ("Atatürk Cd. No 12, Kadıköy.", "[ADRES_MASKELENDI]."),
        # Kontrollü ASCII takma adı: Kadıköy -> Kadikoy.
        ("Atatürk Cd. No 12, Kadikoy.", "[ADRES_MASKELENDI]."),
        # Büyük "I" ASCII yazımda hem I hem İ olabilir.
        ("Atatürk Cd. No 12, AYDIN.", "[ADRES_MASKELENDI]."),
    ],
)
def test_y3_turkce_karakter_koruyan_yer_adi_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # "Can" ile "Çan" farklı kelimelerdir.
        ("Atatürk Cd. No 12, Can.", "[ADRES_MASKELENDI], Can."),
        ("Atatürk Cd. No 12, Mehmet.", "[ADRES_MASKELENDI], Mehmet."),
        # Tek Türkçe harf farkı olan adlar için ASCII takma adı yoktur (Çay, Aydın).
        ("Atatürk Cd. No 12, Cay.", "[ADRES_MASKELENDI], Cay."),
        ("Atatürk Cd. No 12, Aydin.", "[ADRES_MASKELENDI], Aydin."),
    ],
)
def test_y3_farkli_kelimeler_yer_adina_donusturulmez(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


def test_y3_ascii_takma_adlari_kontrollu_ve_tekil():
    from core.cv_yapilandir import _YER_ADLARI_TR, _YER_ASCII_TAKMA

    assert "çan" in _YER_ADLARI_TR and "can" not in _YER_ADLARI_TR
    assert "can" not in _YER_ASCII_TAKMA
    assert _YER_ASCII_TAKMA["kadikoy"] == "kadıköy"
    # Takma ad hiçbir gerçek yer adıyla aynı olamaz.
    assert not set(_YER_ASCII_TAKMA) & _YER_ADLARI_TR


# --- Y3: Virgülsüz posta kodu ve İlçe/İl doğrulaması ------------------------


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("No 12 17400 Çan", "[ADRES_MASKELENDI]"),
        ("No 12 Çan/Çanakkale", "[ADRES_MASKELENDI]"),
        ("No 12 34710 Kadıköy", "[ADRES_MASKELENDI]"),
        # Kontrollü ASCII takma adı: Kadıköy -> Kadikoy.
        ("No 12 34710 Kadikoy", "[ADRES_MASKELENDI]"),
        # Sokak terimli adreslerde aynı yol.
        ("Atatürk Cd. No 12 17400 Çan", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12 Çan/Çanakkale", "[ADRES_MASKELENDI]"),
        ("Atatürk Cd. No 12 34710 Kadikoy", "[ADRES_MASKELENDI]"),
    ],
)
def test_y3_virgulsuz_dogrulanmis_yer_adi_maskelenir(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Doğrulanmış yer adı yoksa tek "No" göstergesi adres kanıtı değildir.
        ("No 12 17400 Can", "No 12 17400 Can"),
        ("No 12 Can/Çanakkale", "No 12 Can/Çanakkale"),
        # Sokak terimli adreste numara/posta kodu maskelenir, Can korunur.
        ("Atatürk Cd. No 12 17400 Can", "[ADRES_MASKELENDI] Can"),
        ("Atatürk Cd. No 12 Can/Çanakkale", "[ADRES_MASKELENDI] Can/Çanakkale"),
        ("Atatürk Cd. No 12 Narnia/Atlantis", "[ADRES_MASKELENDI] Narnia/Atlantis"),
        # Parça başında olmayan tek gösterge adres sayılmaz.
        ("Sprint No 12 34710 Kadıköy", "Sprint No 12 34710 Kadıköy"),
    ],
)
def test_y3_virgulsuz_dogrulanmamis_yer_adi_korunur(metin, beklenen):
    assert _hassas_ozellikleri_maskele(metin) == beklenen


# --- Y1: Maskeleme etiketleri bölüm ayrıştırmayı bozmamalı (sentetik) -------


def test_y1_iletisim_satirlari_kisisel_bolumu_kapatmaz():
    metin = """Kişisel Bilgiler
Ad Soyad: Ayşe Yılmaz
Telefon: 0555 000 00 00
E-posta: aday.ornek@example.test
Unvan: Veri Analisti
Şehir: İzmir
"""

    cv = cv_metininden_yapilandir(metin)
    cikti = cv.model_dump_json()

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Veri Analisti"
    assert cv.kisisel_bilgiler.konum_sehir == "İzmir"
    for hassas in ("Ayşe", "0555", "aday.ornek", "_MASKELENDI"):
        assert hassas not in cikti


def test_y1_degeri_alt_satirda_olan_iletisim_etiketi_bolumu_kapatmaz():
    metin = """Kişisel Bilgiler
Unvan: Analist
Telefon:
0555 000 00 00
Şehir: İzmir
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.konum_sehir == "İzmir"
    assert "0555" not in cv.model_dump_json()


def test_y1_kayit_icindeki_maskeli_satir_kaydi_bolmez():
    metin = """Work Experience
Company: Example A
E-posta: aday.ornek@example.test
Position: Developer
"""

    cv = cv_metininden_yapilandir(metin)

    assert len(cv.is_deneyimleri) == 1
    assert cv.is_deneyimleri[0].kurum == "Example A"
    assert cv.is_deneyimleri[0].pozisyon == "Developer"


def test_y1_yalnizca_maske_etiketinden_olusan_satir_bolumu_kapatmaz():
    metin = "Technical Skills\n- Python\n0555 000 00 00\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL"]


def test_y1_yalnizca_maskeli_veriden_olusan_deger_alana_yazilmaz():
    metin = "Projects\nProject: Örnek\nDescription: 0555 000 00 00"

    cv = cv_metininden_yapilandir(metin)

    assert cv.projeler[0].ad == "Örnek"
    assert cv.projeler[0].aciklama is None
    assert "_MASKELENDI" not in cv.model_dump_json()


# --- Y2: Değeri olan bilinmeyen etiketler bölümü kapatmamalı ----------------


def test_y2_bilinmeyen_etiket_is_deneyimi_kaydini_kesmez():
    metin = """Work Experience
Company: Example A
Location: İstanbul
Position: Developer
Description: API geliştirme
"""

    cv = cv_metininden_yapilandir(metin)

    assert len(cv.is_deneyimleri) == 1
    kayit = cv.is_deneyimleri[0]
    assert (kayit.kurum, kayit.pozisyon, kayit.aciklama) == (
        "Example A",
        "Developer",
        "API geliştirme",
    )


@pytest.mark.parametrize(
    ("metin", "alan", "beklenen"),
    [
        ("Kişisel Bilgiler\nUnvan: Analist\nLinkedIn: linkedin.example/aday\nŞehir: İzmir",
         "konum_sehir", "İzmir"),
        ("Education\nInstitution: Example University\nGPA: 3.5\nProgram: Data Science",
         "program", "Data Science"),
    ],
)
def test_y2_bilinmeyen_etiketten_sonraki_alanlar_okunur(metin, alan, beklenen):
    cv = cv_metininden_yapilandir(metin)
    if alan == "konum_sehir":
        assert cv.kisisel_bilgiler.konum_sehir == beklenen
    else:
        assert cv.egitim_bilgileri[0].program == beklenen


def test_y2_degerli_bilinmeyen_etiket_beceri_bolumunu_kapatir():
    metin = "Technical Skills\n- Python\nÖdüller: En iyi proje, Hackathon\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    beceriler = [beceri.ad for beceri in cv.teknik_beceriler]
    assert beceriler == ["Python"]
    assert "Hackathon" not in beceriler
    assert "SQL" not in beceriler


def test_y2_degeri_bos_bilinmeyen_etiket_bolumu_kapatir():
    metin = "Technical Skills\n- Python\nÖdüller:\n- En iyi proje"

    cv = cv_metininden_yapilandir(metin)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python"]


def test_y1_maskeleme_sonrasi_yalnizca_noktalama_kalan_deger_alana_yazilmaz():
    metin = """Ad Soyad: Ayşe Yılmaz

Kişisel Bilgiler
Unvan: Analist
Profesyonel Özet: Ayşe Yılmaz, 1995 doğumlu, evli.
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.profesyonel_ozet is None


def test_y2a_odul_satirindan_sonraki_maddeler_beceri_sayilmaz():
    metin = "Teknik Beceriler\n- Python\nÖdüller: En iyi proje\n- Hackathon birinciliği\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python"]


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Y2 öncesi davranış: madde işaretsiz alt başlık beceri bölümünü kapatır.
        ("Teknik Beceriler\n- Python\nFrameworks: Django, React\n- SQL", ["Python"]),
        # Y2 öncesi davranış: madde işaretli alt başlık virgülden bölünerek okunur.
        (
            "Teknik Beceriler\n- Python\n- Frameworks: Django, React",
            ["Python", "Frameworks: Django", "React"],
        ),
    ],
)
def test_y2a_beceri_alt_basligi_onceki_davranisi_korur(metin, beklenen):
    cv = cv_metininden_yapilandir(metin)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == beklenen


def test_y2a_beceri_etiketi_beceri_bolumunu_kapatmaz():
    metin = "Teknik Beceriler\n- Python\nSkills: SQL, Docker"

    cv = cv_metininden_yapilandir(metin)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL", "Docker"]


def test_y2a_iletisim_etiketi_beceri_bolumunu_kapatmaz():
    metin = "Teknik Beceriler\n- Python\nE-posta: aday.ornek@example.test\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert [beceri.ad for beceri in cv.teknik_beceriler] == ["Python", "SQL"]


def test_y2a_diger_bolumlerde_degerli_bilinmeyen_etiket_kaydi_kapatmaz():
    metin = """Kişisel Bilgiler
Location: İstanbul
Unvan: Analist

Eğitim
Okul: KOSTÜ
GPA: 3.45
Bölüm: Bilgisayar Mühendisliği

İş Deneyimi
Şirket: Örnek A.Ş.
LinkedIn: linkedin.com/company/ornek
Pozisyon: Stajyer

Projeler
Proje: BEAI
Durum: Tamamlandı
Açıklama: CV asistanı
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert [(e.kurum, e.program) for e in cv.egitim_bilgileri] == [
        ("KOSTÜ", "Bilgisayar Mühendisliği")
    ]
    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Örnek A.Ş.", "Stajyer")]
    assert [(p.ad, p.aciklama) for p in cv.projeler] == [("BEAI", "CV asistanı")]


from datetime import date  # noqa: E402


# Y4: Kayıt bazında doğrulama. Tarih kuralını bozan bir kayıt (bitiş < başlangıç
# veya yıl 1900-2100 dışında) bütün CV'yi düşürmez; o kaydın tarihleri çıkarılır,
# kalan açık bilgileri korunur. Tarih dışındaki doğrulama hataları yutulmaz.
_Y4_UC_DENEYIM = """İş Deneyimi
Şirket: Alfa
Pozisyon: Stajyer
Başlangıç Tarihi: 2018-06-01
Bitiş Tarihi: 2018-09-01

Şirket: Beta
Pozisyon: Geliştirici
Başlangıç Tarihi: 2021-05-01
Bitiş Tarihi: 2019-01-01

Şirket: Gama
Pozisyon: Analist
Başlangıç Tarihi: 2022-01-15
Bitiş Tarihi: 2023-02-15
"""


def test_y4_tek_hatali_tarih_cv_yi_dusurmez():
    cv = cv_metininden_yapilandir(_Y4_UC_DENEYIM)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [
        ("Alfa", "Stajyer"),
        ("Beta", "Geliştirici"),
        ("Gama", "Analist"),
    ]
    hatali = cv.is_deneyimleri[1]
    # Hangi tarihin yanlış olduğu bilinemez; ikisi de çıkarılır, tarih uydurulmaz.
    assert hatali.baslangic_tarihi is None
    assert hatali.bitis_tarihi is None


def test_y4_hatali_kayittan_onceki_kayit_korunur():
    cv = cv_metininden_yapilandir(_Y4_UC_DENEYIM)

    onceki = cv.is_deneyimleri[0]
    assert (onceki.kurum, onceki.pozisyon) == ("Alfa", "Stajyer")
    assert onceki.baslangic_tarihi == date(2018, 6, 1)
    assert onceki.bitis_tarihi == date(2018, 9, 1)


def test_y4_hatali_kayittan_sonraki_kayit_korunur():
    cv = cv_metininden_yapilandir(_Y4_UC_DENEYIM)

    sonraki = cv.is_deneyimleri[2]
    assert (sonraki.kurum, sonraki.pozisyon) == ("Gama", "Analist")
    assert sonraki.baslangic_tarihi == date(2022, 1, 15)
    assert sonraki.bitis_tarihi == date(2023, 2, 15)


def test_y4_birden_fazla_hatali_kayit_farkli_bolumlerde():
    metin = """Eğitim
Okul: Eski Okul
Başlangıç Tarihi: 1850-09-15

Okul: KOSTÜ
Bölüm: Bilgisayar Mühendisliği
Başlangıç Tarihi: 2020-09-15
Bitiş Tarihi: 2024-06-15

Projeler
Proje: Gelecek
Başlangıç Tarihi: 2200-01-01

Proje: BEAI
Açıklama: CV asistanı

Sertifikalar
Sertifika: AWS
Veren Kurum: Amazon
Veriliş Tarihi: 2023-05-20
Geçerlilik Tarihi: 2022-05-20
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(e.kurum, e.baslangic_tarihi) for e in cv.egitim_bilgileri] == [
        ("Eski Okul", None),
        ("KOSTÜ", date(2020, 9, 15)),
    ]
    assert cv.egitim_bilgileri[1].bitis_tarihi == date(2024, 6, 15)
    assert [(p.ad, p.baslangic_tarihi) for p in cv.projeler] == [
        ("Gelecek", None),
        ("BEAI", None),
    ]
    assert cv.projeler[1].aciklama == "CV asistanı"
    sertifika = cv.sertifikalar[0]
    assert (sertifika.ad, sertifika.veren_kurum) == ("AWS", "Amazon")
    assert sertifika.verilis_tarihi is None
    assert sertifika.gecerlilik_tarihi is None


def test_y4_butun_kayitlar_hatali_oldugunda_cv_kaybolmaz():
    metin = """İş Deneyimi
Şirket: Alfa
Başlangıç Tarihi: 2021-05-01
Bitiş Tarihi: 2019-01-01

Şirket: Beta
Başlangıç Tarihi: 2300-01-01

Teknik Beceriler
- Python
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.baslangic_tarihi, d.bitis_tarihi) for d in cv.is_deneyimleri] == [
        ("Alfa", None, None),
        ("Beta", None, None),
    ]
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_y4_yalnizca_hatali_tarihten_olusan_kayit_eklenmez():
    metin = """Projeler
Başlangıç Tarihi: 2200-01-01

Proje: BEAI
"""

    cv = cv_metininden_yapilandir(metin)

    # Tarihleri çıkarılınca boş kalan kayıt, içi boş bir kayıt olarak eklenmez.
    assert [p.ad for p in cv.projeler] == ["BEAI"]


def test_y4_tarih_alani_olmayan_kayitlar_degismez():
    metin = """İş Deneyimi
Şirket: Alfa
Pozisyon: Stajyer

Şirket: Beta
Pozisyon: Geliştirici
Açıklama: API geliştirme

Projeler
Proje: BEAI
Teknolojiler: Python, Streamlit
"""

    cv = cv_metininden_yapilandir(metin)

    assert [d.model_dump(exclude_defaults=True) for d in cv.is_deneyimleri] == [
        {"kurum": "Alfa", "pozisyon": "Stajyer"},
        {"kurum": "Beta", "pozisyon": "Geliştirici", "aciklama": "API geliştirme"},
    ]
    assert [p.model_dump(exclude_defaults=True) for p in cv.projeler] == [
        {"ad": "BEAI", "teknolojiler": ["Python", "Streamlit"]}
    ]


@pytest.mark.parametrize(
    ("yazim", "beklenen"),
    [
        ("2020-01-15", date(2020, 1, 15)),
        ("15.01.2020", date(2020, 1, 15)),
        ("15/01/2020", date(2020, 1, 15)),
        ("15-01-2020", date(2020, 1, 15)),
        ("05.06.2020", None),  # gün/ay belirsiz: tahmin edilmez
        ("2020", None),
        ("Ocak 2020", None),
        ("31.02.2020", None),
    ],
)
def test_y4_mevcut_tarih_bicimi_davranisi_degismez(yazim, beklenen):
    metin = f"İş Deneyimi\nŞirket: Alfa\nBaşlangıç Tarihi: {yazim}"

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.baslangic_tarihi) for d in cv.is_deneyimleri] == [("Alfa", beklenen)]


def test_y4_tarih_disindaki_dogrulama_hatasi_yutulmaz(monkeypatch):
    from core import cv_yapilandir as modul
    from core.cv_model import GuvenliCVDogrulamaHatasi

    # Maskeleme devre dışı kalırsa ham telefon kayda ulaşır; son doğrulama bunu
    # yine reddetmeli, Y4 bu hatayı tarih hatası gibi yutup kaydı atlamamalı.
    monkeypatch.setattr(modul, "kisisel_verileri_maskele", lambda metin: metin)
    metin = """İş Deneyimi
Şirket: Alfa
Açıklama: Ulaşım 0555 111 22 33
Başlangıç Tarihi: 2021-05-01
Bitiş Tarihi: 2019-01-01
"""

    with pytest.raises(GuvenliCVDogrulamaHatasi):
        cv_metininden_yapilandir(metin)


def test_y4_onceki_asama_davranislari_hatali_tarihle_birlikte_korunur():
    metin = """Ad Soyad: Ayşe Yılmaz
Telefon:
0555 111 22 33

Kişisel Bilgiler
E-posta: ayse.ornek@example.test
Location: İstanbul
Unvan: Analist
Profesyonel Özet: Ayşe Yılmaz, 1995 doğumlu, Atatürk Cd. No 12, Kadıköy.

İş Deneyimi
Şirket: Alfa
Location: Ankara
Pozisyon: Stajyer
Başlangıç Tarihi: 2021-05-01
Bitiş Tarihi: 2019-01-01

Şirket: Beta
Pozisyon: Analist

Teknik Beceriler
- Python
Ödüller: En iyi proje
- Hackathon birinciliği
"""

    cv = cv_metininden_yapilandir(metin)
    cikti = cv.model_dump_json()

    # Y1: iletişim satırları bölümü kapatmaz; Y2: Location kaydı kesmez.
    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [
        ("Alfa", "Stajyer"),
        ("Beta", "Analist"),
    ]
    # Y2-A: ödül maddesi beceri sayılmaz.
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]
    # Y3 ve maskeleme: ad, telefon, e-posta, doğum yılı ve adres sızmaz.
    for sizinti in ("Ayşe", "Yılmaz", "0555", "example.test", "1995", "Atatürk", "Kadıköy", "_MASKELENDI"):
        assert sizinti not in cikti



# --- O1: Özet bölümleri / O2: Bölüm içindeki başlık kelimeleri ---------------
# O1: Summary, Professional Summary, Özet, Profesyonel Özet ve Hakkımda
# başlıkları altındaki etiketsiz metin `profesyonel_ozet` alanına yazılır.
# "Profil" yalnızca etiketli alanlarla okunur; altındaki etiketsiz satırlar
# (çoğu zaman ad/iletişim bloğu) özete yazılmaz.
# O2: Tek başına duran bilinen başlık her zaman bölüm başlatır (boş satır
# gerekmez). Aynı satırda içerik taşıyan başlık ("Projects: …") belge başında
# ya da kendi bölümündeyse bugünkü gibi okunur. Başka bir bölümün içindeyse
# noktalamaya bakılmaz; karar sırasıyla şu sinyallerle verilir:
#   1) Sonraki etiketli satırlar (bilinmeyen/iletişim etiketleri ve iki bölümde
#      ortak alanlar atlanarak): ilk bölüme özgü alan mevcut bölümünse içerik,
#      hedef bölümünse başlık.
#   2) Hedef Skills/Languages ise ardından gelen madde işaretli satırlar başlık
#      lehine kanıttır.
#   3) Kanıt yoksa satır mevcut bölümde kalır (yanlış bölüme veri taşınmaz).
#      Yalnızca ortak alan da gelmiyor ve satır yeni paragrafla başlıyorsa
#      başlık sayılır.


def test_o1_summary_paragrafi_ozete_yazilir():
    metin = """Summary
Backend geliştirici; Python ve bulut sistemlerinde deneyimli.

Technical Skills
- Python
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == (
        "Backend geliştirici; Python ve bulut sistemlerinde deneyimli."
    )
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o1_summary_ayni_satirdaki_icerik_ozete_yazilir():
    metin = "Summary: Backend geliştirici, bulut deneyimli.\n\nSkills\n- Python"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Backend geliştirici, bulut deneyimli."
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o1_professional_summary_paragrafi_ozete_yazilir():
    metin = "Professional Summary\nVeri odaklı analist; raporlama ve SQL.\n\nSkills\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Veri odaklı analist; raporlama ve SQL."
    assert [b.ad for b in cv.teknik_beceriler] == ["SQL"]


@pytest.mark.parametrize("baslik", ["Özet", "Profesyonel Özet"])
def test_o1_turkce_ozet_basliklari(baslik):
    metin = f"{baslik}\nBulut ve yapay zeka ile ilgilenen öğrenci.\n\nBeceriler\n- Python"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Bulut ve yapay zeka ile ilgilenen öğrenci."
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o1_cok_satirli_ozet_tek_metinde_birlesir():
    metin = "Summary\nBackend geliştirici.\nPython ve bulut deneyimi.\n\nSkills\n- Python"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Backend geliştirici. Python ve bulut deneyimi."


def test_o1_ozet_bolumundeki_etiketli_alanlar_okunmaya_devam_eder():
    metin = "Summary\nUnvan: Analist\nVeri odaklı analist.\n\nSkills\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.profesyonel_ozet == "Veri odaklı analist."


def test_o1_acik_profesyonel_ozet_etiketi_ozet_bolumunden_once_gelir():
    metin = """Kişisel Bilgiler
Unvan: Analist
Profesyonel Özet: SQL ile raporlama.

Summary
Başka bir özet paragrafı.
"""

    cv = cv_metininden_yapilandir(metin)

    # Açık etiket kullanıcının seçtiği değerdir; iki metin birleştirilmez.
    assert cv.kisisel_bilgiler.profesyonel_ozet == "SQL ile raporlama."


def test_o1_kisisel_bilgiler_altindaki_serbest_metin_ozet_sayilmaz():
    metin = "Kişisel Bilgiler\nUnvan: Analist\nSerbest bir açıklama satırı."

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.profesyonel_ozet is None


def test_o1_ozetteki_kisisel_veri_maskelenir_ve_etiket_sizmaz():
    metin = """Summary
Ulaşmak için aday.ornek@example.test adresine yazın. Python geliştiricisiyim.

Skills
- Python
"""

    cv = cv_metininden_yapilandir(metin)
    ozet = cv.kisisel_bilgiler.profesyonel_ozet or ""

    assert "Python geliştiricisiyim." in ozet
    assert "example.test" not in ozet
    assert "_MASKELENDI" not in ozet


def test_o1_yalnizca_maskeli_veriden_olusan_ozet_bos_kalir():
    metin = "Summary\naday.ornek@example.test\n0555 111 22 33\n\nSkills\n- Python"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet is None
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o2_ozetteki_bolum_adi_yeni_bolum_baslatmaz():
    metin = """Summary
Yapay zeka projelerinde çalıştım.
Projects: BEAI ve CVBot uygulamalarını geliştirdim.

Skills
- Python
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == (
        "Yapay zeka projelerinde çalıştım. Projects: BEAI ve CVBot uygulamalarını geliştirdim."
    )
    assert cv.projeler == []
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o2_deneyim_kaydindaki_education_satiri_bolum_degistirmez():
    metin = """İş Deneyimi
Şirket: Alfa
Pozisyon: Stajyer
Education: şirket içi eğitimler verdim
Açıklama: API geliştirme
"""

    cv = cv_metininden_yapilandir(metin)

    assert [d.model_dump(exclude_defaults=True) for d in cv.is_deneyimleri] == [
        {"kurum": "Alfa", "pozisyon": "Stajyer", "aciklama": "API geliştirme"}
    ]
    assert cv.egitim_bilgileri == []


def test_o2_deneyim_kaydindaki_projects_satiri_bolum_degistirmez():
    metin = """İş Deneyimi
Şirket: Alfa
Projects: ödeme sistemi, raporlama
Pozisyon: Geliştirici
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]
    assert cv.projeler == []


def test_o2_proje_kaydindaki_experience_satiri_bilgiyi_baska_bolume_tasimaz():
    metin = """Projeler
Proje: BEAI
Experience: 6 ay
Açıklama: CV asistanı
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(p.ad, p.aciklama) for p in cv.projeler] == [("BEAI", "CV asistanı")]
    assert cv.is_deneyimleri == []


def test_o2_tek_basina_duran_gercek_basliklar_taninir():
    metin = """Summary
Geliştirici.

Education
Okul: KOSTÜ

Experience
Şirket: Alfa

Projects
Proje: BEAI

Skills
- Python

Languages
- İngilizce - B2
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Geliştirici."
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]
    assert [d.kurum for d in cv.is_deneyimleri] == ["Alfa"]
    assert [p.ad for p in cv.projeler] == ["BEAI"]
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]
    assert [(d.dil, d.seviye) for d in cv.yabanci_diller] == [("İngilizce", "B2")]


def test_o2_bos_satirdan_sonra_ayni_satirli_baslik_bolum_baslatir():
    metin = "Education\nOkul: KOSTÜ\n\nSkills: Python, SQL"

    cv = cv_metininden_yapilandir(metin)

    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]
    assert [b.ad for b in cv.teknik_beceriler] == ["Python", "SQL"]


def test_o2_belge_basindaki_ayni_satirli_baslik_bolum_baslatir():
    metin = "Skills: Python, SQL\nEducation\nOkul: KOSTÜ"

    cv = cv_metininden_yapilandir(metin)

    assert [b.ad for b in cv.teknik_beceriler] == ["Python", "SQL"]
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]


def test_o12_onceki_asama_davranislari_korunur():
    metin = """Ad Soyad: Ayşe Yılmaz
Telefon:
0555 111 22 33

Summary
Ayşe Yılmaz, 1995 doğumlu, Atatürk Cd. No 12, Kadıköy.
Backend geliştiriciyim.

İş Deneyimi
Şirket: Alfa
Location: Ankara
Pozisyon: Stajyer
Başlangıç Tarihi: 2021-05-01
Bitiş Tarihi: 2019-01-01

Şirket: Beta
Pozisyon: Analist
Başlangıç Tarihi: 2022-01-15
Bitiş Tarihi: 2023-02-15

Teknik Beceriler
- Python
Ödüller: En iyi proje
- Hackathon birinciliği
"""

    cv = cv_metininden_yapilandir(metin)
    cikti = cv.model_dump_json()

    # O1: özet okunur.
    assert "Backend geliştiriciyim." in (cv.kisisel_bilgiler.profesyonel_ozet or "")
    # Y1/Y2 ve Y4: Location kaydı kesmez; hatalı tarihli kaydın yalnızca tarihleri çıkar.
    assert [
        (d.kurum, d.pozisyon, d.baslangic_tarihi, d.bitis_tarihi) for d in cv.is_deneyimleri
    ] == [
        ("Alfa", "Stajyer", None, None),
        ("Beta", "Analist", date(2022, 1, 15), date(2023, 2, 15)),
    ]
    # Y2-A: ödül maddesi beceri sayılmaz.
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]
    # Y3 ve maskeleme: ad, telefon, doğum yılı ve adres sızmaz.
    for sizinti in ("Ayşe", "Yılmaz", "0555", "1995", "Atatürk", "Kadıköy", "_MASKELENDI"):
        assert sizinti not in cikti


def test_o1_ozet_bolumundeki_acik_profesyonel_ozet_etiketi_onceliklidir():
    metin = "Summary\nProfesyonel Özet: SQL ile raporlama.\nSerbest özet cümlesi.\n\nSkills\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "SQL ile raporlama."


def test_o1_hakkimda_paragrafi_ozete_yazilir():
    metin = "Hakkımda\nYeni teknolojileri öğrenmeyi seven bir geliştiriciyim.\n\nBeceriler\n- Python"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == (
        "Yeni teknolojileri öğrenmeyi seven bir geliştiriciyim."
    )


def test_o1_hakkimda_altindaki_etiketli_alanlar_bozulmaz():
    metin = """Hakkımda
Unvan: Analist
Şehir: İzmir
Yeni teknolojileri seviyorum.
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.konum_sehir == "İzmir"
    assert cv.kisisel_bilgiler.profesyonel_ozet == "Yeni teknolojileri seviyorum."


def test_o1_profil_altindaki_etiketli_alanlar_bozulmaz():
    metin = """Profil
Unvan: Analist
Şehir: İzmir
Profesyonel Özet: SQL ile raporlama.
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.konum_sehir == "İzmir"
    assert cv.kisisel_bilgiler.profesyonel_ozet == "SQL ile raporlama."


def test_o1_profil_altindaki_etiketsiz_satirlar_ozete_yazilmaz():
    # "Profil" altında çoğu zaman etiketsiz ad/unvan/şehir bloğu bulunur;
    # bunlar özete yazılırsa etiketsiz ad maskelenmeden çıktıya geçerdi.
    metin = "Profil\nAyşe Kaya\nYazılım Mühendisi\nİstanbul"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet is None
    assert "Ayşe Kaya" not in cv.model_dump_json()


# O2-1: Tek başına bilinen başlık, önünde boş satır olmasa da bölüm başlatır.
def test_o2_tek_basina_baslik_bos_satir_olmadan_bolum_baslatir():
    metin = "İş Deneyimi\nŞirket: Alfa\nPozisyon: Geliştirici\nEğitim\nOkul: KOSTÜ"

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]


def test_o2_ayni_satirli_baslik_ardindan_hedef_bolum_alani_gelirse_bolum_baslatir():
    metin = """İş Deneyimi
Şirket: Alfa
Projects: Kişisel projeler
Proje: BEAI
Açıklama: CV asistanı
"""

    cv = cv_metininden_yapilandir(metin)

    assert [d.kurum for d in cv.is_deneyimleri] == ["Alfa"]
    assert [(p.ad, p.aciklama) for p in cv.projeler] == [("BEAI", "CV asistanı")]


# O2-5: Hiç boş satır olmayan CV'de bütün gerçek başlıklar tanınır.
def test_o2_bos_satir_olmayan_cv_de_gercek_basliklar_taninir():
    metin = (
        "Summary\nGeliştirici.\nEducation\nOkul: KOSTÜ\nExperience\nŞirket: Alfa\n"
        "Projects\nProje: BEAI\nSkills\n- Python\nLanguages\n- İngilizce - B2"
    )

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Geliştirici."
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]
    assert [d.kurum for d in cv.is_deneyimleri] == ["Alfa"]
    assert [p.ad for p in cv.projeler] == ["BEAI"]
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]
    assert [(d.dil, d.seviye) for d in cv.yabanci_diller] == [("İngilizce", "B2")]


# O2-3 / O2-6: Bilinmeyen etiket (Y2) araya girse de kayıt devam eder.
def test_o2_baslik_kelimesinden_sonra_bilinmeyen_etiket_gelse_de_kayit_devam_eder():
    metin = """İş Deneyimi
Şirket: Alfa
Education: şirket içi eğitimler verdim
Location: Ankara
Pozisyon: Geliştirici
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]
    assert cv.egitim_bilgileri == []


def test_o2_baslik_kelimesinden_sonra_iletisim_satiri_gelse_de_kayit_devam_eder():
    metin = """İş Deneyimi
Şirket: Alfa
Projects: ödeme sistemi
E-posta: ik@alfa.example.test
Pozisyon: Geliştirici
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]
    assert cv.projeler == []
    assert "example.test" not in cv.model_dump_json()


# Bilinen sınırlar: kural yalnızca sonraki etiketli satıra bakar.
def test_o2_kayit_sonundaki_baslik_kelimesi_mevcut_bolumde_kalir():
    # Kanıt yok (ardından gerçek başlık geliyor, önünde boş satır yok): satır
    # mevcut bölümde kalır; tanınmayan etiket olarak okunmaz, başka bölüme
    # hiçbir veri yazılmaz.
    metin = """İş Deneyimi
Şirket: Alfa
Pozisyon: Geliştirici
Education: şirket içi eğitimler verdim
Teknik Beceriler
- Python
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]
    assert cv.egitim_bilgileri == []
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o2_yanlis_negatif_kayit_ortasindaki_gercek_baslik_icerik_sayilir():
    # Yanlış negatif: gerçek "Skills: …" başlığı bir kaydın ortasına yazılmış ve
    # ardından yine eğitim alanı geliyorsa kaydın devamı sayılır; beceriler okunmaz.
    metin = "Education\nOkul: KOSTÜ\nSkills: Python, SQL\nBölüm: Bilgisayar Mühendisliği"

    cv = cv_metininden_yapilandir(metin)

    assert [(e.kurum, e.program) for e in cv.egitim_bilgileri] == [
        ("KOSTÜ", "Bilgisayar Mühendisliği")
    ]
    assert cv.teknik_beceriler == []


# --- O2: Gerçek başlık sinyalleri (doğru tanıma) ---------------------------


def test_o2_ayni_satirli_baslik_ardindan_madde_gelirse_bolum_baslatir():
    metin = "Education\nOkul: KOSTÜ\nSkills: Python, Go\n- SQL"

    cv = cv_metininden_yapilandir(metin)

    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]
    assert [b.ad for b in cv.teknik_beceriler] == ["Python", "Go", "SQL"]


def test_o2_ortak_alan_atlanir_ilk_bolume_ozgu_alan_karar_verir():
    # "Kurum" hem eğitimde hem deneyimde var; karar "Pozisyon"a (yalnızca deneyim) göre verilir.
    metin = """Eğitim
Okul: KOSTÜ
Experience: staj dönemi
Kurum: Beta
Pozisyon: Stajyer
"""

    cv = cv_metininden_yapilandir(metin)

    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]
    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Beta", "Stajyer")]


def test_o2_ozetteki_baslik_satirindan_sonra_hedef_alan_gelirse_bolum_baslatir():
    metin = "Summary\nGeliştirici.\nExperience: 3 yıl\nŞirket: Alfa\nPozisyon: Geliştirici"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Geliştirici."
    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]


# --- O2: Noktalama karar ölçütü değildir (başlık ve açıklama bağlamı) -------


@pytest.mark.parametrize("nokta", ["", "."])
def test_o2_noktalama_belge_basindaki_baslik(nokta):
    metin = f"Skills: Python, SQL{nokta}\nEducation\nOkul: KOSTÜ"

    cv = cv_metininden_yapilandir(metin)

    assert [b.ad.rstrip(".") for b in cv.teknik_beceriler] == ["Python", "SQL"]
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]


@pytest.mark.parametrize("nokta", ["", "."])
def test_o2_noktalama_ozette_yeni_paragraftaki_baslik(nokta):
    metin = (
        f"Summary\nBackend geliştirici.\n\nSkills: Python, SQL{nokta}\n\n"
        "Education\nOkul: KOSTÜ"
    )

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Backend geliştirici."
    assert [b.ad.rstrip(".") for b in cv.teknik_beceriler] == ["Python", "SQL"]
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]


@pytest.mark.parametrize("nokta", ["", "."])
def test_o2_noktalama_ozet_paragrafinin_icindeki_satir_ozette_kalir(nokta):
    # Kanıt yok ve satır paragrafın ortasında: noktalı da noktasız da özette kalır.
    metin = (
        f"Summary\nBackend geliştirici.\nSkills: Python, SQL{nokta}\n\n"
        "Education\nOkul: KOSTÜ"
    )

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == f"Backend geliştirici. Skills: Python, SQL{nokta}"
    assert cv.teknik_beceriler == []
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]


@pytest.mark.parametrize("nokta", ["", "."])
def test_o2_noktalama_deneyim_kaydindaki_satir_kayitta_kalir(nokta):
    metin = f"İş Deneyimi\nŞirket: Alfa\nSkills: Python, SQL{nokta}\nPozisyon: Geliştirici"

    cv = cv_metininden_yapilandir(metin)

    assert [(d.kurum, d.pozisyon) for d in cv.is_deneyimleri] == [("Alfa", "Geliştirici")]
    assert cv.teknik_beceriler == []


# --- O2: Bilinen yanlış negatifler (gerçek başlık, içerik sayılır) ----------


@pytest.mark.parametrize(
    ("metin", "projeler"),
    [
        ("Education\nOkul: KOSTÜ\nSkills: Python, SQL", []),
        ("Education\nOkul: KOSTÜ\nSkills: Python, SQL\nProjects\nProje: BEAI", ["BEAI"]),
    ],
)
def test_o2_yanlis_negatif_kanitsiz_ayni_satirli_baslik_mevcut_bolumde_kalir(metin, projeler):
    # Yapısal olarak "İş Deneyimi / Şirket: Alfa / Projects: ödeme sistemi, raporlama"
    # ile aynıdır; ayırt edilemediği için satır mevcut bölümde kalır.
    cv = cv_metininden_yapilandir(metin)

    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]
    assert cv.teknik_beceriler == []
    assert [p.ad for p in cv.projeler] == projeler


# --- O2: Bilinen yanlış pozitifler (açıklama, başlık sayılır) --------------


def test_o2_yanlis_pozitif_yeni_paragraftaki_liste_basligi_beceri_olur():
    # Deneyim içinde yeni paragrafta "Skills: …" açıklaması, ardından alan
    # gelmiyorsa başlık sayılır ve maddeler beceri olarak okunur.
    metin = "İş Deneyimi\nŞirket: Alfa\n\nSkills: ekip yönetimi, Scrum"

    cv = cv_metininden_yapilandir(metin)

    assert [d.kurum for d in cv.is_deneyimleri] == ["Alfa"]
    assert [b.ad for b in cv.teknik_beceriler] == ["ekip yönetimi", "Scrum"]


def test_o2_yanlis_pozitif_yeni_paragraftaki_kayit_basligi_veri_tasimaz():
    # Hedef bir kayıt bölümüyse aynı satırdaki etiketsiz metin okunmaz:
    # cümle kaybolur ama başka bölüme veri yazılmaz.
    metin = """İş Deneyimi
Şirket: Alfa

Projects: ödeme sistemi geliştirdim
Teknik Beceriler
- Python
"""

    cv = cv_metininden_yapilandir(metin)

    assert [d.kurum for d in cv.is_deneyimleri] == ["Alfa"]
    assert cv.projeler == []
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


# --- O2: Veri modeliyle ayırt edilemeyen durum (yalnızca ortak alan) --------


def test_o2_yalnizca_ortak_alan_gelirse_satir_mevcut_bolumde_kalir():
    # "Açıklama" hem projede hem deneyimde var; bölüme özgü alan yok. Satır yeni
    # paragrafla başlasa da kayıt mevcut bölümde (projeler) kalır.
    metin = """Projeler
Proje: BEAI

Experience: 6 ay
Açıklama: Staj kapsamında geliştirildi
"""

    cv = cv_metininden_yapilandir(metin)

    assert [(p.ad, p.aciklama) for p in cv.projeler] == [
        ("BEAI", None),
        (None, "Staj kapsamında geliştirildi"),
    ]
    assert cv.is_deneyimleri == []


# --- O1/O2 sınır durumları: kısa özet satırları ve maskeleme artıkları -------
# Kısa özet satırı (ör. "Backend Developer") tanınmayan başlık sayılıp özeti
# kapatmamalı. Maske etiketleri ve maskeyle anlamını yitiren artıklar
# ("Email; phone.", ";,,.", "( /") çıktıya geçmemeli; maskesiz değerler aynen kalmalı.


def test_o12s_kisa_unvan_satiri_ve_ardindaki_metin_ozette_kalir():
    metin = (
        "Professional Summary\nBackend Developer\n"
        "Python ve bulut sistemlerinde deneyimli.\n\nSkills\n- Python"
    )

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == (
        "Backend Developer Python ve bulut sistemlerinde deneyimli."
    )
    assert [b.ad for b in cv.teknik_beceriler] == ["Python"]


def test_o12s_birden_fazla_kisa_satirdan_olusan_ozet_korunur():
    metin = "Professional Summary\nBackend Developer\nCloud Enthusiast\nTakım oyuncusu\n\nSkills\n- Python"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Backend Developer Cloud Enthusiast Takım oyuncusu"


def test_o12s_kisa_satirli_ozet_gercek_baslikla_biter():
    metin = "Summary\nBackend Developer\nEducation\nOkul: KOSTÜ"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Backend Developer"
    assert [e.kurum for e in cv.egitim_bilgileri] == ["KOSTÜ"]


def test_o12s_hakkimda_altindaki_kisa_satir_ozette_kalir():
    metin = "Hakkımda\nYazılım Geliştirici\nBulut ve yapay zeka ile ilgileniyorum."

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == (
        "Yazılım Geliştirici Bulut ve yapay zeka ile ilgileniyorum."
    )


def test_o12s_kisa_satir_ve_kisisel_alan_birlikte_okunur():
    metin = "Professional Summary\nBackend Developer\nUnvan: Analist\nPython ve bulut deneyimi."

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analist"
    assert cv.kisisel_bilgiler.profesyonel_ozet == "Backend Developer Python ve bulut deneyimi."


@pytest.mark.parametrize(
    "metin",
    [
        # Yeni paragrafta bilinmeyen başlık + madde
        "Summary\nPython geliştiricisiyim.\n\nÖdüller\n- En iyi proje",
        # Boş satır olmadan bilinmeyen başlık + madde
        "Summary\nPython geliştiricisiyim.\nÖdüller\n- En iyi proje",
    ],
)
def test_o12s_ozetten_sonraki_bilinmeyen_baslik_ozeti_kapatir(metin):
    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Python geliştiricisiyim."


def test_o12s_kisisel_bilgiler_altindaki_kisa_satir_davranisi_degismez():
    metin = "Kişisel Bilgiler\nUnvan: Analist\nÖdüller\n- En iyi proje"

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.model_dump(exclude_defaults=True) == {"profesyonel_unvan": "Analist"}


def test_o12s_iletisim_etiketli_satirdaki_cumle_korunur_maske_sizmaz():
    metin = (
        "Summary\nE-posta: aday.ornek@example.test, Telefon: 0555 111 22 33. "
        "Python geliştiricisiyim."
    )

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Python geliştiricisiyim."


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        (
            "Summary\nEmail aday.ornek@example.test; phone 0555 000 00 00. Backend geliştirici.",
            "Backend geliştirici.",
        ),
        (
            "Summary\nUlaşım: aday.ornek@example.test 0555 111 22 33 TR" + "0" * 24 + "\nAnalistim.",
            "Analistim.",
        ),
        (
            "Summary\nAyşe ile çalıştım; aday.ornek@example.test, 0555 111 22 33, TR"
            + "0" * 24
            + ". Python geliştiricisiyim.",
            "Ayşe ile çalıştım. Python geliştiricisiyim.",
        ),
        (
            "Summary\nBackend geliştirici (aday.ornek@example.test / 0555 111 22 33).",
            "Backend geliştirici.",
        ),
    ],
)
def test_o12s_ozette_maskeleme_artigi_kalmaz(metin, beklenen):
    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == beklenen


def test_o12s_kisisel_bilgilerdeki_summary_etiketi_anlamsiz_artik_birakmaz():
    metin = """Personal Details
Professional Title: Analyst
Summary: Email aday.ornek@example.test; phone 0555 000 00 00.
"""

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_unvan == "Analyst"
    assert cv.kisisel_bilgiler.profesyonel_ozet is None


def test_o12s_aciklama_sonundaki_maskeli_eposta_artik_birakmaz():
    metin = "Projects\nProject: X\nDescription: Demo hazır, sorular: aday.ornek@example.test"

    cv = cv_metininden_yapilandir(metin)

    assert cv.projeler[0].aciklama == "Demo hazır"


@pytest.mark.parametrize(
    "deger",
    [".NET ve C# geliştiricisi.", "C++ / Java", "Node.js...", "...ve devamı", "Oran 3:1, not 3.5/4.0."],
)
def test_o12s_maskesiz_degerlerde_noktalama_degismez(deger):
    metin = f"Projects\nProject: X\nDescription: {deger}"

    cv = cv_metininden_yapilandir(metin)

    assert cv.projeler[0].aciklama == deger


def test_o12s_maskelenmeyen_iletisim_satiri_ozete_girmez():
    metin = "Summary\nLinkedIn: linkedin.com/in/ayseornek\nPython geliştiricisiyim."

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet == "Python geliştiricisiyim."


def test_o12s_bilinen_sinir_dogal_dil_artigi_temizlenemez():
    # Maske silindikten sonra cümlenin kendi sözcükleri ("İletişim için …
    # adresine yazın") kalır; kişisel veri ya da maske etiketi sızmaz.
    metin = (
        "Projects\nProject: X\n"
        "Description: İletişim için aday.ornek@example.test adresine yazın; demo hazır."
    )

    cv = cv_metininden_yapilandir(metin)
    aciklama = cv.projeler[0].aciklama

    assert aciklama == "İletişim için adresine yazın; demo hazır."
    assert "example.test" not in aciklama
    assert "_MASKELENDI" not in aciklama


def test_o12s_bilinen_sinir_maskelenmeyen_iletisim_satirindaki_cumle_atlanir():
    # "GitHub: …" değeri maskelenmez; satır temkinli olarak tümüyle atlanır,
    # aynı satırdaki cümle de kaybolur.
    metin = "Summary\nGitHub: github.com/ayseornek. Python geliştiricisiyim."

    cv = cv_metininden_yapilandir(metin)

    assert cv.kisisel_bilgiler.profesyonel_ozet is None
