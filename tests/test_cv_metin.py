from io import BytesIO
import traceback
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from docx import Document
from pypdf import PdfWriter

from core.cv_metin import cv_dosyasindan_metin_cikar


def _ornek_pdf(metin: str = "Sample resume text") -> bytes:
    """Kişisel veri içermeyen küçük bir PDF'i tamamen bellekte oluşturur."""
    icerik_akisi = (
        "BT\n/F1 12 Tf\n72 720 Td\n(" + metin + ") Tj\nET\n"
    ).encode("ascii")
    nesneler = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(icerik_akisi)).encode("ascii") + b" >>\nstream\n"
        + icerik_akisi
        + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    konumlar = [0]
    for sira, nesne in enumerate(nesneler, start=1):
        konumlar.append(len(pdf))
        pdf.extend(f"{sira} 0 obj\n".encode("ascii"))
        pdf.extend(nesne)
        pdf.extend(b"\nendobj\n")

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


def _ornek_docx(metin: str = "Örnek CV paragrafı") -> bytes:
    """Kişisel veri içermeyen DOCX belgesini bellekte oluşturur."""
    belge = Document()
    belge.add_paragraph(metin)
    tablo = belge.add_table(rows=1, cols=1)
    tablo.cell(0, 0).text = "Örnek tablo metni"
    cikti = BytesIO()
    belge.save(cikti)
    return cikti.getvalue()


def _sifreli_pdf() -> bytes:
    """Kişisel veri içermeyen, bellekte üretilmiş şifreli PDF döndürür."""
    yazar = PdfWriter()
    yazar.add_blank_page(width=72, height=72)
    yazar.encrypt("sentetik-parola")
    cikti = BytesIO()
    yazar.write(cikti)
    return cikti.getvalue()


def _guvenli_hata_zincirini_dogrula(hata, gizli_metin: str) -> None:
    """Alt kütüphane hatasının nesne zinciri veya traceback'e taşınmadığını doğrular."""
    assert hata.__cause__ is None
    assert hata.__context__ is None
    assert gizli_metin not in "".join(traceback.format_exception(hata))


def test_pdf_metnini_cikarir():
    metin = cv_dosyasindan_metin_cikar("ornek.pdf", _ornek_pdf())
    assert "Sample resume text" in metin


def test_docx_paragraf_ve_tablo_metnini_cikarir():
    metin = cv_dosyasindan_metin_cikar("ornek.docx", _ornek_docx())
    assert "Örnek CV paragrafı" in metin
    assert "Örnek tablo metni" in metin


@pytest.mark.parametrize("dosya_adi", ["ornek.txt", "ornek.doc", "ornek"])
def test_desteklenmeyen_uzantida_anlasilir_hata_verir(dosya_adi):
    with pytest.raises(ValueError, match="Desteklenmeyen dosya türü"):
        cv_dosyasindan_metin_cikar(dosya_adi, "örnek içerik".encode("utf-8"))


def test_pdf_uzantili_docx_icerigini_reddeder():
    with pytest.raises(ValueError, match="uzantısı .pdf.*içeriği DOCX"):
        cv_dosyasindan_metin_cikar("yanlis.pdf", _ornek_docx())


def test_docx_uzantili_pdf_icerigini_reddeder():
    with pytest.raises(ValueError, match="uzantısı .docx.*içeriği PDF"):
        cv_dosyasindan_metin_cikar("yanlis.docx", _ornek_pdf())


@pytest.mark.parametrize("uzanti", ["pdf", "docx"])
def test_bos_dosyayi_reddeder(uzanti):
    with pytest.raises(ValueError, match="Dosya boş"):
        cv_dosyasindan_metin_cikar(f"bos.{uzanti}", b"")


def test_gecersiz_pdf_icerigini_reddeder():
    with pytest.raises(ValueError, match="PDF dosyası geçersiz veya bozuk"):
        cv_dosyasindan_metin_cikar(
            "bozuk.pdf", "bu bir PDF değil".encode("utf-8")
        )


def test_bozuk_pdf_belgesini_reddeder():
    with pytest.raises(ValueError, match="PDF dosyası bozuk veya okunamıyor"):
        cv_dosyasindan_metin_cikar("bozuk.pdf", b"%PDF-1.4 bozuk")


def test_sifreli_pdf_guvenli_ve_anlasilir_hatayla_reddedilir():
    with pytest.raises(ValueError, match="Şifreli PDF dosyaları okunamıyor") as hata:
        cv_dosyasindan_metin_cikar("sifreli.pdf", _sifreli_pdf())

    _guvenli_hata_zincirini_dogrula(hata.value, "sentetik-parola")


