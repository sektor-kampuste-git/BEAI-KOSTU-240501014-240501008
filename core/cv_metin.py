"""PDF ve DOCX CV dosyalarından metni bellekte çıkarır."""

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn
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


def _docx_ogeleri(ust: Any) -> Iterator[Any]:
    """Alt öğeleri belge sırasıyla verir; Word içerik denetimlerinin (`w:sdt`) içine girer."""
    for oge in ust:
        if oge.tag == qn("w:sdt"):
            for icerik in oge.iterchildren(qn("w:sdtContent")):
                yield from _docx_ogeleri(icerik)
        else:
            yield oge


def _docx_bloklari(ust: Any) -> Iterator[str]:
    """Paragrafları ve tablo satırlarını okur; hücrelerdeki iç tablolar da dahildir.

    Hücreler doğrudan XML'den okunur: python-docx `satir.cells`, birleştirilmiş hücreyi dosyada
    yazan sayı kadar çoğaltır ve küçük bir dosya belleği doldurabilir.
    """
    for oge in _docx_ogeleri(ust):
        if oge.tag == qn("w:p"):
            yield "".join(
                parca.text for parca in _docx_ogeleri(oge) if parca.tag in (qn("w:r"), qn("w:hyperlink"))
            )
        elif oge.tag == qn("w:tbl"):
            for satir in _docx_ogeleri(oge):
                if satir.tag == qn("w:tr"):
                    yield "\t".join(
                        "\n".join(_docx_bloklari(hucre))
                        for hucre in _docx_ogeleri(satir)
                        if hucre.tag == qn("w:tc")
                    )


def _docx_metin_cikar(icerik: bytes) -> str:
    """DOCX paragraflarını, tablolarını ve içerik denetimlerini bellekte okur."""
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
    metin_siniri_asildi = False
    bolumler = []
    toplam_uzunluk = 0
    try:
        for bolum in _docx_bloklari(Document(BytesIO(icerik)).element.body):
            toplam_uzunluk += len(bolum) + bool(bolumler)
            if toplam_uzunluk > MAX_METIN_UZUNLUGU:
                metin_siniri_asildi = True
                break
            bolumler.append(bolum)
    except Exception:
        # Özgün istisna CV içeriği taşıyabileceğinden dışarı aktarılmaz.
        docx_okuma_hatasi = True

    if docx_okuma_hatasi:
        raise ValueError("DOCX dosyası bozuk veya okunamıyor.") from None

    if metin_siniri_asildi:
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
