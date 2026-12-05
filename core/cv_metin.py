"""PDF ve DOCX CV dosyalarından metni bellekte çıkarır."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from pypdf import PdfReader


MAX_DOSYA_BOYUTU = 10 * 1024 * 1024
MAX_PDF_SAYFA = 20
MAX_DOCX_ACILMIS_BOYUT = 50 * 1024 * 1024
MAX_METIN_UZUNLUGU = 100_000


def _pdf_imzasi_var_mi(icerik: bytes) -> bool:
    """PDF başlığının dosyanın ilk 1024 baytı içinde olup olmadığını kontrol eder."""
    return b"%PDF-" in icerik[:1024]


def _docx_imzasi_var_mi(icerik: bytes) -> bool:
    """Dosyanın DOCX'e özgü temel ZIP parçalarını içerdiğini kontrol eder."""
    try:
        with ZipFile(BytesIO(icerik)) as arsiv:
            adlar = set(arsiv.namelist())
            return "[Content_Types].xml" in adlar and "word/document.xml" in adlar
    except Exception:
        # ZIP kütüphanesinin alt hata mesajını dışarı taşımadan geçersiz say.
        return False


def _pdf_metin_cikar(icerik: bytes) -> str:
    """PDF sayfalarındaki metni çıkarır; OCR yapmaz."""
    okuyucu = None
    pdf_okuma_hatasi = False
    try:
        okuyucu = PdfReader(BytesIO(icerik), strict=True)
        sifreli = okuyucu.is_encrypted
    except Exception:
        # Özgün istisnayı saklamıyoruz; mesajı hassas veri içerebilir.
        pdf_okuma_hatasi = True

    if pdf_okuma_hatasi or okuyucu is None:
        raise ValueError("PDF dosyası bozuk veya okunamıyor.") from None

    if sifreli:
        raise ValueError("Şifreli PDF dosyaları okunamıyor.")

    sayfa_siniri_asildi = False
    metin_siniri_asildi = False
    metin_cikarma_hatasi = False
    sayfa_metinleri = []
    toplam_uzunluk = 0

    try:
        sayfa_siniri_asildi = len(okuyucu.pages) > MAX_PDF_SAYFA

        if not sayfa_siniri_asildi:
            for sayfa in okuyucu.pages:
                parca = sayfa.extract_text() or ""
                toplam_uzunluk += len(parca) + bool(sayfa_metinleri)

                if toplam_uzunluk > MAX_METIN_UZUNLUGU:
                    metin_siniri_asildi = True
                    break

                sayfa_metinleri.append(parca)
    except Exception:
        # Alt kütüphane hatasını traceback veya loglara eklemiyoruz.
        metin_cikarma_hatasi = True

    if metin_cikarma_hatasi:
        raise ValueError("PDF dosyası bozuk veya okunamıyor.") from None

    if sayfa_siniri_asildi:
        raise ValueError("PDF sayfa sayısı sınırı aşıldı.")

    if metin_siniri_asildi:
        raise ValueError("Metin uzunluğu sınırı aşıldı.")

    metin = "\n".join(sayfa_metinleri).strip()
    if not metin:
        raise ValueError(
            "PDF içinde çıkarılabilir metin bulunamadı. "
            "Taranmış PDF dosyaları için OCR kullanılmıyor."
        )
    return metin


def _docx_metin_cikar(icerik: bytes) -> str:
    """DOCX paragraflarını ve tablo hücrelerini bellekte okur."""
    arsiv_hatasi = False
    arsiv_siniri_asildi = False

    try:
        with ZipFile(BytesIO(icerik)) as arsiv:
            toplam_boyut = sum(
                parca.file_size for parca in arsiv.infolist()
            )
            arsiv_siniri_asildi = (
                toplam_boyut > MAX_DOCX_ACILMIS_BOYUT
            )
    except Exception:
        arsiv_hatasi = True

    if arsiv_hatasi:
        raise ValueError("DOCX dosyası bozuk veya okunamıyor.") from None

    if arsiv_siniri_asildi:
        raise ValueError("DOCX açılmış içerik boyutu sınırı aşıldı.")

    docx_okuma_hatasi = False
    try:
        belge = Document(BytesIO(icerik))
        bolumler = [paragraf.text for paragraf in belge.paragraphs]
        for tablo in belge.tables:
            for satir in tablo.rows:
                bolumler.append("\t".join(hucre.text for hucre in satir.cells))
    except Exception:
        # Özgün istisna CV içeriği taşıyabileceğinden dışarı aktarılmaz.
        docx_okuma_hatasi = True

    if docx_okuma_hatasi:
        raise ValueError("DOCX dosyası bozuk veya okunamıyor.") from None

    toplam_uzunluk = sum(len(bolum) for bolum in bolumler)
    toplam_uzunluk += max(0, len(bolumler) - 1)

    if toplam_uzunluk > MAX_METIN_UZUNLUGU:
        raise ValueError("Metin uzunluğu sınırı aşıldı.")

    metin = "\n".join(bolumler).strip()
    if not metin:
        raise ValueError("DOCX içinde çıkarılabilir metin bulunamadı.")
    return metin


def cv_dosyasindan_metin_cikar(dosya_adi: str, icerik: bytes) -> str:
    """Uzantıyı ve gerçek dosya biçimini doğrulayıp metni bellekte çıkarır."""
    uzanti = Path(dosya_adi).suffix.lower()
    if uzanti not in {".pdf", ".docx"}:
        raise ValueError("Desteklenmeyen dosya türü. Yalnızca PDF ve DOCX kabul edilir.")

    if not icerik:
        raise ValueError("Dosya boş. Lütfen içeriği olan bir PDF veya DOCX seçin.")

    if len(icerik) > MAX_DOSYA_BOYUTU:
        raise ValueError("Dosya boyutu sınırı aşıldı.")

    pdf_mi = _pdf_imzasi_var_mi(icerik)
    docx_mi = _docx_imzasi_var_mi(icerik)

    if uzanti == ".pdf":
        if not pdf_mi:
            if docx_mi:
                raise ValueError("Dosya uzantısı .pdf, ancak içeriği DOCX biçiminde.")
            raise ValueError("PDF dosyası geçersiz veya bozuk; PDF biçimi doğrulanamadı.")
        return _pdf_metin_cikar(icerik)

    if not docx_mi:
        if pdf_mi:
            raise ValueError("Dosya uzantısı .docx, ancak içeriği PDF biçiminde.")
        raise ValueError("DOCX dosyası geçersiz veya bozuk; DOCX biçimi doğrulanamadı.")
    return _docx_metin_cikar(icerik)
