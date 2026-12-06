"""CV metnini yerel ve ihtiyatlı kurallarla CVYapisi modeline dönüştürür."""

import re
import unicodedata
from itertools import product
from datetime import date, datetime

from core.cv_metin import cv_dosyasindan_metin_cikar
from core.cv_model import (
    CVYapisi,
    EgitimBilgisi,
    GuvenliCVDogrulamaHatasi,
    IsDeneyimi,
    Proje,
    Sertifika,
    cv_yapisi_dogrula,
    guvenli_model_dogrula,
)
from core.kisisel_veri import kisisel_verileri_maskele


_MASKE_ETIKETI = re.compile(
    r"\[(?:TCKN|TELEFON|EPOSTA|IBAN|AD|DOGUM|YAS|MEDENI|ADRES)_MASKELENDI\]",
    re.IGNORECASE,
)
_TAM_TARIH = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{4})$")
_DIL_SEVIYESI = re.compile(
    r"^(.+?)\s*[—–-]\s*(A1|A2|B1|B2|C1|C2|Native|Fluent|Advanced|"
    r"Intermediate|Beginner|Ana dil|İleri|Orta|Başlangıç)$",
    re.IGNORECASE,
)


def _normalize(metin: str) -> str:
    """Başlık ve etiket karşılaştırmalarını büyük/küçük harften bağımsız yapar."""
    duz_metin = unicodedata.normalize("NFKD", metin)
    harfler = "".join(harf for harf in duz_metin if not unicodedata.combining(harf))
    return " ".join(harfler.casefold().replace("ı", "i").split())


_BASLIKLAR = {
    "kisisel bilgiler": "kisisel",
    "kisisel bilgi": "kisisel",
    "hakkimda": "kisisel",
    "profil": "kisisel",
    "profile": "kisisel",
    "personal information": "kisisel",
    "personal details": "kisisel",
    "professional summary": "kisisel",
    "summary": "kisisel",
    "ozet": "kisisel",
    "egitim": "egitim",
    "egitim bilgileri": "egitim",
    "akademik gecmis": "egitim",
    "education": "egitim",
    "education history": "egitim",
    "academic background": "egitim",
    "is deneyimi": "deneyim",
    "is deneyimleri": "deneyim",
    "deneyim": "deneyim",
    "work experience": "deneyim",
    "professional experience": "deneyim",
    "employment history": "deneyim",
    "experience": "deneyim",
    "teknik beceriler": "beceriler",
    "teknik yetkinlikler": "beceriler",
    "beceriler": "beceriler",
    "yetenekler": "beceriler",
    "technical skills": "beceriler",
    "technical competencies": "beceriler",
    "skills": "beceriler",
    "projects": "projeler",
    "selected projects": "projeler",
    "projeler": "projeler",
    "sertifikalar": "sertifikalar",
    "sertifikalar ve egitimler": "sertifikalar",
    "certifications": "sertifikalar",
    "certificates": "sertifikalar",
    "yabanci diller": "diller",
    "diller": "diller",
    "languages": "diller",
    "language skills": "diller",
}


_ALAN_ETIKETLERI = {
    "kisisel": {
        "unvan": "profesyonel_unvan",
        "profesyonel unvan": "profesyonel_unvan",
        "title": "profesyonel_unvan",
        "professional title": "profesyonel_unvan",
        "headline": "profesyonel_unvan",
        "sehir": "konum_sehir",
        "city": "konum_sehir",
        "summary": "profesyonel_ozet",
        "professional summary": "profesyonel_ozet",
        "profesyonel ozet": "profesyonel_ozet",
    },
    "egitim": {
        "kurum": "kurum",
        "universite": "kurum",
        "okul": "kurum",
        "institution": "kurum",
        "university": "kurum",
        "school": "kurum",
        "program": "program",
        "bolum": "program",
        "degree": "derece",
        "derece": "derece",
        "baslangic tarihi": "baslangic_tarihi",
        "start date": "baslangic_tarihi",
        "end date": "bitis_tarihi",
        "bitis tarihi": "bitis_tarihi",
    },
    "deneyim": {
        "kurum": "kurum",
        "sirket": "kurum",
        "company": "kurum",
        "employer": "kurum",
        "pozisyon": "pozisyon",
        "rol": "pozisyon",
        "position": "pozisyon",
        "role": "pozisyon",
        "title": "pozisyon",
        "aciklama": "aciklama",
        "description": "aciklama",
        "responsibilities": "aciklama",
        "baslangic tarihi": "baslangic_tarihi",
        "start date": "baslangic_tarihi",
        "end date": "bitis_tarihi",
        "bitis tarihi": "bitis_tarihi",
    },
    "projeler": {
        "proje": "ad",
        "project": "ad",
        "ad": "ad",
        "name": "ad",
        "aciklama": "aciklama",
        "description": "aciklama",
        "teknolojiler": "teknolojiler",
        "technologies": "teknolojiler",
        "tools": "teknolojiler",
        "baslangic tarihi": "baslangic_tarihi",
        "start date": "baslangic_tarihi",
        "end date": "bitis_tarihi",
        "bitis tarihi": "bitis_tarihi",
    },
    "sertifikalar": {
        "sertifika": "ad",
        "certificate": "ad",
        "certification": "ad",
        "ad": "ad",
        "name": "ad",
        "veren kurum": "veren_kurum",
        "veren": "veren_kurum",
        "issuer": "veren_kurum",
        "issuing organization": "veren_kurum",
        "verilis tarihi": "verilis_tarihi",
        "issue date": "verilis_tarihi",
        "gecerlilik tarihi": "gecerlilik_tarihi",
        "expiry date": "gecerlilik_tarihi",
        "expiration date": "gecerlilik_tarihi",
    },
    "diller": {
        "dil": "dil",
        "language": "dil",
        "seviye": "seviye",
        "level": "seviye",
        "proficiency": "seviye",
    },
}

_ANAHTAR_ALANLARI = {
    "egitim": {"kurum", "program"},
    "deneyim": {"kurum", "pozisyon"},
    "projeler": {"ad"},
    "sertifikalar": {"ad"},
    "diller": {"dil"},
}


# Y1: Kimlik/iletişim etiketleri. Değeri boş ya da bir sonraki satırda olsa bile
# ("Telefon:" + alt satırda numara) bölüm başlığı sayılmaz ve bölümü kapatmaz.
# Bu etiketler hiçbir CV alanına eşlenmez; değerleri okunmaz.
_ATLANACAK_ETIKETLER = {
    "telefon", "tel", "cep", "cep telefonu", "gsm", "e-posta", "eposta", "e-mail",
    "email", "mail", "adres", "address", "ad soyad", "ad soyadi", "adi soyadi",
    "ad-soyad", "soyad", "soyadi", "isim", "isim soyisim", "full name",
    "dogum tarihi", "dogum yeri", "date of birth", "birth date", "yas", "age",
    "cinsiyet", "gender", "medeni durum", "medeni hal", "marital status", "uyruk",
    "nationality", "tc kimlik", "tc kimlik no", "tckn", "iban", "askerlik",
    "askerlik durumu", "military status", "linkedin", "github", "web", "website",
    "web sitesi",
}


# Beceri bölümünde beceri listesi taşıyan etiketler.
_BECERI_ETIKETLERI = {"skills", "technical skills", "beceriler", "teknik beceriler"}


def _degeri_temizle(deger: str) -> str:
    """Maske etiketlerini değerden siler ve kalan boşluk/boş parantezleri toplar.

    Maske etiketleri bölüm ayrıştırması bitene kadar metinde kalır; yalnızca
    alana yazılacak değerden burada silinir (Y1).
    """
    temiz = _MASKE_ETIKETI.sub(" ", deger)
    temiz = re.sub(r"\(\s*\)|\[\s*\]|\{\s*\}", " ", temiz)
    temiz = " ".join(temiz.split())
    temiz = re.sub(r"\s+([,;.:])", r"\1", temiz)
    # Maskeleme sonrası yalnızca noktalama kaldıysa değer boş sayılır.
    return temiz if temiz.strip(" ,;:.'’-") else ""


def _yalniz_maske_mi(satir: str) -> bool:
    """Satır yalnızca maske etiketlerinden (ve noktalamadan) mı oluşuyor?"""
    temiz = satir.strip().lstrip("-*• ")
    return bool(_MASKE_ETIKETI.search(temiz)) and not _degeri_temizle(temiz).strip(" ,;:.")


def _etiketli_satir_mi(satir: str) -> bool:
    """Satırda en az bir `Etiket:` parçası var mı (değeri boş olsa bile)?"""
    return any(
        ayirici and etiket.strip()
        for etiket, ayirici, _ in (parca.partition(":") for parca in satir.split("|"))
    )


def _baslik_bilgisi(satir: str) -> tuple[str | None, str]:
    """Bilinen bir bölüm başlığını ve varsa aynı satırdaki içeriği bulur."""
    temiz = satir.strip().lstrip("-*• ").strip()
    baslik, ayirici, devam = temiz.partition(":")
    bolum = _BASLIKLAR.get(_normalize(baslik if ayirici else temiz))
    return bolum, devam.strip() if bolum and ayirici else ""


