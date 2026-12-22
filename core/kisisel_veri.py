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
            # Yerel bölüm tek seferde alınır (`++`): her karakterden yeniden denemek "+++…" metninde dakikalar sürer.
            r"(?<![\w.%+-])[\w.%+-]++"
            r"@[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?"
            r"(?:\.[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)+(?![\w-]|\.\w)",  # Cümle sonundaki nokta engel değildir.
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

# --- Yabancı biçimler ve gizlenerek yazılmış e-postalar ---
#
# Bu desenler yalnızca aday bulur; `kabul` işlevi, aynı biçimdeki mesleki ifadeleri ("DE10 NANO FPGA",
# "+10 000 000 indirme") ayıklar. Yakalanmayan yazımlar kalabilir; tam anonimleştirme sağlanmaz.

_BOSLUK = r"[ \t\u00a0\u2007\u202f]"  # PDF ve Word metinlerinde bölünmez boşluk da görülür.

# Ülke → IBAN'ın ilk dört karakterinden sonraki yapısı (n: rakam, a: harf, c: harf veya rakam).
# Kaynak: SWIFT IBAN Registry, sürüm 101; uzunluklar iban.com listesiyle karşılaştırıldı.
_IBAN_YAPILARI = dict(
    oge.split(":")
    for oge in """
    AD:8n12c AE:19n AL:8n16c AT:16n AZ:4a20c BA:16n BE:12n BG:4a6n8c BH:4a14c BI:23n BR:23n1a1c BY:4c4n16c
    CH:5n12c CR:18n CY:8n16c CZ:20n DE:18n DJ:23n DK:14n DO:4c20n EE:16n EG:25n ES:20n FI:14n FK:2a12n FO:14n
    FR:10n11c2n GB:4a14n GE:2a16n GI:4a15c GL:14n GR:7n16c GT:24c HN:4a20n HR:17n HU:24n IE:4a14n IL:19n
    IQ:4a15n IS:22n IT:1a10n12c JO:4a4n18c KW:4a22c KZ:3n13c LB:4n20c LC:4a24c LI:5n12c LT:16n LU:3n13c LV:4a13c
    LY:21n MC:10n11c2n MD:20c ME:18n MK:3n10c2n MN:16n MR:23n MT:4a5n18c MU:4a19n3a NI:4a20n NL:4a10n NO:11n
    OM:3n16c PK:4a16c PL:24n PS:4a21c PT:21n QA:4a21c RO:4a16c RS:18n RU:14n15c SA:2n18c SC:4a20n3a SD:14n
    SE:20n SI:15n SK:20n SM:1a10n12c SO:19n ST:21n SV:4a20n TL:19n TN:20n TR:6n16c UA:6n19c VA:18n VG:4a16n
    XK:16n YE:4a4n18c
    """.split()
)
_IBAN_SINIFLARI = {"n": r"\d", "a": "[A-Z]", "c": "[A-Z0-9]"}


def _iban_deseni() -> str:
    ayirici = rf"(?:{_BOSLUK}|[.-])?"
    govdeler: dict[str, list[str]] = {}
    for ulke, yapi in _IBAN_YAPILARI.items():
        govdeler.setdefault(yapi, []).append(ulke)
    secenekler = (
        f"(?:{'|'.join(ulkeler)}){ayirici}\\d{ayirici}\\d"
        + "".join(rf"(?:{ayirici}{_IBAN_SINIFLARI[tur]}){{{adet}}}" for adet, tur in re.findall(r"(\d+)([nac])", yapi))
        for yapi, ulkeler in govdeler.items()
    )
    return rf"(?<!\w)(?:{'|'.join(secenekler)})(?!\w)"


def _iban_kabul(metin: str, eslesme: re.Match[str]) -> bool:
    """Kısa IBAN'larda (BE, NO) yıl ve kod dizileriyle karışmamak için sağlama veya "IBAN" etiketi aranır."""
    iban = re.sub(r"[\W_]", "", eslesme.group()).upper()
    if sum(k.isdigit() for k in iban) < 10:
        return False
    if len(iban) > 16 or re.search(r"iban\W{0,5}(?:no)?\W{0,5}$", metin[max(0, eslesme.start() - 20) : eslesme.start()], re.I):
        return True
    return int("".join(str(int(k, 36)) for k in iban[4:] + iban[:4])) % 97 == 1


