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
            # Ayırıcılar tek yoldan eşleşir; yan yana iki `[\s.-]*` uzun boşluklarda dakikalar sürer.
            r"(?<!\w)(?:(?:\+90|0090)[\s.-]*(?:0[\s.-]*)?)?"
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



# Alan başlığı bulunan kişisel bilgileri yerel olarak maskeler.
_ALAN_DESENLERI = [
    (
        "AD_SOYAD",
        re.compile(
            r"^([ \t]*(?:ad[ \t]*soyad[ıi]?|"
            r"ad[ıi][ \t]+soyad[ıi]|"
            r"isim[ \t]+soyisim|full[ \t]+name|"
            r"ad|soyad|name|surname)[ \t]*:[ \t]*)"
            r"([^\r\n]+)",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    (
        "DOGUM_TARIHI",
        re.compile(
            r"^([ \t]*(?:doğum[ \t]+tarihi|"
            r"dogum[ \t]+tarihi|date[ \t]+of[ \t]+birth|"
            r"birth[ \t]+date)[ \t]*:[ \t]*)"
            r"([^\r\n]+)",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    (
        "ADRES",
        re.compile(
            r"^([ \t]*(?:açık[ \t]+adres|"
            r"adres|address|home[ \t]+address)"
            r"[ \t]*:[ \t]*)([^\r\n]+)",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
]

_PROFIL_DESENLERI = [
    (
        "LINKEDIN",
        re.compile(
            r"(?<![\w./-])(?:https?://)?"
            r"(?:[\w-]+\.)?linkedin\.com/"
            r"(?:in|pub)/[^\s<>]+",
            re.IGNORECASE,
        ),
    ),
    (
        "GITHUB",
        re.compile(
            r"(?<![\w./-])(?:https?://)?"
            r"(?:www\.)?github\.com/"
            r"[A-Za-z0-9-]+(?:/[^\s<>]+)?",
            re.IGNORECASE,
        ),
    ),
]

def kisisel_verileri_maskele(metin: str) -> str:
    """Yaygın kişisel veri adaylarını ve etiketli alanları maskeler."""
    if not isinstance(metin, str):
        raise TypeError("Maskeleme için metin türünde bir değer verilmelidir.")

    # Bütün eşleşmeleri önce buluyoruz; böylece uzun IBAN gibi değerler
    # içerideki daha kısa sayı eşleşmelerinden önce korunabiliyor.
    # Başlıklı kişisel alanları önce maskele.
    for etiket, desen in _ALAN_DESENLERI:
        metin = desen.sub(
            lambda m: m.group(1) + f"[{etiket}_MASKELENDI]",
            metin,
        )

    # Kimliği açığa çıkarabilecek profil bağlantılarını maskele.
    for etiket, desen in _PROFIL_DESENLERI:
        metin = desen.sub(f"[{etiket}_MASKELENDI]", metin)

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


# Maskeleme desenlerinin kaçırabileceği biçimler için ek, temkinli tarama.
_ARTIK_DESENLER = (
    re.compile(r"(?<!\d)\d{10,}(?!\d)"),  # uzun sayı dizileri (kimlik/telefon/hesap)
    re.compile(r"\S@\S"),  # biçimi bozuk e-posta adayları
)


def kisisel_veri_kalmis(metin: str) -> bool:
    """Metin, harici bir sağlayıcıya gönderilemeyecek olası kişisel veri içeriyor mu?"""
    return kisisel_verileri_maskele(metin) != metin or any(
        desen.search(metin) for desen in _ARTIK_DESENLER
    )
