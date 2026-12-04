"""PDF ve DOCX CV dosyalarından metni bellekte çıkarır."""

from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from docx import Document
from pypdf import PdfReader


def _pdf_imzasi_var_mi(icerik: bytes) -> bool:
    """PDF başlığının dosyanın ilk 1024 baytı içinde olup olmadığını kontrol eder."""
    return b"%PDF-" in icerik[:1024]


def _docx_imzasi_var_mi(icerik: bytes) -> bool:
    """Dosyanın DOCX'e özgü temel ZIP parçalarını içerdiğini kontrol eder."""
    try:
        with ZipFile(BytesIO(icerik)) as arsiv:
            adlar = set(arsiv.namelist())
            return "[Content_Types].xml" in adlar and "word/document.xml" in adlar
    except (BadZipFile, OSError):
        return False


def _pdf_metin_cikar(icerik: bytes) -> str:
    """PDF sayfalarındaki metni çıkarır; OCR yapmaz."""
    try:
        okuyucu = PdfReader(BytesIO(icerik), strict=True)
    except Exception as hata:
        raise ValueError("PDF dosyası bozuk veya okunamıyor.") from hata

    if okuyucu.is_encrypted:
        raise ValueError("Şifreli PDF dosyaları okunamıyor.")

    try:
        sayfa_metinleri = [sayfa.extract_text() or "" for sayfa in okuyucu.pages]
    except Exception as hata:
        raise ValueError("PDF dosyası bozuk veya okunamıyor.") from hata

    metin = "\n".join(sayfa_metinleri).strip()
    if not metin:
        raise ValueError(
            "PDF içinde çıkarılabilir metin bulunamadı. "
            "Taranmış PDF dosyaları için OCR kullanılmıyor."
        )
    return metin


def _docx_metin_cikar(icerik: bytes) -> str:
    """DOCX paragraflarını ve tablo hücrelerini bellekte okur."""
    try:
        belge = Document(BytesIO(icerik))
        bolumler = [paragraf.text for paragraf in belge.paragraphs]
        for tablo in belge.tables:
            for satir in tablo.rows:
                bolumler.append("\t".join(hucre.text for hucre in satir.cells))
    except Exception as hata:
        raise ValueError("DOCX dosyası bozuk veya okunamıyor.") from hata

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