# ITU ülke kodları. "+1" için alan kodu 2-9 ile başlamalıdır.
_ULKE_KODU = re.compile(
    r"(?:1[2-9]\d\d|7|2[07]|3[0-469]|4[013-9]|5[1-8]|6[0-6]|8[1246]|9[0-58]|(?:2[1-69]|3[578]|42|5[09]|6[7-9]|8[0578]|9[679])\d)"
)
_BINLIK = re.compile(r"\D*\d{1,3}(?:\D000)+|\D*\d{1,3}(?:[^\d+()]\d{3})*[^\d+()]000")
_YIL_VEYA_MODEL = re.compile(r"(?:(?:19|20)\d\d|[1-9]\d00)(?:\D(?:(?:19|20)\d\d|[1-9]\d00))+")


def _telefon_kabul(metin: str, eslesme: re.Match[str]) -> bool:
    """Ülke kodu ve hane sayısı telefona uymalı; "+10 000 000" gibi büyük sayılar elenir."""
    aday = eslesme.group()
    rakamlar = re.sub(r"\D", "", aday).removeprefix("" if aday.startswith("+") else "00")
    return 10 <= len(rakamlar) <= 15 and bool(_ULKE_KODU.match(rakamlar)) and not re.fullmatch(r"\+?\d{1,3}(?:\D000)+", aday)


def _etiketli_telefon_kabul(deger: str) -> bool:
    """"Mobil: 10 000 000 kullanıcı" ve "Phone: 2019 2020 2021" telefon değildir."""
    return deger[0] in "+0(" or not (_BINLIK.fullmatch(deger) or _YIL_VEYA_MODEL.fullmatch(deger))


def _eposta_kabul(metin: str, eslesme: re.Match[str]) -> bool:
    # "Konuşmacı (at) node.js" bir teknoloji adıdır; bu uzantılar alan adı değildir.
    return re.search(r"\.(?:js|ts|jsx|tsx|cpp|exe)$", eslesme.group(), re.IGNORECASE) is None


_AT = rf"{_BOSLUK}?(?:[\[({{<]{_BOSLUK}?(?:at|et|@){_BOSLUK}?[\])}}>]|_at_){_BOSLUK}?"
_NOKTA = rf"(?:\.|{_BOSLUK}?[\[({{<]{_BOSLUK}?(?:dot|nokta|\.){_BOSLUK}?[\])}}>]{_BOSLUK}?|{_BOSLUK}(?:dot|nokta){_BOSLUK})"
_YEREL = r"(?<![\w.+-])[\w.+-]{1,64}?"
_ALAN = rf"[\w-]{{1,63}}(?:{_NOKTA}[\w-]{{1,63}}){{0,3}}{_NOKTA}[^\W\d_]{{2,24}}(?![\w-])"
_EK_DESENLER = [
    ("IBAN", re.compile(_iban_deseni(), re.IGNORECASE), _iban_kabul),
    # "+49 151 23456789", "0044 20 7946 0958", "+49 (0)151 2345678"
    (
        "TELEFON",
        re.compile(rf"(?<![\w+])(?:\+|00)[1-9](?:(?:{_BOSLUK}|[.()/-]){{0,3}}\d){{7,15}}(?!\w)"),
        _telefon_kabul,
    ),
    # "aday [at] ornek [dot] test", "aday(@)ornek.test"
    ("EPOSTA", re.compile(rf"{_YEREL}{_AT}{_ALAN}", re.IGNORECASE), _eposta_kabul),
    # "aday at ornek dot test": nokta da sözle yazılmışsa
    (
        "EPOSTA",
        re.compile(
            rf"{_YEREL}{_BOSLUK}at{_BOSLUK}[\w-]{{1,63}}(?:{_BOSLUK}(?:dot|nokta){_BOSLUK}[^\W\d_]{{2,24}}){{1,3}}(?!\w)",
            re.IGNORECASE,
        ),
        _eposta_kabul,
    ),
    # "aday.soyad @ ornek.test": düz sözcükte "Developer @ Ornek.com" ile karışmaması için ayraç veya rakam aranır.
    (
        "EPOSTA",
        re.compile(rf"(?<![\w.+-])(?=[\w.+-]{{0,63}}[\d._+])[\w.+-]{{1,64}}{_BOSLUK}{{1,2}}@{_BOSLUK}{{0,2}}{_ALAN}", re.IGNORECASE),
        _eposta_kabul,
    ),
]