def _bilinmeyen_baslik_mi(satir: str, etkin_bolum: str | None) -> bool:
    """Kısa, başlık biçimindeki tanınmayan satırların önceki bölüme sızmasını önler."""
    temiz = satir.strip()
    if not temiz or temiz.startswith(("-", "*", "•")):
        return False
    if ":" in temiz:
        etiket, _, deger = temiz.partition(":")
        # Y1/Y2: Beceri bölümü dışında değeri olan "Etiket: Değer" satırı (değer
        # maske etiketi olsa bile) alan satırıdır, başlık değildir; tanınmıyorsa
        # okuyucular onu yok sayar.
        if deger.strip():
            # Y2-A: Beceri bölümünde değeri dolu bilinmeyen etiket ("Ödüller: …",
            # "Frameworks: …") Y2 öncesindeki gibi bölümü kapatır; böylece altındaki
            # madde işaretli satırlar beceri sayılmaz. Beceri ve kimlik/iletişim
            # etiketleri bölümü kapatmaz.
            normal_etiket = _normalize(etiket)
            return (
                etkin_bolum == "beceriler"
                and normal_etiket not in _BECERI_ETIKETLERI
                and normal_etiket not in _ATLANACAK_ETIKETLER
                and len(etiket.split()) <= 5
            )
        # Y1: Değeri alt satırda olan kimlik/iletişim etiketi bölümü kapatmaz.
        if _normalize(etiket) in _ATLANACAK_ETIKETLER:
            return False
        bilinen_alan = etkin_bolum and _normalize(etiket) in _ALAN_ETIKETLERI.get(etkin_bolum, {})
        return not bilinen_alan and len(etiket.split()) <= 5
    if temiz.endswith((".", "!", "?")) or "," in temiz or ";" in temiz:
        return False
    if _DIL_SEVIYESI.fullmatch(temiz):
        return False
    kelimeler = temiz.split()
    return len(kelimeler) <= 5


# O1: Altındaki etiketsiz metin `profesyonel_ozet` alanına yazılan başlıklar.
# Bunlar `_BASLIKLAR` içinde "kisisel" bölümüne eşlenir; ayrım yalnızca bölüm
# ayırmada yapılır (Y3 `_baslik_bilgisi`/`_BASLIKLAR` kullandığı için onlar
# değiştirilmez). "Profil" ve "Kişisel Bilgiler" bilinçli olarak dışarıdadır.
_OZET_BASLIKLARI = {"summary", "professional summary", "ozet", "hakkimda"}
# Yalnızca tek başına yazıldığında özet başlığı sayılan ek başlık. Aynı satırda
# değerle yazılırsa ("Profesyonel Özet: …") kişisel bilgilerin alan etiketidir.
_YALNIZ_OZET_BASLIKLARI = {"profesyonel ozet"}


def _bolum_basligi(satir: str) -> tuple[str | None, str]:
    """`_baslik_bilgisi` sonucunu özet bölümünü ("ozet") ayırarak döndürür."""
    bolum, ayni_satir_metni = _baslik_bilgisi(satir)
    temiz = satir.strip().lstrip("-*• ").strip()
    etiket, ayirici, deger = temiz.partition(":")
    ad = _normalize(etiket if ayirici else temiz)
    if bolum == "kisisel" and ad in _OZET_BASLIKLARI:
        return "ozet", ayni_satir_metni
    if bolum is None and ad in _YALNIZ_OZET_BASLIKLARI and not deger.strip():
        return "ozet", ""
    return bolum, ayni_satir_metni


def _bolum_alanlari(bolum: str | None) -> dict[str, str]:
    """Bölümün alan etiketleri; özet bölümü kişisel bilgilerin alanlarını kullanır."""
    if bolum == "ozet":
        return _ALAN_ETIKETLERI["kisisel"]
    return _ALAN_ETIKETLERI.get(bolum or "", {})


def _satir_etiketleri(satir: str) -> list[str]:
    """`Etiket: Değer` parçalarının normalize etiketleri (değer boş olsa bile)."""
    return [
        _normalize(etiket)
        for etiket, ayirici, _ in (parca.partition(":") for parca in satir.split("|"))
        if ayirici and etiket.strip()
    ]


def _ayni_satirli_baslik_kabul_edilir_mi(
    satirlar: list[str], sira: int, etkin_bolum: str, hedef_bolum: str
) -> bool:
    """Başka bölümün içindeki "Başlık: içerik" satırı yeni bölüm başlatsın mı? (O2)

    Noktalamaya bakılmaz. Sonraki satırlarda bilinmeyen/iletişim etiketleri ve iki
    bölümde ortak alanlar atlanır; ilk bölüme özgü alan karar verir. Hedef
    Skills/Languages ise ardından gelen madde işaretli satırlar başlık lehine
    kanıttır. Kanıt yoksa satır mevcut bölümde kalır (yanlış bölüme veri
    taşınmaz); yalnızca ortak alan da gelmiyor ve satır yeni paragrafla
    başlıyorsa başlık sayılır.
    """
    mevcut_alanlar = _bolum_alanlari(etkin_bolum)
    hedef_alanlar = _bolum_alanlari(hedef_bolum)
    ortak_alan_var = False
    for sonraki in satirlar[sira + 1:]:
        temiz = sonraki.strip()
        if not temiz or _yalniz_maske_mi(temiz):
            continue
        if _bolum_basligi(temiz)[0] is not None:
            break
        if temiz.startswith(("-", "*", "•")):
            if hedef_bolum in {"beceriler", "diller"}:
                return True
            break
        etiketler = _satir_etiketleri(temiz)
        if not etiketler:
            break
        for etiket in etiketler:
            mevcutta = etiket in mevcut_alanlar
            hedefte = etiket in hedef_alanlar
            if mevcutta and hedefte:
                ortak_alan_var = True
            elif mevcutta:
                return False
            elif hedefte:
                return True
    if ortak_alan_var:
        return False
    return sira == 0 or not satirlar[sira - 1].strip()


def _bolumleri_ayir(metin: str) -> dict[str, list[str]]:
    """Yalnızca bilinen başlıklar altındaki satırları ilgili bölüme toplar."""
    bolumler: dict[str, list[str]] = {}
    etkin_bolum = None
    satirlar = metin.splitlines()

    for sira, satir in enumerate(satirlar):
        bolum, ayni_satir_metni = _bolum_basligi(satir)
        # O2: Başka bölümün içindeki "Başlık: içerik" satırı yeterli yapısal
        # kanıt yoksa mevcut bölümün içeriği olarak kalır.
        if (
            bolum is not None
            and ayni_satir_metni
            and etkin_bolum is not None
            and bolum != etkin_bolum
            and not _ayni_satirli_baslik_kabul_edilir_mi(satirlar, sira, etkin_bolum, bolum)
        ):
            bolum = None
        if bolum is not None:
            etkin_bolum = bolum
            bolumler.setdefault(bolum, [])
            if ayni_satir_metni:
                bolumler[bolum].append(ayni_satir_metni)
            continue

        if not satir.strip():
            if etkin_bolum is not None:
                bolumler[etkin_bolum].append("")
            continue

        # Y1: Yalnızca maske etiketinden oluşan satır (ör. alt satırdaki telefon)
        # ne bölüme eklenir ne de bölümü kapatır.
        if _yalniz_maske_mi(satir):
            continue

        if _bilinmeyen_baslik_mi(satir, "kisisel" if etkin_bolum == "ozet" else etkin_bolum):
            etkin_bolum = None
            continue

        if etkin_bolum is not None and satir.strip():
            bolumler[etkin_bolum].append(satir.strip())

    return bolumler


def _tarihi_oku(deger: str) -> date | None:
    """Yalnızca tam ve açıkça yazılmış tarihleri kabul eder."""
    temiz = deger.strip()
    if not _TAM_TARIH.fullmatch(temiz):
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", temiz):
            return date.fromisoformat(temiz)

        # Sayısal gün/ay biçimlerinde iki bileşen de 12 veya altındaysa
        # tarih DMY ya da MDY okunabilir; tahmin etmek yerine atlıyoruz.
        parcalar = re.split(r"[./-]", temiz)
        gun, ay = int(parcalar[0]), int(parcalar[1])
        if gun <= 12 and ay <= 12:
            return None

        if "." in temiz:
            bicim = "%d.%m.%Y"
        elif "/" in temiz:
            bicim = "%d/%m/%Y"
        else:
            bicim = "%d-%m-%Y"
        return datetime.strptime(temiz, bicim).date()
    except ValueError:
        return None


def _degerleri_oku(satir: str) -> list[tuple[str, str]]:
    """`Etiket: Değer` çiftlerini okur; etiketsiz metni tahminle yorumlamaz."""
    eslesenler = []
    for parca in satir.split("|"):
        etiket, ayirici, deger = parca.partition(":")
        deger = _degeri_temizle(deger)
        if ayirici and deger:
            eslesenler.append((_normalize(etiket.strip()), deger))
    return eslesenler


