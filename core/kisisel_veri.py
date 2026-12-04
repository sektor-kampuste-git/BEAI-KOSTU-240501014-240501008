"""CV metnindeki yaygın kişisel veri biçimlerini bulup maskeleyen araçlar."""

import re


# Her desen yalnızca olası biçimi bulur; resmi kimlik veya hesap doğrulaması yapmaz.
_DESENLER = [
    (
        "IBAN",
        re.compile(r"(?<!\w)TR[\s-]?(?:\d[\s-]?){23}\d(?!\w)", re.IGNORECASE),
    ),
    (
        "EPOSTA",
        re.compile(
            r"(?<![\w.-])[A-Z0-9_%+-]+(?:\.[A-Z0-9_%+-]+)*"
            r"@[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?"
            r"(?:\.[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)+(?![\w.-])",
            re.IGNORECASE,
        ),
    ),
    (
        "TELEFON",
        re.compile(
            r"(?<!\w)(?:(?:\+90|0090)[\s.-]*0?[\s.-]*|)?"
            r"\(?0?(?:5\d{2}|[2-4]\d{2})\)?[\s.-]*\d{3}"
            r"[\s.-]*\d{2}[\s.-]*\d{2}\)?(?!\w)"
        ),
    ),
    (
        "TCKN",
        re.compile(
            r"(?<!\w)(?:[1-9]\d{10}|"
            r"[1-9]\d{2}[ .-]\d{3}[ .-]\d{3}[ .-]\d{2}|"
            r"[1-9]\d{2}[ .-]\d{4}[ .-]\d{4})(?!\w)"
        ),
    ),
]


def kisisel_verileri_maskele(metin: str) -> str:
    """TCKN, telefon, e-posta ve TR IBAN adaylarını etiketlerle değiştirir."""
    if not isinstance(metin, str):
        raise TypeError("Maskeleme için metin türünde bir değer verilmelidir.")

    # Bütün eşleşmeleri önce buluyoruz; böylece uzun IBAN gibi değerler
    # içerideki daha kısa sayı eşleşmelerinden önce korunabiliyor.
    eslesmeler = []
    for oncelik, (etiket, desen) in enumerate(_DESENLER):
        for eslesme in desen.finditer(metin):
            eslesmeler.append(
                (eslesme.start(), eslesme.end(), oncelik, etiket)
            )

    # Aynı yerden başlayanlarda uzun olanı; eşitlikte desen listesindeki
    # önceliği kullanıyoruz. Örtüşen bir değeri ikinci kez değiştirmiyoruz.
    eslesmeler.sort(key=lambda kayit: (kayit[0], -(kayit[1] - kayit[0]), kayit[2]))
    parcalar = []
    son_konum = 0
    for baslangic, bitis, _oncelik, etiket in eslesmeler:
        if baslangic < son_konum:
            continue
        parcalar.append(metin[son_konum:baslangic])
        parcalar.append(f"[{etiket}_MASKELENDI]")
        son_konum = bitis

    parcalar.append(metin[son_konum:])
    return "".join(parcalar)