def test_pdf_okuma_alt_hatasi_zincir_ve_tracebacke_tasinmaz(monkeypatch):
    gizli_metin = "SENTETIK_PDF_ICERIGI"

    def hata_veren_okuyucu(*args, **kwargs):
        raise RuntimeError(gizli_metin)

    monkeypatch.setattr("core.cv_metin.PdfReader", hata_veren_okuyucu)
    with pytest.raises(ValueError, match="PDF dosyası bozuk veya okunamıyor") as hata:
        cv_dosyasindan_metin_cikar("bozuk.pdf", b"%PDF-1.4 sentetik")

    _guvenli_hata_zincirini_dogrula(hata.value, gizli_metin)


def test_pdf_metin_cikarma_alt_hatasi_zincir_ve_tracebacke_tasinmaz(monkeypatch):
    gizli_metin = "SENTETIK_PDF_SAYFA_ICERIGI"

    class BozukSayfa:
        def extract_text(self):
            raise RuntimeError(gizli_metin)

    class SahteOkuyucu:
        is_encrypted = False
        pages = [BozukSayfa()]

    monkeypatch.setattr("core.cv_metin.PdfReader", lambda *args, **kwargs: SahteOkuyucu())
    with pytest.raises(ValueError, match="PDF dosyası bozuk veya okunamıyor") as hata:
        cv_dosyasindan_metin_cikar("bozuk.pdf", b"%PDF-1.4 sentetik")

    _guvenli_hata_zincirini_dogrula(hata.value, gizli_metin)


def test_gecersiz_docx_icerigini_reddeder():
    with pytest.raises(ValueError, match="DOCX dosyası geçersiz veya bozuk"):
        cv_dosyasindan_metin_cikar(
            "bozuk.docx", "geçerli ZIP/DOCX değil".encode("utf-8")
        )


def test_docx_gorunumlu_bozuk_belgeyi_anlasilir_hatayla_reddeder():
    icerik = BytesIO()
    with ZipFile(icerik, "w", ZIP_DEFLATED) as arsiv:
        arsiv.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types '
            'xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/></Types>',
        )
        arsiv.writestr("word/document.xml", "<belge bozuk")

    with pytest.raises(ValueError, match="DOCX dosyası bozuk veya okunamıyor"):
        cv_dosyasindan_metin_cikar("bozuk.docx", icerik.getvalue())


def test_docx_okuma_alt_hatasi_zincir_ve_tracebacke_tasinmaz(monkeypatch):
    gizli_metin = "SENTETIK_DOCX_ICERIGI"

    def hata_veren_belge(*args, **kwargs):
        raise RuntimeError(gizli_metin)

    monkeypatch.setattr("core.cv_metin.Document", hata_veren_belge)
    with pytest.raises(ValueError, match="DOCX dosyası bozuk veya okunamıyor") as hata:
        cv_dosyasindan_metin_cikar("bozuk.docx", _ornek_docx())

    _guvenli_hata_zincirini_dogrula(hata.value, gizli_metin)


def test_metinsiz_pdf_icin_ocr_kullanmadigini_belirtir():
    with pytest.raises(ValueError, match="OCR kullanılmıyor"):
        cv_dosyasindan_metin_cikar("taranmis.pdf", _ornek_pdf(""))


def test_metinsiz_docx_dosyasini_reddeder():
    bos_belge = Document()
    cikti = BytesIO()
    bos_belge.save(cikti)
    with pytest.raises(ValueError, match="DOCX içinde çıkarılabilir metin bulunamadı"):
        cv_dosyasindan_metin_cikar("bos.docx", cikti.getvalue())


@pytest.mark.parametrize("uzanti", ["pdf", "docx"])
def test_dosya_boyutu_sinirini_asan_dosya_reddedilir(
    monkeypatch, uzanti
):
    monkeypatch.setattr("core.cv_metin.MAX_DOSYA_BOYUTU", 10)

    with pytest.raises(ValueError, match="Dosya boyutu sınırı"):
        cv_dosyasindan_metin_cikar(
            f"ornek.{uzanti}", b"x" * 11
        )


def test_pdf_sayfa_sinirini_asan_dosya_reddedilir(monkeypatch):
    monkeypatch.setattr("core.cv_metin.MAX_PDF_SAYFA", 2)

    yazar = PdfWriter()

    for _ in range(3):
        yazar.add_blank_page(width=72, height=72)

    cikti = BytesIO()
    yazar.write(cikti)

    with pytest.raises(ValueError, match="PDF sayfa sayısı sınırı"):
        cv_dosyasindan_metin_cikar("uzun.pdf", cikti.getvalue())


def test_docx_acilmis_boyut_sinirini_asan_dosya_reddedilir(
    monkeypatch
):
    monkeypatch.setattr(
        "core.cv_metin.MAX_DOCX_ACILMIS_BOYUT", 100
    )

    with pytest.raises(ValueError, match="DOCX açılmış içerik boyutu"):
        cv_dosyasindan_metin_cikar("ornek.docx", _ornek_docx())


