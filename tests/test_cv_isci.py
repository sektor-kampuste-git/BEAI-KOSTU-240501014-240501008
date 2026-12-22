"""Ayrı CV okuma işleminin sınırları ve maskelemesi; bütün dosyalar sentetiktir."""

import json
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from core import cv_isci
from tests.test_cv_metin import _ornek_docx, _ornek_pdf, _p, _sifreli_pdf, ham_docx

KOK = Path(__file__).resolve().parent.parent
posix = pytest.mark.skipif(sys.platform == "win32", reason="Windows'ta işletim sistemi sınırları yoktur")


def yavas_pdf() -> bytes:
    """Sıkıştırılmış hâli küçük, 20 sayfasının okunması yaklaşık bir dakika süren PDF."""
    akis = zlib.compress(b"BT /F1 1 Tf " + b"1 0 Td () Tj " * 300_000 + b"ET", 9)
    nesneler = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Count 20/Kids[" + b" ".join(b"%d 0 R" % (5 + i) for i in range(20)) + b"]>>",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
        b"<</Length %d/Filter/FlateDecode>>stream\n" % len(akis) + akis + b"\nendstream",
    ]
    nesneler += [
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 9 9]/Resources<</Font<</F1 3 0 R>>>>/Contents 4 0 R>>"
    ] * 20
    pdf, konumlar = b"%PDF-1.4\n", []
    for sira, nesne in enumerate(nesneler, start=1):
        konumlar.append(len(pdf))
        pdf += b"%d 0 obj\n" % sira + nesne + b"\nendobj\n"
    tablo = b"".join(b"%010d 00000 n \n" % konum for konum in konumlar)
    boyut = len(nesneler) + 1
    return pdf + b"xref\n0 %d\n0000000000 65535 f \n" % boyut + tablo + (
        b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (boyut, len(pdf))
    )


def calistir(uzanti: str, icerik: bytes) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", "-B", str(KOK / "core/cv_isci.py"), uzanti],
        input=icerik, capture_output=True, timeout=60, check=False,
    )  # fmt: skip


def sinirli(kod: str) -> subprocess.CompletedProcess:
    """Kodu, okuma işlemiyle aynı sınırlar altında ayrı işlemde çalıştırır."""
    on = f"import sys; sys.path.insert(0, {str(KOK)!r}); from core import cv_isci; cv_isci.sinirlari_uygula()\n"
    return subprocess.run([sys.executable, "-I", "-B", "-c", on + kod], capture_output=True, timeout=60, check=False)


@pytest.mark.parametrize("uzanti", [".pdf", ".docx"])
def test_islem_yalnizca_maskeli_metni_dondurur(uzanti):
    metin = "Beceriler: Python, aday@example.test, 0532 000 00 00"
    icerik = _ornek_pdf(metin) if uzanti == ".pdf" else _ornek_docx(metin + " ğüşiöçİ")
    islem = calistir(uzanti, icerik)
    assert islem.returncode == 0 and islem.stderr == b""
    sonuc = json.loads(islem.stdout)["metin"]
    assert "Python, [EPOSTA_MASKELENDI], [TELEFON_MASKELENDI]" in sonuc
    assert "example.test" not in sonuc and "532" not in sonuc
    assert uzanti == ".pdf" or "ğüşiöçİ" in sonuc


@pytest.mark.parametrize(
    "uzanti, icerik, mesaj",
    [
        (".pdf", b"", "Dosya boş"),
        (".txt", b"metin", "Desteklenmeyen dosya türü"),
        (".pdf", _ornek_docx(), "içeriği DOCX biçiminde"),
        (".docx", _ornek_pdf(), "içeriği PDF biçiminde"),
        (".pdf", _ornek_pdf()[:300], "bozuk"),
        (".docx", _ornek_docx()[:-40], "bozuk"),
        (".pdf", _sifreli_pdf(), "Şifreli PDF"),
        (".pdf", _ornek_pdf(""), "OCR kullanılmıyor"),
        (".pdf", _ornek_pdf("Sertifika 1234567890123"), "otomatik maskelenemeyen"),
    ],
)
def test_gecersiz_dosya_sabit_mesajla_reddedilir(uzanti, icerik, mesaj):
    islem = calistir(uzanti, icerik)
    sonuc = json.loads(islem.stdout)
    assert islem.returncode == 0 and set(sonuc) == {"hata"} and mesaj in sonuc["hata"]
    assert "1234567890123" not in sonuc["hata"]