def _kayitlari_oku(bolum: str, satirlar: list[str]) -> list[dict[str, object]]:
    """Alan etiketleriyle açıkça belirtilmiş kayıtları toplar."""
    etiketler = _ALAN_ETIKETLERI[bolum]
    kayitlar: list[dict[str, object]] = []
    kayit: dict[str, object] = {}

    def kaydi_ekle() -> None:
        nonlocal kayit
        if kayit:
            kayitlar.append(kayit)
            kayit = {}

    for ham_satir in satirlar + [""]:
        satir = ham_satir.strip().lstrip("-*• ").strip()
        if not satir:
            kaydi_ekle()
            continue

        for etiket, deger in _degerleri_oku(satir):
            alan = etiketler.get(etiket)
            if alan is None:
                continue

            if alan in _ANAHTAR_ALANLARI.get(bolum, set()) and alan in kayit:
                kaydi_ekle()

            if alan in {"baslangic_tarihi", "bitis_tarihi", "verilis_tarihi", "gecerlilik_tarihi"}:
                tarih = _tarihi_oku(deger)
                if tarih is not None:
                    kayit[alan] = tarih
            elif alan == "teknolojiler":
                teknolojiler = [parca.strip() for parca in re.split(r"[,;]", deger) if parca.strip()]
                kayit[alan] = teknolojiler
            else:
                kayit[alan] = deger

        if bolum == "diller" and not _etiketli_satir_mi(satir):
            dil_satiri = _degeri_temizle(satir.lstrip("-*• ").strip())
            eslesme = _DIL_SEVIYESI.fullmatch(dil_satiri)
            if eslesme:
                # Her tireli dil satırı ayrı kayıt belirtir; önceki dili koru.
                if "dil" in kayit:
                    kaydi_ekle()
                kayit["dil"] = eslesme.group(1).strip()
                kayit["seviye"] = eslesme.group(2).strip()
            elif ham_satir.strip().startswith(("-", "*", "•")) and dil_satiri:
                kayit["dil"] = dil_satiri

    return kayitlar


def _becerileri_oku(satirlar: list[str]) -> list[dict[str, str]]:
    """Beceri bölümündeki virgül/noktalı virgül listelerini veya madde işaretlerini okur."""
    sonuc = []
    for ham_satir in satirlar:
        madde = ham_satir.strip().lstrip("-*• ").strip()
        if not madde:
            continue

        # Yalnızca etiketli satır veya madde işaretiyle verilen becerileri al.
        etiket, ayirici, deger = madde.partition(":")
        if ayirici and _normalize(etiket) in _BECERI_ETIKETLERI:
            madde = deger.strip()
        elif ayirici and not ham_satir.strip().startswith(("-", "*", "•")):
            # Madde işaretsiz etiketli satır (ör. "E-posta: …") beceri olarak okunmaz.
            continue
        elif not ham_satir.strip().startswith(("-", "*", "•")) and "," not in madde and ";" not in madde:
            continue

        for ad in re.split(r"[,;]", madde):
            ad = ad.strip()
            if ad and not _MASKE_ETIKETI.search(ad):
                sonuc.append({"ad": ad})
    return sonuc


def _kisisel_bilgileri_oku(satirlar: list[str]) -> dict[str, str]:
    """Yalnızca açık etiketli ve hassas olmayan kişisel alt alanları alır."""
    alanlar = _ALAN_ETIKETLERI["kisisel"]
    sonuc = {}
    for satir in satirlar:
        for etiket, deger in _degerleri_oku(satir):
            alan = alanlar.get(etiket)
            if alan is None:
                continue
            if alan == "konum_sehir" and (
                re.search(
                    r"\d|\b(?:sokak|sok|cadde|cad|mahalle|mah|mh|bulvar|blv|"
                    r"street|road|avenue|suite|address|apt|daire|no)\b",
                    deger,
                    re.IGNORECASE,
                )
                or "," in deger
            ):
                continue
            sonuc[alan] = deger
    return sonuc


def _ozet_metnini_oku(satirlar: list[str]) -> str | None:
    """Özet bölümündeki etiketsiz metni tek metinde birleştirir (O1).

    Kişisel bilgi alanı ve kimlik/iletişim etiketi taşıyan satırlar özet metnine
    katılmaz. Maske etiketleri `_degeri_temizle` ile silinir; hiçbir bilgi
    üretilmez.
    """
    kisisel_alanlar = _ALAN_ETIKETLERI["kisisel"]
    parcalar = []
    for satir in satirlar:
        temiz = satir.strip().lstrip("-*• ").strip()
        if not temiz:
            continue
        etiketler = _satir_etiketleri(temiz)
        if any(e in kisisel_alanlar or e in _ATLANACAK_ETIKETLER for e in etiketler):
            continue
        parca = _degeri_temizle(temiz)
        if parca:
            parcalar.append(parca)
    return " ".join(parcalar) or None


def _kisisel_ve_ozet_bilgilerini_oku(bolumler: dict[str, list[str]]) -> dict[str, str]:
    """Kişisel bilgiler ile özet bölümünü birleştirir; açık etiket önceliklidir."""
    ozet_satirlari = bolumler.get("ozet", [])
    sonuc = _kisisel_bilgileri_oku(bolumler.get("kisisel", []) + ozet_satirlari)
    if "profesyonel_ozet" not in sonuc:
        ozet = _ozet_metnini_oku(ozet_satirlari)
        if ozet:
            sonuc["profesyonel_ozet"] = ozet
    return sonuc


# --- Y3: Adayın adı ve hassas özellikler için kontrollü maskeleme ---------
# Bu kurallar yalnızca metin siler; hiçbir bilgi üretmez. Başka kişilerin
# adlarını güvenilir biçimde bulamazlar (bilinen sınır).

# Her yerde kabul edilen açık ad etiketleri.
_AD_ETIKETLERI_KESIN = {
    "ad soyad",
    "ad soyadi",
    "adi soyadi",
    "ad-soyad",
    "isim soyisim",
    "full name",
}
# "Name"/"İsim" proje veya sertifika adı da olabilir; yalnızca kişisel
# bölümde ya da ilk başlıktan önce kabul edilir.
_AD_ETIKETLERI_GENEL = {"isim", "name"}
_AD_PARCASI = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
_TURKCE_I_SINIFI = "[iİıI]"

_DOGUM = re.compile(
    r"(?<!\w)(?:"
    r"(?:19|20)\d{2}\s*(?:['’]\s*(?:te|ta|de|da))?\s*(?:yılında\s+)?"
    r"(?:doğumlu(?:yum)?|doğdum)"
    r"|doğum\s+(?:tarihi|yılı)\s*[:\-]?\s*"
    r"(?:\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d{2}|(?:19|20)\d{2}-\d{2}-\d{2}|(?:19|20)\d{2})"
    r"|born\s+(?:in|on)\s+(?:19|20)\d{2}"
    r")(?!\w)",
    re.IGNORECASE,
)
_YAS = re.compile(
    r"(?<!\w)\d{1,3}\s*(?:yaşında(?:yım)?|years?\s+old)(?!\w)", re.IGNORECASE
)
_MEDENI = re.compile(
    r"(?<!\w)(?:evli|bekar|bekâr|boşanmış|dul|married|divorced)(?!\w)",
    re.IGNORECASE,
)
# Güçlü adres terimleri: kısaltmalar yalnızca noktalı biçimde (ör. "CAD"
# yazılım adıyla karışmasın diye "cad" tek başına alınmaz).
_ADRES_TERIMI = re.compile(
    r"(?:mah\.|mahallesi|mh\.|cad\.|caddesi|cd\.|sok\.|sokak|sokağı|sk\.|blv\.|bulvarı)",
    re.IGNORECASE,
)
_ADRES_SAYI = re.compile(r"\d+[a-zA-Z]?(?:/\d+[a-zA-Z]?)?(?:['’][^\W\d_]+)?")
_ADRES_GOSTERGE = re.compile(r"(?:no|daire|kat)[:.]?", re.IGNORECASE)
_ADRES_GOSTERGE_SAYILI = re.compile(
    r"(?:no|daire|kat)[:.]?\d+[a-zA-Z]?(?:/\d+[a-zA-Z]?)?(?:['’][^\W\d_]+)?",
    re.IGNORECASE,
)
# Sokak/mahalle adı olabilecek kelime: büyük harfle başlar, yalnızca harf ve
# tire içerir. Ek almış kelimeler ("Kadıköy'de") ad sayılmaz.
_ADRES_AD_KELIMESI = re.compile(r"[^\W\d_][^\W\d_-]*(?:-[^\W\d_]+)*")
_ADRES_YALIN_SAYI = re.compile(r"\d+[a-zA-Z]?")
_POSTA_KODU = re.compile(r"\d{5}")
# "İlçe/İl" biçimi (ör. "Kadıköy/İstanbul").
_ILCE_IL = re.compile(r"[^\W\d_]+/[^\W\d_]+")
# Büyük harfle başlasa da sokak adı olmayan, cümle başında sık görülen kelimeler.
_ADRES_DISI_KELIMELER = {
    "ben", "biz", "sen", "siz", "o", "onlar", "bu", "su", "bunlar",
    "adres", "adresim", "adresi", "ev", "evim", "ikamet", "ikametgah",
    "bugun", "dun", "halen", "simdi", "suan", "eskiden", "onceden",
    "ayrica", "ancak", "fakat", "ve", "ile", "icin", "daha", "sonra",
    "address", "i", "my", "we", "our", "the", "at", "in", "on", "home",
}
_ADRES_AD_AZAMI = 4