# "Adı:" ve "Name:" bir projeyi de anlatabilir; bu sözcükler kişi adında bulunmaz.
_PROJE_SOZU = re.compile(
    r"(?<!\w)(?:proje|sistem|uygulama|platform|otomasyon|asistan|portal|takip|yönetim|analiz|tahmin|tanıma|sınıflandırma"
    r"|site|robot|oyun|project|system|application|app|recognition|detection|classification|prediction|dashboard|tracker"
    r"|management|api|bot|web|mobil|mobile)\w*",
    re.IGNORECASE,
)
_PROJE_BASLIGI = re.compile(r"\W*(?:[^\W\d_]+[ \t]+){0,2}(?:projeler\w*|proje(?:m|[ \t]+deneyim\w*)?|projects?)\W*", re.IGNORECASE)
_TEK_AD_ETIKETI = re.compile(r"[ \t]*(?:ad[ıi]?|isim|name)[ \t]*:[ \t]*", re.IGNORECASE)


def _ad_degistir(eslesme: re.Match[str]) -> str:
    """Etiketli adı gizler; proje bölümünde veya proje adı gibi yazılmış tek "Adı:" değerine dokunmaz."""
    if _TEK_AD_ETIKETI.fullmatch(eslesme.group(1)):
        onceki = eslesme.string[max(0, eslesme.start() - 120) : eslesme.start()].rstrip().rpartition("\n")[2]
        if _PROJE_SOZU.search(eslesme.group(2)) or _PROJE_BASLIGI.fullmatch(onceki):
            return eslesme.group()
    return eslesme.group(1) + "[AD_SOYAD_MASKELENDI]"