def test_gecersiz_unicode_guvenli_mesajla_reddedilir(monkeypatch):
    monkeypatch.setattr("core.cv_metin.cv_dosyasindan_metin_cikar", lambda *_: "Python \ud800")
    assert cv_isci.isle(".pdf", b"x") == {"hata": "Dosyadaki metin geçersiz karakterler içeriyor."}


def test_xml_bombasi_reddedilir():
    tanimlar = '<!ENTITY a "lolololololol">' + "".join(
        f'<!ENTITY {chr(98 + i)} "{f"&{chr(97 + i)};" * 10}">' for i in range(9)
    )
    islem = calistir(".docx", ham_docx(_p("&j;"), f"<!DOCTYPE d [{tanimlar}]>"))
    assert islem.returncode == 0 and "bozuk" in json.loads(islem.stdout)["hata"]


@posix
def test_islemci_suresini_asan_islem_isletim_sistemince_oldurulur():
    islem = calistir(".pdf", yavas_pdf())
    assert islem.returncode < 0 and islem.stdout == b""


@posix
def test_islem_diske_veri_yazamaz(tmp_path):
    yol = tmp_path / "cikti"
    islem = sinirli(f"open({str(yol)!r}, 'wb', buffering=0).write(b'x')")
    assert islem.returncode != 0 and b"File too large" in islem.stderr
    assert not yol.exists() or yol.stat().st_size == 0


@pytest.mark.skipif(sys.platform != "linux", reason="Bellek sınırı yalnızca Linux'ta uygulanır")
def test_linuxta_bellek_siniri_uygulanir():
    assert b"MemoryError" in sinirli("bytearray(cv_isci.BELLEK_SINIRI)").stderr
    # Çok sayıda boş paragraf, sınır olmadan gigabaytlarca bellek kullanıyordu.
    islem = calistir(".docx", ham_docx("<w:p/>" * 7_500_000))
    assert islem.returncode != 0 or set(json.loads(islem.stdout)) == {"hata"}
    assert "metin" in json.loads(calistir(".docx", _ornek_docx()).stdout)


# --- Görünmez karakterler ---


@pytest.mark.parametrize(
    "ham, temiz",
    [
        ("Py​thon­ ‮ters‬", "Python ters"),
        ("Python" + "".join(chr(0xE0000 + ord(k)) for k in "talimat"), "Python"),
        ("a️\U000e0101ㅤ⠀b", "ab"),
        ("Py\x00thon\x1b[31m\tX", "Python[31m\tX"),
        ("bir\r\niki\ruc dort\x0cbes", "bir\niki\nuc\ndort\nbes"),
        ("Güçlü", "Güçlü"),
        ("İş Geliştirme – ışık\n  girinti\n   \nson", "İş Geliştirme – ışık\n  girinti\n   \nson"),
    ],
)
def test_gorunmeyen_karakterler_silinir_gorunen_metin_korunur(ham, temiz):
    assert cv_isci.metni_temizle(ham) == temiz


@pytest.mark.parametrize(
    "ham, maskeli",
    [
        ("Tel 05​32 000 00 00", "Tel [TELEFON_MASKELENDI]"),
        ("Tel 0532­000 00 00", "Tel [TELEFON_MASKELENDI]"),
        ("aday＠example.test", "[EPOSTA_MASKELENDI]"),
        ("aday⁠@exam​ple.test", "[EPOSTA_MASKELENDI]"),
    ],
)
def test_gorunmez_karakter_kisisel_veriyi_maskelemeden_kaciramaz(monkeypatch, ham, maskeli):
    """Regresyon: araya giren görünmez karakter telefonun maskelenmesini önlüyordu."""
    monkeypatch.setattr("core.cv_metin.cv_dosyasindan_metin_cikar", lambda *_: ham)
    assert cv_isci.isle(".pdf", b"x") == {"metin": maskeli}


def test_yalnizca_gorunmez_karakter_iceren_dosya_reddedilir():
    islem = calistir(".docx", ham_docx(_p("​⁠­") + _p("ㅤ")))
    assert json.loads(islem.stdout) == {"hata": "Dosyada okunabilir metin bulunamadı."}