# Türkiye il ve ilçe adları: 81 il, 922 adlı ilçe (51 "Merkez" ilçe ad taşımadığı
# için listede yok).
# Veri kaynağı: T.C. İçişleri Bakanlığı e-İçişleri "Mülki İdari Bölümler" sayfası
#   (https://www.e-icisleri.gov.tr/Anasayfa/MulkiIdariBolumleri.aspx) verisinin
#   26.09.2023 tarihli derlemesi: github.com/mertmtn/CityDistrictJSONAPI.
# Çapraz kontrol: bağımsız ikinci derleme
#   github.com/hsndmr/turkiye-city-county-district-neighborhood (81 il / 973 ilçe,
#   "Merkez" ilçeler dahil). İki kaynak il il birebir karşılaştırıldı (04.12.2026);
#   tek fark Ankara'daki "AMAK" yazım hatasıdır, doğrusu "MAMAK" alındı.
# Sayı kontrolü: Bakanlık envanteri 81 il / 922 ilçe (ikincil yayınlarla, 04.12.2026).
#   Bakanlık sayfasına otomatik erişilemediği için ad ad karşılaştırma yapılamadı.
# Elle veya tahminle ad eklenmedi.
_IL_ILCE: dict[str, tuple[str, ...]] = {
    "ADANA": (
        "ALADAĞ", "CEYHAN", "FEKE", "KARATAŞ", "KARAİSALI", "KOZAN", "POZANTI",
        "SARIÇAM", "SAİMBEYLİ", "SEYHAN", "TUFANBEYLİ", "YUMURTALIK", "YÜREĞİR",
        "ÇUKUROVA", "İMAMOĞLU",
    ),
    "ADIYAMAN": (
        "BESNİ", "GERGER", "GÖLBAŞI", "KAHTA", "SAMSAT", "SİNCİK", "TUT", "ÇELİKHAN",
    ),
    "AFYONKARAHİSAR": (
        "BAYAT", "BAŞMAKÇI", "BOLVADİN", "DAZKIRI", "DİNAR", "EMİRDAĞ", "EVCİLER",
        "HOCALAR", "KIZILÖREN", "SANDIKLI", "SULTANDAĞI", "SİNANPAŞA", "ÇAY",
        "ÇOBANLAR", "İHSANİYE", "İSCEHİSAR", "ŞUHUT",
    ),
    "AĞRI": (
        "DOĞUBAYAZIT", "DİYADİN", "ELEŞKİRT", "HAMUR", "PATNOS", "TAŞLIÇAY", "TUTAK",
    ),
    "AKSARAY": (
        "AĞAÇÖREN", "ESKİL", "GÜLAĞAÇ", "GÜZELYURT", "ORTAKÖY", "SARIYAHŞİ",
        "SULTANHANI",
    ),
    "AMASYA": (
        "GÖYNÜCEK", "GÜMÜŞHACIKÖY", "HAMAMÖZÜ", "MERZİFON", "SULUOVA", "TAŞOVA",
    ),
    "ANKARA": (
        "AKYURT", "ALTINDAĞ", "AYAŞ", "BALA", "BEYPAZARI", "ELMADAĞ", "ETİMESGUT",
        "EVREN", "GÖLBAŞI", "GÜDÜL", "HAYMANA", "KAHRAMANKAZAN", "KALECİK", "KEÇİÖREN",
        "KIZILCAHAMAM", "MAMAK", "NALLIHAN", "POLATLI", "PURSAKLAR", "SİNCAN",
        "YENİMAHALLE", "ÇAMLIDERE", "ÇANKAYA", "ÇUBUK", "ŞEREFLİKOÇHİSAR",
    ),
    "ANTALYA": (
        "AKSEKİ", "AKSU", "ALANYA", "DEMRE", "DÖŞEMEALTI", "ELMALI", "FİNİKE",
        "GAZİPAŞA", "GÜNDOĞMUŞ", "KAŞ", "KEMER", "KEPEZ", "KONYAALTI", "KORKUTELİ",
        "KUMLUCA", "MANAVGAT", "MURATPAŞA", "SERİK", "İBRADI",
    ),
    "ARDAHAN": (
        "DAMAL", "GÖLE", "HANAK", "POSOF", "ÇILDIR",
    ),
    "ARTVİN": (
        "ARDANUÇ", "ARHAVİ", "BORÇKA", "HOPA", "KEMALPAŞA", "MURGUL", "YUSUFELİ",
        "ŞAVŞAT",
    ),
    "AYDIN": (
        "BOZDOĞAN", "BUHARKENT", "DİDİM", "EFELER", "GERMENCİK", "KARACASU", "KARPUZLU",
        "KOÇARLI", "KUYUCAK", "KUŞADASI", "KÖŞK", "NAZİLLİ", "SULTANHİSAR", "SÖKE",
        "YENİPAZAR", "ÇİNE", "İNCİRLİOVA",
    ),
    "BALIKESİR": (
        "ALTIEYLÜL", "AYVALIK", "BALYA", "BANDIRMA", "BURHANİYE", "BİGADİÇ",
        "DURSUNBEY", "EDREMİT", "ERDEK", "GÖMEÇ", "GÖNEN", "HAVRAN", "KARESİ", "KEPSUT",
        "MANYAS", "MARMARA", "SAVAŞTEPE", "SINDIRGI", "SUSURLUK", "İVRİNDİ",
    ),
    "BARTIN": (
        "AMASRA", "KURUCAŞİLE", "ULUS",
    ),
    "BATMAN": (
        "BEŞİRİ", "GERCÜŞ", "HASANKEYF", "KOZLUK", "SASON",
    ),
    "BAYBURT": (
        "AYDINTEPE", "DEMİRÖZÜ",
    ),
    "BİLECİK": (
        "BOZÜYÜK", "GÖLPAZARI", "OSMANELİ", "PAZARYERİ", "SÖĞÜT", "YENİPAZAR",
        "İNHİSAR",
    ),
    "BİNGÖL": (
        "ADAKLI", "GENÇ", "KARLIOVA", "KİĞI", "SOLHAN", "YAYLADERE", "YEDİSU",
    ),
    "BİTLİS": (
        "ADİLCEVAZ", "AHLAT", "GÜROYMAK", "HİZAN", "MUTKİ", "TATVAN",
    ),
    "BOLU": (
        "DÖRTDİVAN", "GEREDE", "GÖYNÜK", "KIBRISCIK", "MENGEN", "MUDURNU", "SEBEN",
        "YENİÇAĞA",
    ),
    "BURDUR": (
        "ALTINYAYLA", "AĞLASUN", "BUCAK", "GÖLHİSAR", "KARAMANLI", "KEMER", "TEFENNİ",
        "YEŞİLOVA", "ÇAVDIR", "ÇELTİKÇİ",
    ),
    "BURSA": (
        "BÜYÜKORHAN", "GEMLİK", "GÜRSU", "HARMANCIK", "KARACABEY", "KELES", "KESTEL",
        "MUDANYA", "MUSTAFAKEMALPAŞA", "NİLÜFER", "ORHANELİ", "ORHANGAZİ", "OSMANGAZİ",
        "YENİŞEHİR", "YILDIRIM", "İNEGÖL", "İZNİK",
    ),
    "ÇANAKKALE": (
        "AYVACIK", "BAYRAMİÇ", "BOZCAADA", "BİGA", "ECEABAT", "EZİNE", "GELİBOLU",
        "GÖKÇEADA", "LAPSEKİ", "YENİCE", "ÇAN",
    ),
    "ÇANKIRI": (
        "ATKARACALAR", "BAYRAMÖREN", "ELDİVAN", "ILGAZ", "KIZILIRMAK", "KORGUN",
        "KURŞUNLU", "ORTA", "YAPRAKLI", "ÇERKEŞ", "ŞABANÖZÜ",
    ),
    "ÇORUM": (
        "ALACA", "BAYAT", "BOĞAZKALE", "DODURGA", "KARGI", "LAÇİN", "MECİTÖZÜ",
        "ORTAKÖY", "OSMANCIK", "OĞUZLAR", "SUNGURLU", "UĞURLUDAĞ", "İSKİLİP",
    ),
    "DENİZLİ": (
        "ACIPAYAM", "BABADAĞ", "BAKLAN", "BEKİLLİ", "BEYAĞAÇ", "BOZKURT", "BULDAN",
        "GÜNEY", "HONAZ", "KALE", "MERKEZEFENDİ", "PAMUKKALE", "SARAYKÖY", "SERİNHİSAR",
        "TAVAS", "ÇAL", "ÇAMELİ", "ÇARDAK", "ÇİVRİL",
    ),
    "DİYARBAKIR": (
        "BAĞLAR", "BİSMİL", "DİCLE", "ERGANİ", "EĞİL", "HANİ", "HAZRO", "KAYAPINAR",
        "KOCAKÖY", "KULP", "LİCE", "SUR", "SİLVAN", "YENİŞEHİR", "ÇERMİK", "ÇINAR",
        "ÇÜNGÜŞ",
    ),
    "DÜZCE": (
        "AKÇAKOCA", "CUMAYERİ", "GÖLYAKA", "GÜMÜŞOVA", "KAYNAŞLI", "YIĞILCA", "ÇİLİMLİ",
    ),
    "EDİRNE": (
        "ENEZ", "HAVSA", "KEŞAN", "LALAPAŞA", "MERİÇ", "SÜLOĞLU", "UZUNKÖPRÜ", "İPSALA",
    ),
    "ELAZIĞ": (
        "ALACAKAYA", "ARICAK", "AĞIN", "BASKİL", "KARAKOÇAN", "KEBAN", "KOVANCILAR",
        "MADEN", "PALU", "SİVRİCE",
    ),
    "ERZİNCAN": (
        "KEMAH", "KEMALİYE", "OTLUKBELİ", "REFAHİYE", "TERCAN", "ÇAYIRLI", "ÜZÜMLÜ",
        "İLİÇ",
    ),
    "ERZURUM": (
        "AZİZİYE", "AŞKALE", "HINIS", "HORASAN", "KARAYAZI", "KARAÇOBAN", "KÖPRÜKÖY",
        "NARMAN", "OLTU", "OLUR", "PALANDÖKEN", "PASİNLER", "PAZARYOLU", "TEKMAN",
        "TORTUM", "UZUNDERE", "YAKUTİYE", "ÇAT", "İSPİR", "ŞENKAYA",
    ),
    "ESKİŞEHİR": (
        "ALPU", "BEYLİKOVA", "GÜNYÜZÜ", "HAN", "MAHMUDİYE", "MİHALGAZİ", "MİHALIÇÇIK",
        "ODUNPAZARI", "SARICAKAYA", "SEYİTGAZİ", "SİVRİHİSAR", "TEPEBAŞI", "ÇİFTELER",
        "İNÖNÜ",
    ),
    "GAZİANTEP": (
        "ARABAN", "KARKAMIŞ", "NURDAĞI", "NİZİP", "OĞUZELİ", "YAVUZELİ", "İSLAHİYE",
        "ŞAHİNBEY", "ŞEHİTKAMİL",
    ),
    "GİRESUN": (
        "ALUCRA", "BULANCAK", "DERELİ", "DOĞANKENT", "ESPİYE", "EYNESİL", "GÖRELE",
        "GÜCE", "KEŞAP", "PİRAZİZ", "TİREBOLU", "YAĞLIDERE", "ÇAMOLUK", "ÇANAKÇI",
        "ŞEBİNKARAHİSAR",
    ),
    "GÜMÜŞHANE": (
        "KELKİT", "KÖSE", "KÜRTÜN", "TORUL", "ŞİRAN",
    ),
    "HAKKARİ": (
        "DERECİK", "YÜKSEKOVA", "ÇUKURCA", "ŞEMDİNLİ",
    ),
    "HATAY": (
        "ALTINÖZÜ", "ANTAKYA", "ARSUZ", "BELEN", "DEFNE", "DÖRTYOL", "ERZİN", "HASSA",
        "KIRIKHAN", "KUMLU", "PAYAS", "REYHANLI", "SAMANDAĞ", "YAYLADAĞI", "İSKENDERUN",
    ),
    "IĞDIR": (
        "ARALIK", "KARAKOYUNLU", "TUZLUCA",
    ),
    "ISPARTA": (
        "AKSU", "ATABEY", "EĞİRDİR", "GELENDOST", "GÖNEN", "KEÇİBORLU", "SENİRKENT",
        "SÜTÇÜLER", "ULUBORLU", "YALVAÇ", "YENİŞARBADEMLİ", "ŞARKİKARAAĞAÇ",
    ),
    "İSTANBUL": (
        "ADALAR", "ARNAVUTKÖY", "ATAŞEHİR", "AVCILAR", "BAHÇELİEVLER", "BAKIRKÖY",
        "BAYRAMPAŞA", "BAĞCILAR", "BAŞAKŞEHİR", "BEYKOZ", "BEYLİKDÜZÜ", "BEYOĞLU",
        "BEŞİKTAŞ", "BÜYÜKÇEKMECE", "ESENLER", "ESENYURT", "EYÜPSULTAN", "FATİH",
        "GAZİOSMANPAŞA", "GÜNGÖREN", "KADIKÖY", "KARTAL", "KAĞITHANE", "KÜÇÜKÇEKMECE",
        "MALTEPE", "PENDİK", "SANCAKTEPE", "SARIYER", "SULTANBEYLİ", "SULTANGAZİ",
        "SİLİVRİ", "TUZLA", "ZEYTİNBURNU", "ÇATALCA", "ÇEKMEKÖY", "ÜMRANİYE", "ÜSKÜDAR",
        "ŞİLE", "ŞİŞLİ",
    ),
    "İZMİR": (
        "ALİAĞA", "BALÇOVA", "BAYINDIR", "BAYRAKLI", "BERGAMA", "BEYDAĞ", "BORNOVA",
        "BUCA", "DİKİLİ", "FOÇA", "GAZİEMİR", "GÜZELBAHÇE", "KARABAĞLAR", "KARABURUN",
        "KARŞIYAKA", "KEMALPAŞA", "KINIK", "KONAK", "KİRAZ", "MENDERES", "MENEMEN",
        "NARLIDERE", "SEFERİHİSAR", "SELÇUK", "TORBALI", "TİRE", "URLA", "ÇEŞME",
        "ÇİĞLİ", "ÖDEMİŞ",
    ),
    "KAHRAMANMARAŞ": (
        "AFŞİN", "ANDIRIN", "DULKADİROĞLU", "EKİNÖZÜ", "ELBİSTAN", "GÖKSUN", "NURHAK",
        "ONİKİŞUBAT", "PAZARCIK", "TÜRKOĞLU", "ÇAĞLAYANCERİT",
    ),
    "KARABÜK": (
        "EFLANİ", "ESKİPAZAR", "OVACIK", "SAFRANBOLU", "YENİCE",
    ),
    "KARAMAN": (
        "AYRANCI", "BAŞYAYLA", "ERMENEK", "KAZIMKARABEKİR", "SARIVELİLER",
    ),
    "KARS": (
        "AKYAKA", "ARPAÇAY", "DİGOR", "KAĞIZMAN", "SARIKAMIŞ", "SELİM", "SUSUZ",
    ),
    "KASTAMONU": (
        "ABANA", "ARAÇ", "AZDAVAY", "AĞLI", "BOZKURT", "CİDE", "DADAY", "DEVREKANİ",
        "DOĞANYURT", "HANÖNÜ", "KÜRE", "PINARBAŞI", "SEYDİLER", "TAŞKÖPRÜ", "TOSYA",
        "ÇATALZEYTİN", "İHSANGAZİ", "İNEBOLU", "ŞENPAZAR",
    ),
    "KAYSERİ": (
        "AKKIŞLA", "BÜNYAN", "DEVELİ", "FELAHİYE", "HACILAR", "KOCASİNAN", "MELİKGAZİ",
        "PINARBAŞI", "SARIOĞLAN", "SARIZ", "TALAS", "TOMARZA", "YAHYALI", "YEŞİLHİSAR",
        "ÖZVATAN", "İNCESU",
    ),
    "KIRIKKALE": (
        "BAHŞILI", "BALIŞEYH", "DELİCE", "KARAKEÇİLİ", "KESKİN", "SULAKYURT",
        "YAHŞİHAN", "ÇELEBİ",
    ),
    "KIRKLARELİ": (
        "BABAESKİ", "DEMİRKÖY", "KOFÇAZ", "LÜLEBURGAZ", "PEHLİVANKÖY", "PINARHİSAR",
        "VİZE",
    ),
    "KIRŞEHİR": (
        "AKPINAR", "AKÇAKENT", "BOZTEPE", "KAMAN", "MUCUR", "ÇİÇEKDAĞI",
    ),
    "KİLİS": (
        "ELBEYLİ", "MUSABEYLİ", "POLATELİ",
    ),
    "KOCAELİ": (
        "BAŞİSKELE", "DARICA", "DERİNCE", "DİLOVASI", "GEBZE", "GÖLCÜK", "KANDIRA",
        "KARAMÜRSEL", "KARTEPE", "KÖRFEZ", "ÇAYIROVA", "İZMİT",
    ),
    "KONYA": (
        "AHIRLI", "AKÖREN", "AKŞEHİR", "ALTINEKİN", "BEYŞEHİR", "BOZKIR", "CİHANBEYLİ",
        "DERBENT", "DEREBUCAK", "DOĞANHİSAR", "EMİRGAZİ", "EREĞLİ", "GÜNEYSINIR",
        "HADİM", "HALKAPINAR", "HÜYÜK", "ILGIN", "KADINHANI", "KARAPINAR", "KARATAY",
        "KULU", "MERAM", "SARAYÖNÜ", "SELÇUKLU", "SEYDİŞEHİR", "TAŞKENT", "TUZLUKÇU",
        "YALIHÜYÜK", "YUNAK", "ÇELTİK", "ÇUMRA",
    ),
    "KÜTAHYA": (
        "ALTINTAŞ", "ASLANAPA", "DOMANİÇ", "DUMLUPINAR", "EMET", "GEDİZ", "HİSARCIK",
        "PAZARLAR", "SİMAV", "TAVŞANLI", "ÇAVDARHİSAR", "ŞAPHANE",
    ),
    "MALATYA": (
        "AKÇADAĞ", "ARAPGİR", "ARGUVAN", "BATTALGAZİ", "DARENDE", "DOĞANYOL",
        "DOĞANŞEHİR", "HEKİMHAN", "KALE", "KULUNCAK", "PÜTÜRGE", "YAZIHAN", "YEŞİLYURT",
    ),
    "MANİSA": (
        "AHMETLİ", "AKHİSAR", "ALAŞEHİR", "DEMİRCİ", "GÖLMARMARA", "GÖRDES", "KIRKAĞAÇ",
        "KULA", "KÖPRÜBAŞI", "SALİHLİ", "SARIGÖL", "SARUHANLI", "SELENDİ", "SOMA",
        "TURGUTLU", "YUNUSEMRE", "ŞEHZADELER",
    ),
    "MARDİN": (
        "ARTUKLU", "DARGEÇİT", "DERİK", "KIZILTEPE", "MAZIDAĞI", "MİDYAT", "NUSAYBİN",
        "SAVUR", "YEŞİLLİ", "ÖMERLİ",
    ),
    "MERSİN": (
        "AKDENİZ", "ANAMUR", "AYDINCIK", "BOZYAZI", "ERDEMLİ", "GÜLNAR", "MEZİTLİ",
        "MUT", "SİLİFKE", "TARSUS", "TOROSLAR", "YENİŞEHİR", "ÇAMLIYAYLA",
    ),
    "MUĞLA": (
        "BODRUM", "DALAMAN", "DATÇA", "FETHİYE", "KAVAKLIDERE", "KÖYCEĞİZ", "MARMARİS",
        "MENTEŞE", "MİLAS", "ORTACA", "SEYDİKEMER", "ULA", "YATAĞAN",
    ),
    "MUŞ": (
        "BULANIK", "HASKÖY", "KORKUT", "MALAZGİRT", "VARTO",
    ),
    "NEVŞEHİR": (
        "ACIGÖL", "AVANOS", "DERİNKUYU", "GÜLŞEHİR", "HACIBEKTAŞ", "KOZAKLI", "ÜRGÜP",
    ),
    "NİĞDE": (
        "ALTUNHİSAR", "BOR", "ULUKIŞLA", "ÇAMARDI", "ÇİFTLİK",
    ),
    "ORDU": (
        "AKKUŞ", "ALTINORDU", "AYBASTI", "FATSA", "GÖLKÖY", "GÜLYALI", "GÜRGENTEPE",
        "KABADÜZ", "KABATAŞ", "KORGAN", "KUMRU", "MESUDİYE", "PERŞEMBE", "ULUBEY",
        "ÇAMAŞ", "ÇATALPINAR", "ÇAYBAŞI", "ÜNYE", "İKİZCE",
    ),
    "OSMANİYE": (
        "BAHÇE", "DÜZİÇİ", "HASANBEYLİ", "KADİRLİ", "SUMBAS", "TOPRAKKALE",
    ),
    "RİZE": (
        "ARDEŞEN", "DEREPAZARI", "FINDIKLI", "GÜNEYSU", "HEMŞİN", "KALKANDERE", "PAZAR",
        "ÇAMLIHEMŞİN", "ÇAYELİ", "İKİZDERE", "İYİDERE",
    ),
    "SAKARYA": (
        "ADAPAZARI", "AKYAZI", "ARİFİYE", "ERENLER", "FERİZLİ", "GEYVE", "HENDEK",
        "KARAPÜRÇEK", "KARASU", "KAYNARCA", "KOCAALİ", "PAMUKOVA", "SAPANCA",
        "SERDİVAN", "SÖĞÜTLÜ", "TARAKLI",
    ),
    "SAMSUN": (
        "19 MAYIS", "ALAÇAM", "ASARCIK", "ATAKUM", "AYVACIK", "BAFRA", "CANİK", "HAVZA",
        "KAVAK", "LADİK", "SALIPAZARI", "TEKKEKÖY", "TERME", "VEZİRKÖPRÜ", "YAKAKENT",
        "ÇARŞAMBA", "İLKADIM",
    ),
    "SİİRT": (
        "BAYKAN", "ERUH", "KURTALAN", "PERVARİ", "TİLLO", "ŞİRVAN",
    ),
    "SİNOP": (
        "AYANCIK", "BOYABAT", "DURAĞAN", "DİKMEN", "ERFELEK", "GERZE", "SARAYDÜZÜ",
        "TÜRKELİ",
    ),
    "SİVAS": (
        "AKINCILAR", "ALTINYAYLA", "DOĞANŞAR", "DİVRİĞİ", "GEMEREK", "GÖLOVA", "GÜRÜN",
        "HAFİK", "KANGAL", "KOYULHİSAR", "SUŞEHRİ", "ULAŞ", "YILDIZELİ", "ZARA",
        "İMRANLI", "ŞARKIŞLA",
    ),
    "ŞANLIURFA": (
        "AKÇAKALE", "BOZOVA", "BİRECİK", "CEYLANPINAR", "EYYÜBİYE", "HALFETİ",
        "HALİLİYE", "HARRAN", "HİLVAN", "KARAKÖPRÜ", "SURUÇ", "SİVEREK", "VİRANŞEHİR",
    ),
    "ŞIRNAK": (
        "BEYTÜŞŞEBAP", "CİZRE", "GÜÇLÜKONAK", "SİLOPİ", "ULUDERE", "İDİL",
    ),
    "TEKİRDAĞ": (
        "ERGENE", "HAYRABOLU", "KAPAKLI", "MALKARA", "MARMARAEREĞLİSİ", "MURATLI",
        "SARAY", "SÜLEYMANPAŞA", "ÇERKEZKÖY", "ÇORLU", "ŞARKÖY",
    ),
    "TOKAT": (
        "ALMUS", "ARTOVA", "BAŞÇİFTLİK", "ERBAA", "NİKSAR", "PAZAR", "REŞADİYE",
        "SULUSARAY", "TURHAL", "YEŞİLYURT", "ZİLE",
    ),
    "TRABZON": (
        "AKÇAABAT", "ARAKLI", "ARSİN", "BEŞİKDÜZÜ", "DERNEKPAZARI", "DÜZKÖY", "HAYRAT",
        "KÖPRÜBAŞI", "MAÇKA", "OF", "ORTAHİSAR", "SÜRMENE", "TONYA", "VAKFIKEBİR",
        "YOMRA", "ÇARŞIBAŞI", "ÇAYKARA", "ŞALPAZARI",
    ),
    "TUNCELİ": (
        "HOZAT", "MAZGİRT", "NAZIMİYE", "OVACIK", "PERTEK", "PÜLÜMÜR", "ÇEMİŞGEZEK",
    ),
    "UŞAK": (
        "BANAZ", "EŞME", "KARAHALLI", "SİVASLI", "ULUBEY",
    ),
    "VAN": (
        "BAHÇESARAY", "BAŞKALE", "EDREMİT", "ERCİŞ", "GEVAŞ", "GÜRPINAR", "MURADİYE",
        "SARAY", "TUŞBA", "ÇALDIRAN", "ÇATAK", "ÖZALP", "İPEKYOLU",
    ),
    "YALOVA": (
        "ALTINOVA", "ARMUTLU", "TERMAL", "ÇINARCIK", "ÇİFTLİKKÖY",
    ),
    "YOZGAT": (
        "AKDAĞMADENİ", "AYDINCIK", "BOĞAZLIYAN", "KADIŞEHRİ", "SARAYKENT", "SARIKAYA",
        "SORGUN", "YENİFAKILI", "YERKÖY", "ÇANDIR", "ÇAYIRALAN", "ÇEKEREK", "ŞEFAATLİ",
    ),
    "ZONGULDAK": (
        "ALAPLI", "DEVREK", "EREĞLİ", "GÖKÇEBEY", "KOZLU", "KİLİMLİ", "ÇAYCUMA",
    ),
}