# Alan başlığı bulunan kişisel bilgileri yerel olarak maskeler.
_ALAN_DESENLERI = [
    (
        "AD_SOYAD",
        re.compile(
            r"^([ \t]*(?:ad[ \t]*soyad[ıi]?|"
            r"ad[ıi][ \t]+soyad[ıi]|"
            r"isim[ \t]+soyisim|full[ \t]+name|"
            r"(?:first|last)[ \t]+name|ad[ıi]?|soyad[ıi]?|(?:soy)?isim|name|surname)[ \t]*:[ \t]*)"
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
        "DOGUM_TARIHI",
        re.compile(
            # Satır ortasında veya iki noktasız: "Doğum Tarihi 01.02.1990", "Doğum Yeri / Yılı: Ankara 1990"
            r"(?<!\w)((?:do[ğg]um[ \t]+(?:tarihi|y[ıi]l[ıi]|yeri)(?:[ \t]*(?:/|ve|-)[ \t]*(?:tarihi|y[ıi]l[ıi]|yeri))?"
            r"|date[ \t]+of[ \t]+birth|birth[ \t]+date)[ \t]*[:–-]?[ \t]*)"
            r"((?:[^\W\d_]{2,20}[ \t,/-]{1,3}){0,2}"
            r"(?:\d{1,2}[./ -](?:\d{1,2}|[^\W\d_]{3,9})[./ -]\d{2,4}|(?:19|20)\d\d(?:[./-]\d{1,2}[./-]\d{1,2})?))(?!\w)",
            re.IGNORECASE,
        ),
    ),
    (
        "DOGUM_YERI",
        re.compile(
            r"^([ \t]*(?:do[ğg]um[ \t]+yeri|place[ \t]+of[ \t]+birth|birthplace)[ \t]*:[ \t]*)([^\r\n|•;]+)",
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
    (
        "ADRES",
        re.compile(
            # Etiketsiz açık adres: sokak sözcüğünden sonra aynı parçada kapı numarası bulunmalıdır.
            r"((?:^|[|•;\t,:])[ \t]*)"
            r"((?:[^\W_]+\.?[ \t]+){1,4}(?:mah(?:allesi)?|cad(?:desi)?|cd|sok(?:ak|a[ğg][ıi])?|sk|bulvar[ıi]|blv)(?![^\W_])\.?"
            r"[^\r\n|•;]{0,60}?(?<!\w)no[ \t]*[:.]?[ \t]*\d[^\r\n|•;]*)",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
    (
        "PASAPORT",
        re.compile(
            r"(?<!\w)((?:pasaport|passport)(?:[ \t]+(?:no|numaras[ıi]|number))?[ \t]*[:.]?[ \t]*)"
            r"([A-Z]{0,2}\d{6,9})(?!\w)",
            re.IGNORECASE,
        ),
    ),
]

# "Tel: 0151 2345678", "Cep Tel.: ...", "Phone (home): ..."; iki noktasız yazımda numara 0 veya + ile başlamalıdır.
_ETIKETLI_TELEFON = re.compile(
    rf"(?<!\w)((?:cep{_BOSLUK}+tel(?:efonu)?|tel(?:efon)?|gsm|cep|mobil|mobile|phone|handy|whatsapp)"
    rf"(?:{_BOSLUK}+(?:telefonu|no|numaras[ıi]|number))?\.?(?:{_BOSLUK}?\([^\W\d_]{{2,12}}\))?"
    rf"(?:{_BOSLUK}*[:.]{_BOSLUK}*|{_BOSLUK}+(?=[+0(])))([+(]?\d(?:(?:{_BOSLUK}|[.()/-]){{0,3}}\d){{6,14}})(?!\w)",
    re.IGNORECASE,
)

# "E-posta: aday @ ornek.test": etiket varsa boşluklu yazım da kesindir.
_ETIKETLI_EPOSTA = re.compile(
    rf"(?<!\w)((?:e-?posta|e-?mail|mail)(?:{_BOSLUK}+adresi)?{_BOSLUK}*:{_BOSLUK}*)([\w.+-]{{1,64}}{_BOSLUK}{{1,2}}@{_BOSLUK}{{0,2}}{_ALAN})",
    re.IGNORECASE,
)

# İşe uygunlukla ilgisi olmayan özel nitelikli ve kişisel bilgiler. Yalnızca CV'de kullanılır: ilan metnindeki
# aynı ifadeler ayrımcı şart olarak ayrıca elenir ve orada görünür kalmalıdır.
_AYRAC = r"[ \t\u00a0]*[:=][ \t\u00a0]*"
_GEVSEK_AYRAC = r"(?:[ \t\u00a0]*[:=–—-][ \t\u00a0]*|[ \t\u00a0]+)"  # "Medeni durum - Evli", tablo hücresi
_MEDENI = r"meden[iî][ \t]+(?:durum|hal)[ıiu]?|marital[ \t]+status|civil[ \t]+status"
_ASKERLIK = r"askerlik(?:[ \t]+(?:durumu|hizmeti|görevi))?|military(?:[ \t]+(?:service|status))?(?:[ \t]+status)?"
_KAN = r"kan[ \t]+grubu|blood[ \t]+(?:type|group)"
_CINSIYET = r"cinsiyet[i]?|gender(?:[ \t]*/[ \t]*sex)?|sex(?:[ \t]*/[ \t]*gender)?"
_OZEL_NITELIKLI = tuple(
    re.compile(rf"(?<!\w)((?:{etiket}){ayrac})({deger})", re.IGNORECASE)
    for etiket, ayrac, deger in (
        # Başka anlama gelmeyen etiketler: iki noktadan sonraki her değer
        (
            rf"{_MEDENI}|{_ASKERLIK}|{_KAN}|uyru[kğ]u?|(?:t\.?c\.?[ \t]+)?vatandaşl[ıi][kğ][ıi]?|nationality|citizenship"
            r"|milliyeti|engel(?:lilik)?[ \t]+durumu|disability(?:[ \t]+status)?|etnik[ \t]+k[öo]ken[i]?|ethnicity"
            r"|dini[ \t]+(?:inan[çc][ıi]?|g[öo]r[üu][şs][üu]?)|mezheb[i]|mezhep|sendika[ \t]+[üu]yeli[ğg]i|[çc]ocuk[ \t]+say[ıi]s[ıi]",
            _AYRAC,
            r"[^\r\n\t|•;,]+",
        ),
        # Ayraçsız veya tireli yazım ve başka anlama gelebilen etiketler: yalnızca bilinen değerler
        (
            _MEDENI,
            _GEVSEK_AYRAC,
            r"(?:evli|bek[aâ]r|boşanmış|dul|nişanlı|married|single|divorced|widowed|engaged)(?:[ \t]*[,/(-]?[ \t]*\d[ \t]*çocuk\w*\)?)?(?!\w)",
        ),
        (
            _ASKERLIK,
            _GEVSEK_AYRAC,
            r"(?:yap[ıi]ld[ıi]|yapt[ıi]|yapmad[ıi]|tamamland[ıi]|tamamlad[ıi]|tecilli|muaf|muafiyet|terhis|bedelli|completed|exempt(?:ed)?|postponed|done)(?!\w)",
        ),
        (_KAN, _GEVSEK_AYRAC, r"(?:0|O|A|B|AB)[ \t]*(?:rh)?[ \t]*(?:\([+-]\)|[+-]|pozitif|negatif|positive|negative)"),
        (
            _CINSIYET,
            _GEVSEK_AYRAC,
            r"(?:kad[ıi]n|erkek|bay|bayan|k[ıi]z|female|male|woman|man|non[ -]?binary|di[ğg]er|other|belirtmek[ \t]+istemiyorum|[KEFM](?=[ \t]*(?:$|[\r\n|•;,/])))(?!\w)",
        ),
        (
            r"din[i]?|religion",
            _AYRAC,
            r"(?:islam|m[üu]sl[üu]man|sünni|alevi|h[ıi]ristiyan|hristiyan|katolik|ortodoks|protestan|musevi|yahudi|budist|hindu|ateist|deist"
            r"|agnostik|muslim|christian|catholic|jewish|buddhist|atheist|agnostic|none|yok)\w*",
        ),
        (r"milliyet", _AYRAC, r"(?:t\.?[ ]?c\.?|türk\w*|turk\w*|alman|german|azer\w*|suriye\w*|syrian|kürt|arap|iran\w*)(?!\w)"),
        (
            r"sa[ğg]l[ıi]k[ \t]+durumu|health(?:[ \t]+status)?",
            _AYRAC,
            r"(?:iyi|sa[ğg]l[ıi]kl[ıi]|yok|engel\w*|(?:kronik|kalp|şeker|astım|alerji|diyabet|epilepsi|good|healthy|none)[^\r\n\t|•;,]*)(?!\w)",
        ),
        (r"boy[ \t]*/[ \t]*kilo|height[ \t]*/[ \t]*weight", _AYRAC, r"\d[\d.,]{1,3}[ \t]*(?:cm|m)?[ \t]*[/-][ \t]*\d{2,3}(?:[ \t]*kg)?"),
        (r"boy(?:um)?|height", _AYRAC, r"(?:1[.,]?\d\d|2[.,]?[01]\d)(?:[ \t]*(?:cm|m))?(?=[ \t]*(?:$|[\r\n|•;,/]))"),
        (r"kilo(?:m)?|weight", _AYRAC, r"(?:[3-9]\d|1\d\d)(?:[ \t]*kg)?(?=[ \t]*(?:$|[\r\n|•;,/]))"),
    )
)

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
            _ad_degistir if etiket == "AD_SOYAD" else lambda m: m.group(1) + f"[{etiket}_MASKELENDI]",
            metin,
        )
    metin = _ETIKETLI_TELEFON.sub(
        lambda m: m.group(1) + "[TELEFON_MASKELENDI]" if _etiketli_telefon_kabul(m.group(2)) else m.group(), metin
    )

    metin = _ETIKETLI_EPOSTA.sub(lambda m: m.group(1) + "[EPOSTA_MASKELENDI]", metin)

    # Kimliği açığa çıkarabilecek profil bağlantılarını maskele.
    for etiket, desen in _PROFIL_DESENLERI:
        metin = desen.sub(f"[{etiket}_MASKELENDI]", metin)

    eslesmeler = []
    desenler = [*((etiket, desen, None) for etiket, desen in _DESENLER), *_EK_DESENLER]
    for oncelik, (etiket, desen, kabul) in enumerate(desenler):
        for eslesme in desen.finditer(metin):
            if kabul is not None and not kabul(metin, eslesme):
                continue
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


def ozel_nitelikli_verileri_maskele(metin: str) -> str:
    """CV'deki "Medeni durum: ...", "Askerlik: ..." gibi etiketli özel bilgileri gizler."""
    for desen in _OZEL_NITELIKLI:
        metin = desen.sub(lambda m: m.group(1) + "[OZEL_BILGI_MASKELENDI]", metin)
    return metin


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