@pytest.mark.parametrize("uzanti", ["pdf", "docx"])
def test_metin_uzunlugu_sinirini_asan_dosya_reddedilir(
    monkeypatch, uzanti
):
    monkeypatch.setattr("core.cv_metin.MAX_METIN_UZUNLUGU", 10)

    icerik = (
        _ornek_pdf("A" * 20)
        if uzanti == "pdf"
        else _ornek_docx("A" * 20)
    )

    with pytest.raises(ValueError, match="Metin uzunluğu sınırı"):
        cv_dosyasindan_metin_cikar(f"uzun.{uzanti}", icerik)


def test_pdf_metin_sinirina_esit_icerik_kabul_edilir(monkeypatch):
    monkeypatch.setattr("core.cv_metin.MAX_METIN_UZUNLUGU", 10)

    metin = cv_dosyasindan_metin_cikar(
        "ornek.pdf", _ornek_pdf("A" * 10)
    )

    assert metin == "A" * 10


_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _p(metin: str) -> str:
    return f"<w:p><w:r><w:t>{metin}</w:t></w:r></w:p>"


def _tablo(*hucreler: str, ozellik: str = "") -> str:
    govde = "".join(f"<w:tc>{ozellik}{hucre}</w:tc>" for hucre in hucreler)
    return f"<w:tbl><w:tblGrid><w:gridCol/></w:tblGrid><w:tr>{govde}</w:tr></w:tbl>"


def _sdt(icerik: str) -> str:
    return f"<w:sdt><w:sdtPr/><w:sdtContent>{icerik}</w:sdtContent></w:sdt>"


def ham_docx(govde: str, on_tanim: str = "") -> bytes:
    """Belge gövdesi verilen XML olan DOCX'i bellekte oluşturur."""
    cikti = BytesIO()
    with ZipFile(BytesIO(_ornek_docx())) as kaynak, ZipFile(cikti, "w", ZIP_DEFLATED) as hedef:
        for ad in kaynak.namelist():
            veri = kaynak.read(ad)
            if ad == "word/document.xml":
                veri = f'<?xml version="1.0"?>{on_tanim}<w:document {_W}><w:body>{govde}</w:body></w:document>'
            hedef.writestr(ad, veri)
    return cikti.getvalue()


def test_docx_ic_tablo_ve_icerik_denetimleri_belge_sirasiyla_okunur():
    satir_ici = f"<w:p><w:r><w:t>Unvan: </w:t></w:r>{_sdt('<w:r><w:t>Geliştirici</w:t></w:r>')}</w:p>"
    govde = (
        _p("Baş")
        + _sdt(_p("Denetim") + _sdt(_p("İç denetim")))
        + satir_ici
        + _tablo(_p("Sol") + _tablo(_p("İç tablo"), _p("İç sağ")), _sdt(_p("Hücre denetimi")))
        + _p("Son")
    )
    assert cv_dosyasindan_metin_cikar("ornek.docx", ham_docx(govde)).split("\n") == [
        "Baş", "Denetim", "İç denetim", "Unvan: Geliştirici",
        "Sol", "İç tablo\tİç sağ\tHücre denetimi", "Son",
    ]  # fmt: skip


def test_docx_denetim_icindeki_satir_ve_hucre_okunur():
    hucre = _sdt(f"<w:tc>{_p('Python')}</w:tc>")
    govde = f"<w:tbl><w:tblGrid/>{_sdt(f'<w:tr>{hucre}</w:tr>')}</w:tbl>"
    assert cv_dosyasindan_metin_cikar("ornek.docx", ham_docx(govde)) == "Python"


def test_docx_birlesik_hucre_dosyadaki_sayi_kadar_cogaltilmaz():
    """Regresyon: küçük bir dosyadaki dev `gridSpan` değeri belleği ve işlemciyi tüketiyordu."""
    govde = _tablo(_p("Python"), ozellik='<w:tcPr><w:gridSpan w:val="20000000"/></w:tcPr>')
    assert cv_dosyasindan_metin_cikar("ornek.docx", ham_docx(govde)) == "Python"


def test_docx_sunucu_dosyasini_okutamaz(tmp_path):
    gizli = tmp_path / "gizli.txt"
    gizli.write_text("SUNUCU_SIRRI", encoding="utf-8")
    icerik = ham_docx(_p("Python &dis;"), f'<!DOCTYPE d [<!ENTITY dis SYSTEM "{gizli.as_uri()}">]>')
    try:
        metin = cv_dosyasindan_metin_cikar("ornek.docx", icerik)
    except ValueError as hata:
        metin = str(hata)
    assert "SUNUCU_SIRRI" not in metin