def _tr_kucuk(metin: str) -> str:
    """Türkçe kurallarıyla küçük harfe çevirir; Ç/Ş/Ğ/Ö/Ü/ı harflerini korur."""
    return unicodedata.normalize("NFC", metin).replace("I", "ı").replace("İ", "i").lower()


# Türkçe karakterleri korunmuş yer adları ("çan" ve "can" ayrı kelimelerdir).
_YER_ADLARI_TR = frozenset(
    {_tr_kucuk(il) for il in _IL_ILCE}
    | {_tr_kucuk(ilce) for ilceler in _IL_ILCE.values() for ilce in ilceler}
)

_ASCII_KARSILIK = str.maketrans("çşğöüı", "csgoui")
_TURKCE_OZEL_HARFLER = frozenset("çşğöüı")


def _ascii_takma_adlari() -> dict[str, str]:
    """Yalnızca kontrollü ASCII takma adları üretir (ör. "kadikoy" -> "kadıköy").

    Bir takma ad yalnızca şu durumda oluşturulur: yer adında en az iki Türkçe'ye
    özgü harf vardır (tek harf farkıyla "Çan"/"Can", "Çay"/"Cay" gibi farklı
    gerçek kelimeler birbirine dönüşmesin diye), takma ad tek bir yer adına
    karşılık gelir ve hiçbir gerçek yer adıyla aynı değildir.
    """
    adaylar: dict[str, set[str]] = {}
    for ad in _YER_ADLARI_TR:
        if sum(harf in _TURKCE_OZEL_HARFLER for harf in ad) >= 2:
            adaylar.setdefault(ad.translate(_ASCII_KARSILIK), set()).add(ad)
    return {
        takma: next(iter(adlar))
        for takma, adlar in adaylar.items()
        if len(adlar) == 1 and takma not in _YER_ADLARI_TR
    }


_YER_ASCII_TAKMA = _ascii_takma_adlari()


def _tr_anahtar_adaylari(kelime: str) -> set[str]:
    """Kelimenin Türkçe küçük harf karşılıkları.

    Büyük "I" ASCII yazımda hem "I" hem "İ" yerine kullanılabildiği için iki
    olasılık da denenir ("AYDIN" -> "aydın", "Istanbul" -> "istanbul").
    Küçük "i" ve "ı" ise ayrı harfler olarak korunur.
    """
    kelime = unicodedata.normalize("NFC", kelime)
    if kelime.count("I") > 4:
        return {_tr_kucuk(kelime)}
    secenekler = [("ı", "i") if harf == "I" else (_tr_kucuk(harf),) for harf in kelime]
    return {"".join(parca) for parca in product(*secenekler)}


def _jeton_cekirdegi(jeton: re.Match) -> str:
    """Jetonun sondaki virgül/noktalı virgül/nokta işaretleri atılmış hali."""
    return jeton.group().rstrip(",;.")


def _adres_adi_mi(jeton: re.Match) -> bool:
    """Jeton sokak/mahalle adının bir parçası olabilir mi (ör. 'Mustafa', '1234')?"""
    metin = jeton.group()
    if metin[-1:] in ",;:.!?":
        return False
    if _ADRES_YALIN_SAYI.fullmatch(metin):
        return True
    return (
        metin[:1].isupper()
        and _ADRES_AD_KELIMESI.fullmatch(metin) is not None
        and _normalize(metin) not in _ADRES_DISI_KELIMELER
    )


def _adres_baslangici(jetonlar: list[re.Match], i: int) -> int:
    """Adres terimin solundaki çok kelimeli adı ve adres zincirini kapsayan başlangıç."""
    baslangic = i
    k = i - 1
    ad_sayisi = 0
    while k >= 0:
        jeton = jetonlar[k]
        if ad_sayisi and _ADRES_TERIMI.fullmatch(jeton.group()):
            # Zincir: "Moda Mah. Bahariye Cd." gibi bir önceki adres terimi.
            baslangic = k
            ad_sayisi = 0
        elif ad_sayisi < _ADRES_AD_AZAMI and _adres_adi_mi(jeton):
            baslangic = k
            ad_sayisi += 1
        else:
            break
        k -= 1
    return baslangic


def _dogrulanmis_yer_adi_mi(kelime: str) -> bool:
    """Kelime büyük harfle başlıyor ve doğrulanmış il/ilçe listesinde mi?

    Eşleştirme Türkçe karakterleri korur. ASCII yazım yalnızca kontrollü takma
    ad tablosu (`_YER_ASCII_TAKMA`) üzerinden kabul edilir.
    """
    if not (kelime[:1].isupper() and _ADRES_AD_KELIMESI.fullmatch(kelime)):
        return False
    if _tr_anahtar_adaylari(kelime) & _YER_ADLARI_TR:
        return True
    return kelime.isascii() and kelime.lower() in _YER_ASCII_TAKMA


def _yer_adi_mi(jeton: re.Match) -> bool:
    """Adresten sonra gelen jeton doğrulanmış bir il/ilçe adı mı (adres terimi değil)?

    Yalnızca büyük harfle başlamak yetmez; ad `_YER_ADLARI_TR` listesinde (veya
    kontrollü ASCII takma ad tablosunda) olmalıdır.
    "İlçe/İl" biçiminde her iki parça da listede olmalıdır.
    """
    cekirdek = _jeton_cekirdegi(jeton)
    if _ADRES_TERIMI.fullmatch(jeton.group()) or _ADRES_TERIMI.fullmatch(cekirdek + "."):
        return False
    if _ILCE_IL.fullmatch(cekirdek):
        return all(_dogrulanmis_yer_adi_mi(parca) for parca in cekirdek.split("/"))
    return _dogrulanmis_yer_adi_mi(cekirdek)


def _virgul_sonrasi_devam(jetonlar: list[re.Match], bitis: int) -> int:
    """Virgülden sonra gelen parça yalnızca ilçe/il veya posta kodu ise adrese ekler.

    Açık göstergeler: önceki blok doğrulanmış bir adrestir ve virgülle biter;
    sonraki parça yalnızca 1-2 yer adından (ya da posta kodu + yer adından)
    oluşur ve virgül, nokta, noktalı virgül ya da satır sonuyla kapanır.
    Parçada başka bir kelime varsa ("Kadıköy projesinde") devam sayılmaz.
    """
    for _ in range(2):
        if not jetonlar[bitis].group().endswith(","):
            break
        j = bitis + 1
        if j >= len(jetonlar):
            break
        k = j
        while k < len(jetonlar) - 1 and not jetonlar[k].group().endswith((",", ";", ".")):
            k += 1
        parca = jetonlar[j : k + 1]
        yer_adlari = parca[1:] if _POSTA_KODU.fullmatch(_jeton_cekirdegi(parca[0])) else parca
        if not (1 <= len(yer_adlari) <= 2 and all(_yer_adi_mi(jeton) for jeton in yer_adlari)):
            break
        bitis = k
    return bitis


def _gosterge_turu(jeton: re.Match) -> str | None:
    """'No', 'Daire' veya 'Kat' göstergesinin türünü döndürür."""
    cekirdek = _jeton_cekirdegi(jeton)
    if _ADRES_GOSTERGE.fullmatch(cekirdek) or _ADRES_GOSTERGE_SAYILI.fullmatch(cekirdek):
        return re.match(r"no|daire|kat", cekirdek, re.IGNORECASE).group().casefold()
    return None


def _yalniz_gosterge_adresi_mi(jetonlar: list[re.Match], i: int) -> bool:
    """Sokak terimi olmadan gelen gösterge dizisinin adres olduğu yeterince açık mı?

    Dizi bir parçanın başında olmalıdır (satır başı veya ',', ';', ':' sonrası);
    "Toplantı No 3" veya "Sprint No 5" gibi bir kelimeden sonra gelmez. Ayrıca:
    - İki veya daha fazla farklı gösterge (No, Daire, Kat) varsa ek kanıt gerekir:
      "Daire" göstergesi, posta kodu ya da ardından gelen doğrulanmış ilçe/il.
      "No 3 Kat 2" tek başına yeterli değildir.
    - Tek gösterge varsa ("No 12") yalnızca aynı parçada hemen ardından
      doğrulanmış yer adı geliyorsa adres sayılır ("No 12 34710 Kadıköy",
      "No 12 Çan/Çanakkale"). "No 12, Mehmet." veya "No 12 17400 Can" sayılmaz.
    """
    if i > 0 and not jetonlar[i - 1].group().endswith((",", ";", ":")):
        return False

    turler = set()
    posta_kodu_var = False
    j = i
    while j < len(jetonlar):
        uzunluk = _adres_gostergesi(jetonlar, j)
        if not uzunluk:
            break
        tur = _gosterge_turu(jetonlar[j])
        if tur:
            turler.add(tur)
        for k in range(j, j + uzunluk):
            if _POSTA_KODU.fullmatch(_jeton_cekirdegi(jetonlar[k])):
                posta_kodu_var = True
        j += uzunluk
        if jetonlar[j - 1].group().endswith((",", ";")):
            break

    son = j - 1
    if len(turler) == 1:
        return (
            not jetonlar[son].group().endswith((",", ";"))
            and _ayni_parcadaki_yer(jetonlar, son) > son
        )
    if len(turler) < 2:
        return False
    if "daire" in turler or posta_kodu_var:
        return True

    if not jetonlar[son].group().endswith((",", ";")) and _ayni_parcadaki_yer(jetonlar, son) > son:
        return True
    return _virgul_sonrasi_devam(jetonlar, son) > son


def _adres_bitisi(jetonlar: list[re.Match], son: int) -> int:
    """Numara/gösterge dizisini ve açıkça adrese ait posta kodu/ilçe-il kısmını kapsar.

    `son`, adres teriminden sonraki ilk numara/göstergenin son jetonudur.
    """
    bitis = son
    while not jetonlar[bitis].group().endswith((",", ";")):
        ek = _adres_gostergesi(jetonlar, bitis + 1)
        if not ek:
            break
        bitis += ek

    if not jetonlar[bitis].group().endswith((",", ";")):
        bitis = _ayni_parcadaki_yer(jetonlar, bitis)
    return _virgul_sonrasi_devam(jetonlar, bitis)


def _ayni_parcadaki_yer(jetonlar: list[re.Match], bitis: int) -> int:
    """Virgül gelmeden önceki ilçe/il biçimini veya posta kodu sonrası yer adını ekler.

    Yer adı `_yer_adi_mi` ile doğrulanır: doğrulanmış il/ilçe listesi veya
    kontrollü ASCII takma adı; "İlçe/İl" biçiminde iki parça da doğrulanmalıdır.
    """
    posta_kodu_var = bool(_POSTA_KODU.fullmatch(_jeton_cekirdegi(jetonlar[bitis])))
    j = bitis + 1
    if (
        j < len(jetonlar)
        and _ILCE_IL.fullmatch(_jeton_cekirdegi(jetonlar[j]))
        and _yer_adi_mi(jetonlar[j])
    ):
        # "No 5 Kadıköy/İstanbul": doğrulanmış ilçe/il biçimi adres bloğunun devamıdır.
        return j
    if posta_kodu_var:
        # "34710 Kadıköy" veya "34710 Kadıköy İstanbul": posta kodundan sonraki
        # doğrulanmış yer adı.
        eklenen = 0
        while (
            j < len(jetonlar)
            and eklenen < 2
            and not jetonlar[j - 1].group().endswith((",", ";"))
            and _yer_adi_mi(jetonlar[j])
        ):
            bitis = j
            eklenen += 1
            j += 1
    return bitis


def _aday_adlarini_bul(metin: str) -> list[tuple[str, ...]]:
    """Yalnızca açık ad etiketlerinden adayın tam adını bulur; alana kaydetmez."""
    adlar: list[tuple[str, ...]] = []
    etkin_bolum = None
    for satir in metin.splitlines():
        bolum, _ = _baslik_bilgisi(satir)
        if bolum is not None:
            etkin_bolum = bolum

        for parca in satir.split("|"):
            etiket, ayirici, deger = parca.partition(":")
            if not ayirici:
                continue
            etiket = _normalize(etiket.strip().lstrip("-*• "))
            genel_uygun = etkin_bolum in (None, "kisisel")
            if etiket not in _AD_ETIKETLERI_KESIN and not (
                etiket in _AD_ETIKETLERI_GENEL and genel_uygun
            ):
                continue

            deger = _MASKE_ETIKETI.sub(" ", deger).split(",")[0].split("(")[0]
            parcalar = tuple(_AD_PARCASI.findall(deger))
            # Tek kelimelik değerler tam ad sayılmaz; tek başına ad maskelenmez.
            if 2 <= len(parcalar) <= 5 and all(len(p) >= 2 for p in parcalar):
                if parcalar not in adlar:
                    adlar.append(parcalar)
    return adlar


def _ad_deseni(parcalar: tuple[str, ...]) -> str:
    """Ad parçalarını Türkçe İ/ı farkına ve boşluk farklarına dayanıklı desene çevirir."""
    kelimeler = []
    for parca in parcalar:
        kelimeler.append(
            "".join(_TURKCE_I_SINIFI if harf in "iİıI" else re.escape(harf) for harf in parca)
        )
    return r"\s+".join(kelimeler)


def _tam_adi_maskele(metin: str, adlar: list[tuple[str, ...]]) -> str:
    """Tam adı ve soyad-önce sırasını maskeler; tek başına ad/soyadı maskelemez."""
    for parcalar in adlar:
        bicimler = [parcalar, (parcalar[-1],) + parcalar[:-1]]
        for bicim in dict.fromkeys(bicimler):
            desen = re.compile(
                r"(?<!\w)" + _ad_deseni(bicim) + r"(?!\w)", re.IGNORECASE
            )
            metin = desen.sub("[AD_MASKELENDI]", metin)
    return metin


def _adres_gostergesi(jetonlar: list[re.Match], j: int) -> int:
    """j konumunda adres numarası/göstergesi varsa kaç jeton sürdüğünü döndürür."""
    if j >= len(jetonlar):
        return 0
    cekirdek = jetonlar[j].group().rstrip(",;.")
    if _ADRES_SAYI.fullmatch(cekirdek) or _ADRES_GOSTERGE_SAYILI.fullmatch(cekirdek):
        return 1
    if _ADRES_GOSTERGE.fullmatch(cekirdek) and j + 1 < len(jetonlar):
        sonraki = jetonlar[j + 1].group().rstrip(",;.")
        if _ADRES_SAYI.fullmatch(sonraki):
            return 2
    return 0


def _adresleri_maskele(satir: str) -> str:
    """Güçlü adres terimi ve hemen ardından numara/gösterge varsa adresi maskeler."""
    jetonlar = list(re.finditer(r"\S+", satir))
    araliklar = []
    for i, jeton in enumerate(jetonlar):
        if _ADRES_TERIMI.fullmatch(jeton.group().rstrip(",;")):
            uzunluk = _adres_gostergesi(jetonlar, i + 1)
            if not uzunluk:
                continue
            baslangic = _adres_baslangici(jetonlar, i)
            bitis = _adres_bitisi(jetonlar, i + uzunluk)
        elif _gosterge_turu(jeton) and _yalniz_gosterge_adresi_mi(jetonlar, i):
            # Sokak terimi yok ama "No 5 Daire 3" gibi iki farklı gösterge var.
            baslangic = i
            bitis = _adres_bitisi(jetonlar, i + _adres_gostergesi(jetonlar, i) - 1)
        else:
            continue

        son = jetonlar[bitis]
        son_konum = son.end() - (1 if son.group()[-1] in ",;." else 0)
        araliklar.append((jetonlar[baslangic].start(), son_konum))

    # Zincirdeki terimler örtüşen aralıklar üretebilir; tek parça olarak birleştir.
    birlesik: list[list[int]] = []
    for baslangic, bitis in sorted(araliklar):
        if birlesik and baslangic <= birlesik[-1][1] + 1:
            birlesik[-1][1] = max(birlesik[-1][1], bitis)
        else:
            birlesik.append([baslangic, bitis])

    for baslangic, bitis in reversed(birlesik):
        satir = satir[:baslangic] + "[ADRES_MASKELENDI]" + satir[bitis:]
    return satir


def _hassas_ozellikleri_maskele(metin: str) -> str:
    """Doğum, yaş, medeni durum ve açık adres için ayrı, hedefli kurallar uygular."""
    metin = _DOGUM.sub("[DOGUM_MASKELENDI]", metin)
    metin = _YAS.sub("[YAS_MASKELENDI]", metin)
    metin = _MEDENI.sub("[MEDENI_MASKELENDI]", metin)
    return "\n".join(_adresleri_maskele(satir) for satir in metin.split("\n"))


# Y4: Tarih taşıyan kayıt listeleri ve her kaydı doğrulayan alt model.
_TARIHLI_KAYIT_MODELLERI = {
    "egitim_bilgileri": EgitimBilgisi,
    "is_deneyimleri": IsDeneyimi,
    "projeler": Proje,
    "sertifikalar": Sertifika,
}
_TARIH_ALANLARI = frozenset(
    {"baslangic_tarihi", "bitis_tarihi", "verilis_tarihi", "gecerlilik_tarihi"}
)
# `CVAltModel.tarihleri_dogrula` kurallarının hata mesajları (cv_model.py).
_TARIH_KURALI_MESAJLARI = (
    "Tarih yılı ",
    "Bitiş tarihi başlangıç tarihinden önce olamaz.",
)


def _yalniz_tarih_hatasi_mi(hata: GuvenliCVDogrulamaHatasi) -> bool:
    """Doğrulama hatalarının tamamı tarih kuralından mı kaynaklanıyor?"""
    hatalar = hata.errors()
    return bool(hatalar) and all(
        ayrinti["type"] == "value_error"
        and any(mesaj in ayrinti["msg"] for mesaj in _TARIH_KURALI_MESAJLARI)
        for ayrinti in hatalar
    )


def _kayitlari_dogrula(liste_adi: str, kayitlar: list[dict[str, object]]) -> list[dict[str, object]]:
    """Kayıtları tek tek doğrular; tarih kuralını bozan kaydın yalnızca tarihlerini çıkarır.

    Y4: Tek bir hatalı tarih bütün CV'yi düşürmez. Hangi tarihin yanlış olduğu
    bilinemediğinden kaydın bütün tarih alanları çıkarılır; tarih düzeltilmez
    veya uydurulmaz. Tarihsiz kalan kayıt yeniden doğrulanır; yine başarısız
    olursa hata yükseltilir. Tarih dışındaki hatalar (ör. maskelenmemiş kişisel
    veri) hiçbir zaman yutulmaz. Son karar yine `cv_yapisi_dogrula`'dadır.
    """
    model_tipi = _TARIHLI_KAYIT_MODELLERI[liste_adi]
    sonuc: list[dict[str, object]] = []
    for kayit in kayitlar:
        try:
            guvenli_model_dogrula(model_tipi, kayit)
        except GuvenliCVDogrulamaHatasi as hata:
            tarihli = any(alan in kayit for alan in _TARIH_ALANLARI)
            if not tarihli or not _yalniz_tarih_hatasi_mi(hata):
                raise
            kayit = {alan: deger for alan, deger in kayit.items() if alan not in _TARIH_ALANLARI}
            if not kayit:
                # Yalnızca hatalı tarihten oluşan kayıt boş kayıt olarak eklenmez.
                continue
            guvenli_model_dogrula(model_tipi, kayit)
        sonuc.append(kayit)
    return sonuc


def cv_metininden_yapilandir(metin: str) -> CVYapisi:
    """Ham CV metnini önce maskeler, sonra açık bilgilerden CVYapisi üretir."""
    if not isinstance(metin, str):
        raise TypeError("CV metni str türünde olmalıdır.")

    # Maskeleme ayrıştırmadan önce yapılır. Yer tutucular bilgi alanlarına geçmez.
    maskeli_metin = kisisel_verileri_maskele(metin)
    # Y3: Açık etiketten adayın tam adı ve hedefli hassas özellikler maskelenir.
    adlar = _aday_adlarini_bul(maskeli_metin)
    maskeli_metin = _tam_adi_maskele(maskeli_metin, adlar)
    maskeli_metin = _hassas_ozellikleri_maskele(maskeli_metin)
    # Y1: Maske etiketleri bölüm ayrıştırması sırasında metinde kalır; böylece
    # "Telefon: [TELEFON_MASKELENDI]" boş değerli bir başlık gibi görünmez.
    # Etiketler alana yazılan değerlerden `_degeri_temizle` ile silinir.
    bolumler = _bolumleri_ayir(maskeli_metin)

    cv_verisi = {
        "kisisel_bilgiler": _kisisel_ve_ozet_bilgilerini_oku(bolumler),
        "egitim_bilgileri": _kayitlari_oku("egitim", bolumler.get("egitim", [])),
        "is_deneyimleri": _kayitlari_oku("deneyim", bolumler.get("deneyim", [])),
        "teknik_beceriler": _becerileri_oku(bolumler.get("beceriler", [])),
        "projeler": _kayitlari_oku("projeler", bolumler.get("projeler", [])),
        "sertifikalar": _kayitlari_oku("sertifikalar", bolumler.get("sertifikalar", [])),
        "yabanci_diller": _kayitlari_oku("diller", bolumler.get("diller", [])),
    }
    # Y4: Tarih kuralını bozan kayıt bütün CV'yi düşürmesin diye kayıt bazında doğrulanır.
    for liste_adi in _TARIHLI_KAYIT_MODELLERI:
        cv_verisi[liste_adi] = _kayitlari_dogrula(liste_adi, cv_verisi[liste_adi])
    return cv_yapisi_dogrula(cv_verisi)


def cv_dosyasindan_yapilandir(dosya_adi: str, icerik: bytes) -> CVYapisi:
    """PDF/DOCX içeriğini bellekte çıkarıp güvenli şekilde yapılandırır."""
    metin = cv_dosyasindan_metin_cikar(dosya_adi, icerik)
    return cv_metininden_yapilandir(metin)
