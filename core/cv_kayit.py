"""CV metnindeki bölümleri, kayıtları ve tarih aralıklarını bulur.

Kayıt sınırları modelin çıktısına değil yalnızca metne dayanır: model bir işi hiç çıkarmasa da
o işin satırları komşu kayda geçmez. Sahibi metinden anlaşılamayan tarihler hiçbir kayda verilmez.
Bütün sonuçlar çağrıya özeldir; modül düzeyinde CV verisi tutulmaz.
"""

import re
from collections import Counter
from typing import Literal, NamedTuple

from core.rag import kucuk_harf


# --- Tarih aralıkları ---

_AY_ADLARI = (
    r"ocak\w*|oca|jan(?:uary)?", r"şubat\w*|şub|feb(?:ruary)?", r"mart\w{0,3}|mar(?:ch)?",
    r"n[iı]san\w*|nis|apr(?:[iı]l)?", r"mayıs\w*|may", r"haz[iı]ran\w*|haz|june?", r"temmuz\w*|tem|july?",
    r"ağustos\w*|ağu|aug(?:ust)?", r"eylül\w*|eyl|sept?(?:ember)?", r"ekim\w{0,3}|eki|oct(?:ober)?",
    r"kasım\w{0,3}|kas|nov(?:ember)?", r"aralık\w*|ara|dec(?:ember)?",
)  # fmt: skip
AY = rf"(?<!\w)(?:{'|'.join(_AY_ADLARI)})(?!\w)\.?"
YIL = r"(?:19|20)\d{2}(?!\d)"
TARIH = (
    rf"(?<!\d)(?:(?:\d{{1,2}}\s?[./-]\s?)?\d{{1,2}}\s?[./-]\s?{YIL}"
    rf"|(?:19|20)\d{{2}}-\d{{2}}(?:-\d{{2}})?(?!\d)|(?:(?:0?[1-9]|[12]\d|3[01])\s)?{AY}\s?{YIL}|{YIL}\s{AY}(?!\s?{YIL})|{YIL})"
)
_SURUYOR = (
    r"(?:halen|hâlen|devam\s(?:ediyor|etmekte)\w*|devam|günümüz\w*|bugün|şu\san\w*|present|current|now)(?!\w)"
)
_ARALIKLAR = tuple(
    re.compile(desen)
    for desen in (
        rf"başlangıç\w*(?:\starihi)?\s?:?\s?(?P<bas>{TARIH})\W{{0,5}}bitiş\w*(?:\starihi)?\s?:?\s?"
        rf"(?P<bit>{TARIH}|{_SURUYOR})",
        rf"(?P<bas>{TARIH})\s?(?:[-–—]|ile|to|until)\s?(?P<bit>{TARIH}|{_SURUYOR})",
        rf"(?P<bas>{AY})\s?[-–—]\s?(?P<bit>{AY}\s{YIL})",
        rf"(?P<bas>{TARIH})[\s,(]{{0,3}}(?P<bit>{_SURUYOR})",
        rf"(?P<bas>{TARIH})(?:'?\w{{2,3}})?\s(?P<bit>beri|bu\syana|itibaren)(?!\w)",
        rf"(?<!\w)(?P<bit>since)\s(?P<bas>{TARIH})",
    )
)
ETIKETLI_ARALIK = _ARALIKLAR[0]  # "Başlangıç: … Bitiş: …"
_TEKIL = re.compile(TARIH)
_AY_KISA_YIL = re.compile(rf"({AY})\s?'(\d\d)(?!\d)")
_KISA_ARALIK = re.compile(r"(?<![\d./])(0?[1-9]|1[0-2])/(\d\d)\s?[-–—]\s?(0?[1-9]|1[0-2])/(\d\d)(?![\d./])")


class Gun(NamedTuple):
    yil: int
    ay: int | None  # metinde yazmıyorsa None
    gun: int | None


class Aralik(NamedTuple):
    bas: Gun
    bit: Gun | None  # None: sürüyor

    @property
    def yillar(self) -> set[int]:
        return {self.bas.yil} | ({self.bit.yil} if self.bit else set())


def tarih_metni(metin: str) -> str:
    """Küçük harf, tek boşluk ve dört haneli yıl: "Eylül'18" → "eylül 2018"."""
    metin = " ".join(kucuk_harf(metin).replace("’", "'").split())
    metin = _AY_KISA_YIL.sub(r"\1 20\2", metin) if "'" in metin else metin
    return _KISA_ARALIK.sub(r"\1/20\2 - \3/20\4", metin)


def _gun_oku(metin: str) -> Gun | None:
    yil = re.search(YIL, metin)
    if not yil:
        return None
    sayilar = [int(s) for s in re.findall(r"\d+", metin[: yil.start()] + " " + metin[yil.end():])]
    ay_adi = next((no for no, ad in enumerate(_AY_ADLARI, 1) if re.search(rf"(?<!\w)(?:{ad})(?!\w)", metin)), None)
    if ay_adi:
        ay, gun = ay_adi, sayilar[0] if sayilar else None
    elif yil.start() == 0:  # 2020-03-15
        ay, gun = (sayilar + [None, None])[:2]
    else:  # 15.03.2020
        ay, gun = ([None, None] + sayilar)[:-3:-1]
    return Gun(int(yil.group()), ay, gun) if ay is None or 1 <= ay <= 12 else None


def tarihleri_ayikla(metin: str) -> tuple[list[Aralik], list[Gun], str]:
    """Aralıklar, aralık dışındaki tarihler ve tarihler çıkarılınca kalan metin."""
    metin, araliklar = tarih_metni(metin), []
    if not re.search(YIL, metin):  # Bütün tarih biçimleri yıl içerir.
        return [], [], metin
    for desen in _ARALIKLAR:
        for m in desen.finditer(metin):
            bit = _gun_oku(m["bit"])
            bas = _gun_oku(m["bas"] if re.search(YIL, m["bas"]) or not bit else f"{m['bas']} {bit.yil}")
            suruyor = not re.search(YIL, m["bit"])  # "13.2022" okunamaz ama "halen" de değildir.
            if bas and (suruyor or (bit and (bit.yil, bit.ay or 12) >= (bas.yil, bas.ay or 1))):
                araliklar.append(Aralik(bas, bit))
        metin = desen.sub(" ¤ ", metin)
    tekiller = [g for m in _TEKIL.finditer(metin) if (g := _gun_oku(m.group()))]
    return araliklar, tekiller, _TEKIL.sub(" ¤ ", metin)


def araliklari_bul(metin: str) -> list[Aralik]:
    return tarihleri_ayikla(metin)[0]


def tarihleri_bul(metin: str) -> tuple[list[Aralik], list[Gun]]:
    """Aralıklar ve hiçbir aralığa girmeyen tarihler."""
    return tarihleri_ayikla(metin)[:2]


# --- Bölümler ---

# "Staj ve İş Deneyimi", "Çalıştığım Kurumlar", "Okul Bilgileri": bu sözcüklerden oluşan satır başlıktır.
_ARA = r"(?:\s*[&/+,]\s*|\s+)"
_IS_SOZU = (
    r"(?:iş|işler\w*|işyeri|yeri|yerler|kurumlar|şirketler|firmalar|staj(?:lar\w*|ım)?|deneyim\w*|tecrübe\w*|çalıştığım|çalışılan|önceki"
    r"|geçmiş\w*|bilgiler\w*|sektör\w*|mesleki|profesyonel|kariyer(?:im)?|ve|and|work|professional|experience|employment|history|career|internships?)"
)
_IS_CEKIRDEGI = r"(?:işler|iş\s*yeri\s+bilgi|stajlar|deneyim|tecrübe|çalıştığım\s|çalışılan\s|kariyerim|experience|employment|career\s+history)"
_EGITIM_SOZU = r"(?:eğitim|öğrenim|öğretim|okul|hayatı\w*|bilgileri\w*|durumu|geçmişi\w*|akademik|ve|and|academic|education|background)"

_BOLUMLER = {
    "is": rf"(?=(?:{_IS_SOZU}{_ARA})*{_IS_CEKIRDEGI}){_IS_SOZU}(?:{_ARA}{_IS_SOZU}){{0,5}}"
    r"|(?:(?:iş|mesleki|profesyonel|work|professional|çalışma)(?:\s+ve\s+staj)?\s+)?(?:deneyim\w*|tecrübe\w*"
    r"|experience|geçmiş\w*|hayatı\w*)|(?:mesleki\s+)?staj(?:lar)?(?:ım)?|(?:iş\s+ve\s+)?staj\s+(?:deneyim|tecrübe)\w*"
    r"|kariyer(?:\s+geçmişi)?|employment(?:\s+history)?",
    "egitim": r"(?:mesleki\s+)?eğitim(?:ler\w*|im)?(?:\s+(?:bilgileri\w*|durumu|geçmişi))?|öğrenim(?:\s+(?:bilgileri|durumu))?"
    r"|akademik\s+(?:geçmiş|bilgiler|eğitim)|education"
    rf"|(?:eğitim|öğrenim|okul|academic|education)(?:{_ARA}{_EGITIM_SOZU}){{1,3}}",
    "beceri": r"(?:(?:teknik|mesleki|profesyonel|kişisel|bilgisayar|technical)\s+)?(?:beceri\w*|yetenek\w*|yetkinlik\w*|skills|bilgisi)"
    r"|(?:kullandığım\s+)?(?:programlar|teknolojiler\s+ve\s+araçlar)|yazılım\s+bilgisi",
    "proje": r"(?:(?:kişisel|akademik|seçili|öne\s+çıkan|iş|mesleki|profesyonel|staj|çalışma|personal)\s+)?(?:projeler\w*|projects)"
    r"|proje(?:m|\s+deneyim\w*)?",
    "sertifika": r"(?:(?:mesleki|profesyonel)\s+)?sertifika\w*(?:\s+ve\s+(?:kurs|eğitim)\w*)?"
    r"|(?:kurs|seminer)(?:lar|ler)\w*(?:\s+ve\s+\w+)?|eğitim\s+ve\s+sertifika\w*"
    r"|cert[iı]f[iı]cat(?:es|[iı]ons)",
    "dil": r"(?:yabancı\s+)?dil(?:ler)?(?:\s+bilgisi)?|languages",
    "referans": r"(?:(?:iş|profesyonel)\s+)?referans\w*|references",
    "diger": r"hakkımda|(?:profesyonel\s+|kariyer\s+)?özet\w*|kariyer\s+hedefi\w*|profil|summary|about(?:\s+me)?|hobi\w*"
    r"|ilgi\s+alanları\w*|kişisel\s+bilgiler|iletişim(?:\s+bilgileri)?|ek\s+bilgiler",
    "faaliyet": r"ödüller\w*|yayınlar\w*|gönüllülük\w*(?:\s+\w+)?|gönüllü\s+(?:çalışma|faaliyet|etkinlik|hizmet|proje|iş|deneyim)\w*",
}
# "EXPERIENCE" Türkçe küçültmede "experıence" olur; başlıklar ı/i ayrımı olmadan karşılaştırılır.
_BASLIK = re.compile(
    r"\W*+(?:\d{1,2}[.)]\s*)?(?:" + "|".join(f"(?P<{tur}>{desen.replace('ı', 'i')})" for tur, desen in _BOLUMLER.items())
    + r")\s*(?:\((?![^()]*\d{4})[^()]{1,30}\)\s*)?(?::\s*(?P<icerik>.*)|\W*)"
)


def bolum_basligi(satir: str) -> re.Match[str] | None:
    """Satır bir bölüm başlığıysa eşleşme; grup adları bölüm türleridir, `icerik` iki noktadan sonrasıdır."""
    return _BASLIK.fullmatch(kucuk_harf(satir).replace("ı", "i")) if len(satir) < 200 or ":" in satir[:40] else None


# --- Satır türleri ---

_MADDE = re.compile(r"[-–—•*▪●◦·‣➢✓]\s*(?=\S)")
_KISALTMA_SONU = re.compile(r"(?:a\.\s?ş|şti|ltd|inc|co|corp|san|tic|vb|vd|dr|prof|müh)\.$")
_YUKLEM_SONU = re.compile(
    r"(?<!is)(?<!kre)(?<!ken)(?<!eği)(?<!yöne)(?<!üre)(?<!dağı)(?<!tanı)(?<!dene)(?<!öğre)(?<!ile)(?<!bo)"
    r"(?:[dt][ıiuü][mk]?|[ıiuü]yor(?:um|uz)?|m[ae]kt[ae](?:y[ıi][mz])?)$"
)
_EN_YUKLEM = re.compile(
    r"(?:bu[iı]lt|developed|des[iı]gned|managed|led|created|worked|[iı]mplemented|ma[iı]nta[iı]ned|respons[iı]ble|wrote)\s"
)
_GOVDE_ETIKETI = re.compile(
    r"(?:kullanılan\s+)?(?:proje|teknoloji\w*|araçlar|diller|görev(?:ler\w*|(?=\s+ve\s))|sorumluluk\w*|açıklama|başarılar|technologies|tech\s+stack)"
    r"(?:\s+ve\s+\w+)?\s*:"
)
# "Stok Takip: Depo sayımını yapar." bir projeyi başlatır; "Rol: …" ve "Sonuç: …" içinde bulunduğu projeyi anlatır.
_ETIKET = re.compile(r"([^\W\d_][^:]{1,59}?)\s*:\s")
_TIRE = re.compile(r"\s[-–—]\s")
_PROJE_ADI = re.compile(r"(?:proje(?:nin)?\s+(?:adı|ismi|başlığı)|project(?:\s+(?:name|t[iı]tle))?)\s*:")
_PROJE_ETIKETI = re.compile(
    r"(?:(?:proje\w*|kullanılan|temel|kullandığım)\s+)?(?:rol|görev|sonuç|sonuc|özellik|özet|amaç|amac|hedef|kapsam|konu|çıktı|katkı|süre|tarih|dönem|yıl|durum"
    r"|ek[iı]p|takım|müşter[iı]|kurum|ders|danışman|yöntem|model|modül|ver[iı]\s*(?:set|taban|kaynağ)|platform|altyapı|ortam|araç|d[iı]l|kütüphane|yazılım|l[iı]nk|bağlantı"
    r"|adres|web\s+s[iı]tes|(?:g[iı]thub|gitlab)(?:\s+(?:l[iı]nk|adres))?|demo|kaynak\s+kod|kod|not|detay|backend|frontend|framework|stack|tool|role|result|outcome|goal"
    r"|descr[iı]pt[iı]on|feature|database|dataset|durat[iı]on|date)(?:l[ae]r|s)?(?:[ıiuü]m?|m)?\s*:"
)
_BAGLACLA_BITER = re.compile(r"(?:,|\s(?:ve|veya|ile|için|olarak|and|with|for|of|the))$")
_AYIRICI = re.compile(r"\s[-–—|/•@]\s|[|,]|\sat\s|:\s")
_GUCLU_AYIRICI = re.compile(r"\s[-–—|@]\s")
_UNVAN = re.compile(
    r"(?<!\w)(?:direktör|müdür|uzman|stajyer|mühendis|geliştirici|lider|analist|yönetici|asistan|sorumlu|şef|danışman|öğretmen|eğitmen"
    r"|tekniker|teknisyen|operatör|koordinatör|temsilci|mimar|tasarımcı|başkan|manager|d[iı]rector|developer|eng[iı]neer|[iı]ntern"
    r"|formen|ustabaşı|usta|şoför|kasiyer|garson|aşçı|barista|plasiyer|kurye|hemşire|muhasebeci|sekreter|tezgahtar|teknik\s+eleman|işçi|memur"
    r"|eleman|görevli|resepsiyonist|ebe|laborant|paramedik|akademisyen|editör|muhabir|gazeteci|çevirmen|tercüman|grafiker|fotoğrafçı|kameraman|programcı|yazılımcı"
    r"|elektrikçi|tesisatçı|kaynakçı|boyacı|marangoz|tornacı|tamirci|sürücü|hostes|komi|barmen|bulaşıkçı|pastacı|temizlikçi|bekçi|depocu|bakıcı|müfettiş|denetçi|bankacı"
    r"|müşavir|ekonomist|biyolog|kimyager|antrenör|animatör|katip|kâtip|kütüphaneci|terapist"
    # Kişi adıyla kurulan kurumlar: "Avukat Kaya Hukuk Bürosu" ve "Işıl Kuaför" unvan değildir.
    r"|(?:avukat|doktor|hekim|eczacı|psikolog|diyetisyen|fizyoterapist)(?!\s\w)|(?<!\w\s)(?:veteriner|kuaför|berber|terzi|kasap)(?!\s\w)"
    r"|spec[iı]al[iı]st|analyst|consultant|lead|ass[iı]stant|des[iı]gner|coord[iı]nator)(?:s?[ıiuü])?(?!\w)"
)
# "Kasiyer", "Kasiyer, Beta" ve "Director of Sales" addır; "Takım lideri desteği" unvan geçen bir açıklamadır.
_UNVAN_ADI = re.compile(_UNVAN.pattern + r"(?:\s+yardımcısı)?\s*(?:$|[,(|/·@]|[-–—]\s|(?:of|at)\s)")
_OKUL = re.compile(r"(?<!\w)(?:ün[iı]vers[iı]te|l[iı]se|fakülte|enst[iı]tü|yüksekokul|un[iı]vers[iı]ty|college|school)")
# Kayda ait ama onu tanımlamayan satırlar: konum ve çalışma biçimi.
_DOLGU = frozenset(
    """tam yarı zamanlı part full time uzaktan hibrit ofis ofisten remote hybrid tarih tarihler tarihi dönem dönemi
    çalışma yıl ay türkiye turkey istanbul ankara izmir bursa antalya kocaeli konya adana eskişehir gaziantep
    kayseri mersin sakarya trabzon samsun denizli başlangıç bitiş adıyaman afyonkarahisar afyon ağrı aksaray amasya
    ardahan artvin aydın balıkesir bartın batman bayburt bilecik bingöl bitlis bolu burdur çanakkale çankırı çorum
    diyarbakır düzce edirne elazığ erzincan erzurum giresun gümüşhane hakkari hatay ığdır isparta kahramanmaraş karabük
    karaman kars kastamonu kırıkkale kırklareli kırşehir kilis kütahya malatya manisa mardin muğla muş nevşehir niğde
    osmaniye rize siirt sinop sivas şanlıurfa şırnak tekirdağ tokat tunceli uşak van yalova yozgat zonguldak""".split()
)
_BIRIM = re.compile(r"(?:[^\W\d_]+\s+){1,4}(?:departmanı|bölümü|birimi|department)")
_AZAMI_BASLIK, _BOLUNEN_UZUNLUK, _TASAN_UZUNLUK = 3, 30, 50


class Kayit(NamedTuple):
    turler: frozenset[str]  # bölüm başlığının türü; başlık yoksa boş
    baslik: tuple[str, ...]  # kurum, pozisyon, tarih gibi tanımlayıcı satırlar
    govde: tuple[str, ...]
    miras: tuple[str, ...]  # aynı kurumdaki ikinci pozisyonun üstündeki kaydın başlığı
    araliklar: tuple[Aralik, ...]
    tekiller: tuple[Gun, ...]
    belirsiz: bool  # bölümdeki tarihlerin hangi kayda ait olduğu anlaşılamıyor
    capali: bool  # sınırı bir tarihle belirlendi

    @property
    def satirlar(self) -> tuple[str, ...]:
        return (*self.baslik, *self.govde)


class _Satir:
    __slots__ = ("ad", "araliklar", "ayri", "ayrilir", "bos_sonrasi", "dolgu", "govde", "liste", "madde", "metin", "tekiller", "yalniz_tarih")

    def __init__(self, metin: str, bos_sonrasi: bool, ayri: bool = False, liste: bool = False) -> None:
        self.metin, self.bos_sonrasi = metin, bos_sonrasi
        self.ayrilir = False  # Düzene bakılmadan yeni kayıttır: üstündeki belirsiz tarih silindi veya proje adı olduğu açık.
        self.liste = liste  # Her projede yinelenen "Yetenekler: …" satırı o projenin açıklamasıdır.
        self.ayri = ayri  # İşlerin arasındaki "Beceriler: …" satırı: kayıtları ayırır ama hiçbirine girmez.
        self.araliklar, self.tekiller, kalan = tarihleri_ayikla(metin)
        self.ad = kalan.replace("¤", " ").strip(" |,-–—()")  # tarih dışındaki metin
        kelimeler = set(re.findall(r"[^\W_]+", re.sub(r"\d+\s(?:yıl|ay)(?!\w)", " ", kalan)))
        self.yalniz_tarih = kelimeler <= _DOLGU and self.tarihli
        self.dolgu = kelimeler <= _DOLGU or _BIRIM.fullmatch(kucuk_harf(metin)) is not None
        self.madde = _MADDE.match(metin) is not None
        self.govde = False

    @property
    def tarihli(self) -> bool:
        return bool(self.araliklar or self.tekiller)


def _unvanli(satir: _Satir) -> bool:
    return _UNVAN.search(kucuk_harf(satir.metin)) is not None


def _adi_tamam(satir: _Satir) -> bool:
    """Açıklama olmayan ve unvan ya da "kurum - unvan" taşıyan satır."""
    return not satir.govde and (_unvanli(satir) or _GUCLU_AYIRICI.search(satir.ad) is not None)


def _ozel_ad(metin: str) -> bool:
    """Her kelimesi büyük harfle mi başlıyor?"""
    return all(not k[0].islower() or k in {"ve", "and", "of", "at"} for k in re.findall(r"[^\W\d_]+", metin))


def _fiile_benzeyen_ad(metin: str) -> bool:
    """"Akıllı Ev Kartı", "Sulama Takip Robotu"."""
    return len(metin.split()) >= 3 and re.search(r"[dt][ıiuü]$", metin) is not None and _ozel_ad(metin)


def _cumle(satir: _Satir, tur: frozenset[str], kucuk_harfli: bool) -> bool:
    """Satır tek başına bakıldığında açıklama cümlesi mi?"""
    metin = kucuk_harf(satir.metin)
    if satir.ayri or satir.liste:
        return True
    if satir.araliklar or satir.yalniz_tarih:
        return False
    if satir.madde:
        return not (satir.tekiller and tur & {"egitim", "sertifika", "proje"})
    if (satir.metin[0].islower() and not kucuk_harfli) or _GOVDE_ETIKETI.match(metin) or _EN_YUKLEM.match(metin):
        return True
    if metin[-1] in ".;!?" and not _KISALTMA_SONU.search(metin):
        return True
    if len(metin.split()) < 3 or not _YUKLEM_SONU.search(metin):
        return False
    return not ("proje" in tur and _fiile_benzeyen_ad(satir.metin))


def _maddesiz(metin: str) -> str:
    madde = _MADDE.match(metin)
    return metin[madde.end():] if madde else metin


def _iki_noktali(satir: str) -> str:
    """"- Ad – açıklama" → "Ad: açıklama"."""
    return _TIRE.sub(": ", _maddesiz(satir), count=1)


def _proje_etiketi(satir: str) -> str | None:
    """"Ad: açıklama" satırının en çok beş kelimelik adı."""
    m = _ETIKET.match(_iki_noktali(satir))
    return m[1] if m and len(m[1].split()) <= 5 else None


def _ic_etiket(satir: str) -> bool:
    """"Rol: …", "Teknolojiler: …": projeyi başlatmaz, içindedir."""
    metin = kucuk_harf(_iki_noktali(satir))
    return bool(_PROJE_ETIKETI.match(metin) or _GOVDE_ETIKETI.match(metin))


def _teknoloji_satiri(satir: _Satir) -> bool:
    return satir.liste or satir.ayri or _GOVDE_ETIKETI.match(kucuk_harf(_iki_noktali(satir.metin))) is not None


def _kucuk_harfli_ad(satir: _Satir) -> bool:
    metin = satir.metin
    return metin[0].islower() and metin[-1] not in ".,;:!?" and len(metin.split()) <= 6 and not _YUKLEM_SONU.search(metin)


def _tarihi_bitisik(satirlar: list[_Satir]) -> bool:
    """İlk satırın tarihi kendisinde ya da, aradaki "Kurum: …" satırları dışında, hemen altında mı?"""
    return satirlar[0].tarihli or next((s.yalniz_tarih for s in satirlar[1:] if s.tarihli or not _ic_etiket(s.metin)), False)


def _tek_maddeli_ad(satirlar: list[_Satir], no: int, etiket: str | None, tarihli: bool) -> bool:
    """Tarihli projenin cümlesinin veya teknoloji satırının altındaki tek "- Chatbot: …" başka bir proje olabilir; üsttekine yazılmaz."""
    satir, ust = satirlar[no], satirlar[no - 1]
    if not no or not satir.madde or ust.madde or ust.metin[-1] == ":":
        return False
    if no + 1 < len(satirlar) and satirlar[no + 1].madde and not _ic_etiket(satirlar[no + 1].metin):
        return False
    ad = etiket or _maddesiz(satir.metin)
    if ad[-1] in ".;!?" or len(ad.split()) > 5 or _YUKLEM_SONU.search(kucuk_harf(ad)):
        return False
    return (tarihli and ust.govde) or (_teknoloji_satiri(ust) and _ozel_ad(ad))


def _proje_adlarini_isaretle(satirlar: list[_Satir], kucuk_harfli: bool) -> None:
    etiketler = [None if s.ayri else _proje_etiketi(s.metin) for s in satirlar]
    sayilar = Counter(etiketler)
    tarihli = any(s.tarihli and not s.govde for s in satirlar)
    # İşaretlemeden önce de kayıt başlatan satırlar: yalnız maddelerden oluşan listede her madde, yoksa açıklamanın altındaki ad.
    aciklama = [s.govde or _fiile_benzeyen_ad(s.metin) for s in satirlar]
    yalniz_madde = all(aciklama)
    baslayan = [s.madde if yalniz_madde else bool(no) and aciklama[no - 1] and not (s.govde or s.dolgu) for no, s in enumerate(satirlar)]
    gorulen: set[str] = set()  # içinde bulunulan projenin etiketleri
    ic_etiket = kucuk_ad = etiketli_ad = False  # üstteki satır için
    for no, (satir, etiket) in enumerate(zip(satirlar, etiketler)):
        ust, ust_ic_etiket = satirlar[no - 1] if no else None, ic_etiket
        # Küçük harfli satır, biten bir satırın devamı olamaz.
        ust_bitti = ust is None or ust.metin[-1] in ".;!?)" or (ust_ic_etiket and not _BAGLACLA_BITER.search(kucuk_harf(ust.metin)))
        ic_etiket = satir.liste or satir.ayri or (etiket is not None and _ic_etiket(satir.metin))
        ust_bitti = ust_bitti or satirlar[min(no + 1, len(satirlar) - 1)].yalniz_tarih
        ust_kucuk_ad, kucuk_ad = kucuk_ad, False
        ust_etiketli_ad, etiketli_ad = etiketli_ad, False
        if satir.ayri:
            continue
        if ic_etiket or not etiket:
            # Biten satırın altındaki küçük harfli "kampüs haritası" cümlenin devamı değildir.
            kucuk_ad = not ic_etiket and not kucuk_harfli and _kucuk_harfli_ad(satir) and ust_bitti
            kucuk_ad = kucuk_ad and (ust.govde or ust_etiketli_ad if ust else _tarihi_bitisik(satirlar))
            # "Stok Takip: Depo sayımı" satırının altındaki "Duygu Analizi" de addır.
            ad = kucuk_ad or (not ic_etiket and not satir.tarihli and ((ust_etiketli_ad and _ozel_ad(satir.metin)) or _fiile_benzeyen_ad(satir.metin)))
        elif _PROJE_ADI.match(kucuk_harf(_maddesiz(satir.metin))):
            ad = True
        else:
            # Birden çok projede yinelenen etiket ("Ölçek: …") ad olamaz; "Geliştirici - Alfa" açıklamalı ad değildir.
            # Adın hemen altındaki noktasız "Kullandıklarım: Go" da adın parçasıdır.
            ustu_ad = ust is not None and not ust.govde and etiketler[no - 1] is None
            ad = sayilar[etiket] == 1 and (satir.govde or (":" in satir.metin and not ustu_ad))
            if satir.madde and not satirlar[0].madde:
                # "- Rapor modülü: PDF üretir." projenin özelliğidir; teknolojileri yazılıp bitmiş projenin altındaki "- Rota Planlama: …" değildir.
                ustte, altta = (_teknoloji_satiri(s) for s in (ust, satirlar[min(no + 1, len(satirlar) - 1)]))
                ad = ad and ustte and (altta or _ozel_ad(etiket))
            elif etiket[0].islower() and not kucuk_harfli:
                yarim = ust is not None and (_BAGLACLA_BITER.search(kucuk_harf(ust.metin)) or len(ust.metin) >= _TASAN_UZUNLUK)
                ad = ad and (not yarim or ust_bitti)
            ic_etiket, etiketli_ad = sayilar[etiket] > 1, ad
        # Ad mı açıklama mı olduğu anlaşılamayan satırın altındaki "Rol: …" üstteki projeye yazılmaz.
        ad = ad or (baslayan[no] and not ust_kucuk_ad and (not ic_etiket or (ust is not None and (_kucuk_harfli_ad(ust) or _fiile_benzeyen_ad(ust.metin)))))
        ad = ad or (not ic_etiket and _tek_maddeli_ad(satirlar, no, etiket, tarihli))
        if ad or (ic_etiket and etiket in gorulen):  # Aynı etiket ikinci kez yazıldıysa başka bir projeye geçilmiştir.
            satir.govde, satir.ayrilir = False, True
        elif ic_etiket and no and not satir.tarihli:
            # Adla tarih arasındaki "Kurum: …" ve adla noktasız açıklama arasındaki "Rol: …" başlıkta kalır.
            alt = [s.govde or (e is not None and sayilar[e] > 1) for s, e in zip(satirlar[no + 1: no + 3], etiketler[no + 1: no + 3])]
            baslikta = tarihli or (not gorulen and alt in ([False], [False, True]))
            satir.govde = satir.govde or (ust.govde and no > 1) or not baslikta
        if satir.ayrilir or (not satir.govde and ust is not None and ust.govde):
            gorulen = set()
        if ic_etiket:
            gorulen.add(etiket)


def _govdeleri_isaretle(satirlar: list[_Satir], tur: frozenset[str]) -> None:
    # Hiç büyük harf kullanılmayan bölümde küçük harf, satırın açıklama veya devam olduğunu göstermez.
    kucuk_harfli = not any(s.metin.lstrip("-–—•*▪●◦·‣➢✓ ")[:1].isupper() for s in satirlar if not (s.ayri or s.yalniz_tarih))
    for satir in satirlar:
        satir.govde = _cumle(satir, tur, kucuk_harfli)
    if "proje" in tur:
        _proje_adlarini_isaretle(satirlar, kucuk_harfli)
    for no, satir in enumerate(satirlar):
        if satir.govde or satir.tarihli or satir.ayrilir:
            continue
        sonraki = satirlar[no + 1] if no + 1 < len(satirlar) and not satirlar[no + 1].bos_sonrasi else None
        onceki = satirlar[no - 1] if no and not satir.bos_sonrasi else None
        # Satır sonunda bölünmüş cümlenin ilk veya büyük harfle başlayan devam satırı
        bolunmus = not kucuk_harfli and sonraki and sonraki.metin[0].islower() and not sonraki.tarihli and len(satir.metin) >= _BOLUNEN_UZUNLUK
        devami = onceki and onceki.govde and len(onceki.metin) >= _TASAN_UZUNLUK and onceki.metin[-1] not in ".;:!?"
        devami = devami and (not onceki.ayri or onceki.metin[-1] == ",")
        baglacli = sonraki and not sonraki.tarihli and _BAGLACLA_BITER.search(kucuk_harf(satir.metin))
        if bolunmus or baglacli or (devami and not _YUKLEM_SONU.search(kucuk_harf(onceki.metin))):
            satir.govde = True


def _satirlari_oku(metin: str) -> list[tuple[str, bool]]:
    """Dolu satırlar ve üstlerinin boş olup olmadığı; iki satıra bölünmüş tarih aralığı birleştirilir."""
    sonuc: list[tuple[str, bool]] = []
    bos = False
    for ham in metin.splitlines():
        satir = " ".join(ham.split())
        if not satir:
            bos = True
            continue
        if sonuc and not bos and len(satir) < 40 and len(sonuc[-1][0]) < 80:
            onceki = sonuc[-1][0]
            bolunmus = re.search(r"\d\s?[-–—]$", onceki) or re.match(r"[-–—]\s?\S*\s?(?:\d|halen|devam|günümüz)", kucuk_harf(satir))
            etiketli = kucuk_harf(onceki).startswith("başlangıç") and kucuk_harf(satir).startswith("bitiş")
            if bolunmus or etiketli:
                birlesik = f"{onceki} {satir}"
                if len(araliklari_bul(birlesik)) > len(araliklari_bul(onceki)) + len(araliklari_bul(satir)):
                    sonuc[-1] = (birlesik, sonuc[-1][1])
                    continue
        sonuc.append((satir, bos))
        bos = False
    return sonuc


def _liste_satiri(baslik: re.Match[str] | None) -> bool:
    """Bir işin içinde de yazılabilen "Skills: Docker" satırı; "Referanslar:" her zaman bölümdür."""
    kisa = baslik and (baslik["beceri"] or baslik["dil"] or (baslik["referans"] or "").endswith("referans"))
    return bool(kisa and baslik["icerik"])


def _sonrasinda_is_var(satirlar: list[tuple[str, bool]], basliklar: list[re.Match[str] | None]) -> list[bool]:
    """Her satır için: sonraki bölüm başlığından önce, okula ait olmayan bir tarih aralığı geliyor mu?"""
    sonuc, var, alttaki_okul = [False] * len(satirlar), False, False
    if not any(map(_liste_satiri, basliklar)):
        return sonuc
    for no in range(len(satirlar) - 1, -1, -1):
        sonuc[no], okul = var, _OKUL.search(kucuk_harf(satirlar[no][0])) is not None
        if basliklar[no]:
            var = var and _liste_satiri(basliklar[no])
        elif okul:
            var = False
        elif not var and len(satirlar[no][0]) < 200 and araliklari_bul(satirlar[no][0]):
            var = not alttaki_okul
        alttaki_okul = okul
    return sonuc


def _aciklama_suruyor(sonraki: list[tuple[str, bool]]) -> bool:
    """"Beceriler: Docker" satırının hemen altında işin açıklaması ("Servis geliştirdim.") sürüyor mu?"""
    return any(not bos and len(metin.split()) < 40 and _YUKLEM_SONU.search(kucuk_harf(metin).rstrip(".")) for metin, bos in sonraki)


def _proje_listeleri(satirlar: list[tuple[str, bool]], basliklar: list[re.Match[str] | None]) -> set[int]:
    """Proje bölümünde, projelerin içinde yinelenen "Yetenekler: …" satırları; tek veya boş satırla ayrılmış olan bölüm de olabilir."""
    gruplar: dict[str, list[int]] = {}
    sonuc: set[int] = set()
    projede = listeli = False
    for no, ((satir, bos), baslik) in enumerate(zip(satirlar, basliklar)):
        if baslik and not _liste_satiri(baslik):
            if not baslik["proje"]:
                gruplar = {}
            projede, listeli = bool(baslik["proje"]), False
        elif baslik and projede:
            if not (bos or listeli or baslik["referans"]):
                grup = gruplar.setdefault(kucuk_harf(satir.split(":", 1)[0]), [])
                grup.append(no)
                if len(grup) > 1:
                    sonuc.update(grup[-2:])
            listeli = True
        elif satir[-1] not in ".;!?":  # Teknolojisi yazılmış projenin ("Stok Takip (Django)") altındaki liste o projenin olmayabilir.
            listeli = re.search(r"\((?![^()]*\d{4})[^()]+\)$", satir) is not None or _GOVDE_ETIKETI.match(kucuk_harf(_maddesiz(satir))) is not None
    return sonuc


def _sonraki_proje(sonraki: list[tuple[str, bool]], basliklar: list[re.Match[str] | None]) -> int | None:
    """Beceri satırının altında adı ve açıklamasıyla yeni bir proje varsa ondan önceki, sahibi belirsiz cümle sayısı."""
    tur = frozenset({"proje"})
    for no, (ham, baslik) in enumerate(zip(sonraki, basliklar)):
        ad = _Satir(*ham)
        if baslik or ad.tarihli:
            return None
        etiket = _proje_etiketi(ad.metin)
        if etiket and (not ad.madde or _ozel_ad(etiket)) and not _ic_etiket(ad.metin) and ad.metin[-1] == ".":
            return no  # "Duygu Analizi: Yorumları sınıflandırır."
        if _ic_etiket(ad.metin) or (_cumle(ad, tur, False) and not _kucuk_harfli_ad(ad)):
            continue
        if no + 1 == len(sonraki):
            return None
        alt = _Satir(*sonraki[no + 1])
        if basliklar[no + 1]:
            return no if _liste_satiri(basliklar[no + 1]) else None
        if alt.tarihli:  # Tarihli okul ve işler başlığı tanınmayan başka bir bölümdendir.
            return no if alt.yalniz_tarih and not _unvanli(ad) and not _OKUL.search(kucuk_harf(ad.metin)) else None
        return no if _cumle(alt, tur, False) or _ic_etiket(alt.metin) else None
    return None


def _yutulani_ayir(tur: frozenset[str], satirlar: list[_Satir]) -> list[tuple[frozenset[str], list[_Satir]]]:
    """"Hakkımda", "Beceriler" veya "Diller" içinde kalan tarihli kayıtları türü bilinmeyen bölüme taşır.

    Başlığı tanınmayan iş bölümü öncekine yutulup silinmesin. Gönüllülük, ödül ve referansların tarihi kendilerinindir.
    """
    if not tur or not tur <= {"beceri", "dil", "diger"}:
        return [(tur, satirlar)]

    def kayit_tarihi(satir: _Satir) -> bool:
        metin = kucuk_harf(satir.metin)
        return bool(satir.araliklar) and len(metin) < 120 and metin[-1] not in ".;!?" and not _YUKLEM_SONU.search(metin)

    tarih = next((no for no, s in enumerate(satirlar) if kayit_tarihi(s)), None)
    if tarih is None:
        return [(tur, satirlar)]
    bosluk_ayirir = 2 * sum(s.bos_sonrasi for s in satirlar[1:]) <= len(satirlar)
    for bas in range(tarih, max(tarih - _AZAMI_BASLIK - 2, 0), -1):
        satir, ust = satirlar[bas], satirlar[bas - 1]
        if satir.metin.isupper() and len(satir.metin) > 5 and not satir.tarihli and not ust.metin.isupper():
            # "NELER YAPTIM / Alfa / Uzman / 2020 - 2021": başlık önceki bölümde kalır; "ALFA / Uzman / 2020 - 2021" kayıttır.
            adlar = sum(not s.dolgu for s in satirlar[bas + 1: tarih])
            bas += adlar != 1 or _GUCLU_AYIRICI.search(satirlar[bas + 1].ad) is not None
            break
        if bosluk_ayirir and satir.bos_sonrasi:
            break
    else:
        # Sınır yazılmamış: yalnızca unvanı olan tarihli satırlar kayıt sayılır.
        bas = max(tarih - _AZAMI_BASLIK + 1, 1)
        while bas < tarih and _cumle(satirlar[bas], tur, False):
            bas += 1
        if not tarih or not any(map(_unvanli, satirlar[bas: tarih + 3])):
            return [(tur, satirlar)]
    return [(tur, satirlar[:bas]), (frozenset(), satirlar[bas:])]


def _bolumlere_ayir(metin: str) -> list[tuple[frozenset[str], list[_Satir]]]:
    bolumler: list[tuple[frozenset[str], list[_Satir]]] = [(frozenset(), [])]
    okunan = _satirlari_oku(metin)
    basliklar = [bolum_basligi(satir) for satir, _ in okunan]
    is_var = _sonrasinda_is_var(okunan, basliklar)
    proje_listeleri = _proje_listeleri(okunan, basliklar)
    sahipsiz = 0  # Projelerin arasındaki beceri satırının altında kalan cümlelerin sayısı
    for no, ((satir, bos), baslik) in enumerate(zip(okunan, basliklar)):
        if sahipsiz:
            sahipsiz -= 1
            bolumler[-2][1].append(_Satir(satir, bos))
            continue
        iste = "is" in bolumler[-1][0]
        # İş kaydındaki "Proje: Depo Dönüşümü" satırı o işin parçasıdır.
        ic_satir = baslik and baslik["proje"] and baslik["icerik"] and iste
        # Altında unvan ve tarih olan "Profil", bölüm değil işverendir.
        isveren = iste and kucuk_harf(satir) == "profil" and any(_Satir(*s).yalniz_tarih for s in okunan[no + 1: no + 4])
        if not baslik or ic_satir or isveren or no in proje_listeleri:
            bolumler[-1][1].append(_Satir(satir, bos, liste=no in proje_listeleri))
            continue
        tur = frozenset(t for t in _BOLUMLER if baslik[t])
        ara_liste = bolumler[-1][1] and _liste_satiri(baslik)
        suruyor = ara_liste and iste and (is_var[no] or _aciklama_suruyor(okunan[no + 1: no + 2]))
        if ara_liste and "proje" in bolumler[-1][0]:
            cumleler = _sonraki_proje(okunan[no + 1: no + 5], basliklar[no + 1: no + 5])
            suruyor, sahipsiz = suruyor or cumleler is not None, cumleler or 0
        if suruyor:
            bolumler.insert(-1, (tur, [_Satir(satir.split(":", 1)[1].strip(), False)]))
            bolumler[-1][1].append(_Satir(satir, bos, ayri=True))
            continue
        if not bolumler[-1][1] and not bos:
            tur |= bolumler[-1][0]  # Karışmış sütunlarda üst üste gelen başlıkların ikisi de geçerli olabilir.
        bolumler.append((tur, []))
        if baslik["icerik"]:
            bolumler[-1][1].append(_Satir(satir.split(":", 1)[1].strip(), False))
    return [(tur, parca) for tur, satirlar in bolumler for tur, parca in _yutulani_ayir(tur, satirlar) if parca]


# --- Kayıtlar ---


def _yon_degisiyor(satirlar: list[_Satir], capalar: list[int]) -> bool:
    """Tarih bazı işlerde adın üstünde, bazılarında altında mı?"""
    def ad_mi(no: int) -> bool:
        return 0 <= no < len(satirlar) and not (satirlar[no].govde or satirlar[no].dolgu or satirlar[no].tarihli)

    if satirlar[-1].yalniz_tarih:
        return False
    once = satirlar[capalar[0]].yalniz_tarih and not any(map(ad_mi, range(capalar[0])))
    for onceki, capa in zip(capalar, capalar[1:]):
        if not satirlar[capa].yalniz_tarih:
            continue
        ust = capa - 1
        while ad_mi(ust):
            ust -= 1
        adlar = satirlar[ust + 1: capa]
        if once:
            if any(map(_adi_tamam, adlar)) and satirlar[ust].govde:
                return True
        elif ad_mi(capa + 1):
            # Üstünde ad yok ya da üstündeki satırlar unvan değilken altında kendi tarihi olmayan "Beta - Lider" var.
            adsiz = not adlar and _adli_bas(satirlar, capa, onceki, -1) is None
            alt_tarihsiz = capa + 2 >= len(satirlar) or not satirlar[capa + 2].tarihli
            if adsiz or (not any(map(_adi_tamam, adlar)) and alt_tarihsiz and _GUCLU_AYIRICI.search(satirlar[capa + 1].ad)):
                return True
    return False


def _tarih_yonu(satirlar: list[_Satir]) -> Literal["altta", "belirsiz"] | None:
    """İlk tarihten önce adı ve açıklaması yazılmış bir iş varsa: tarihler üstlerindeki işe mi ait, sahipleri belirsiz mi?"""
    capalar = [no for no, s in enumerate(satirlar) if s.tarihli and not s.govde]
    if _yon_degisiyor(satirlar, capalar):
        return "belirsiz"
    ust = capalar[0] - 1
    while ust >= 0 and satirlar[ust].dolgu:
        ust -= 1
    ilk_ad = next((no for no, s in enumerate(satirlar[: ust + 1]) if not s.govde and not s.dolgu), None)
    if ilk_ad is None or not satirlar[capalar[0]].yalniz_tarih or not any(s.govde for s in satirlar[ilk_ad: ust + 1]):
        return None
    yalniz = all(satirlar[c].yalniz_tarih for c in capalar)
    altinda_aciklama = any(s.govde and not s.ayri for s in (satirlar[c + 1] for c in capalar if c + 1 < len(satirlar)))
    if yalniz and not altinda_aciklama and all(s.dolgu for s in satirlar[capalar[-1]:]):
        return "altta"  # Bölüm tarihle bitiyor: hiçbir tarih altındaki işin olamaz.
    if not satirlar[ust].govde:
        return None  # Tarihsiz ilk işten sonra adı tarihinin üstünde yazılan işler geliyor.
    if not yalniz:
        return "belirsiz"
    ustu_bos = {satirlar[c].bos_sonrasi for c in capalar}
    alti_bos = {satirlar[c + 1].bos_sonrasi for c in capalar if c + 1 < len(satirlar)}
    if ustu_bos == {False} and alti_bos == {True}:
        return "altta"
    return None if ustu_bos == {True} and alti_bos == {False} else "belirsiz"


def _ustten_bol(satirlar: list[_Satir]) -> list[tuple[int, bool]]:
    """Tarihi en altta yazılan kayıtlar: tarihten veya açıklamadan sonraki ad yeni kayıttır."""
    return [(0, False)] + [
        (no, False)
        for no in range(1, len(satirlar))
        if satirlar[no - 1].yalniz_tarih or (satirlar[no - 1].govde and not satirlar[no].govde and not satirlar[no].dolgu)
    ]


def _adli_bas(satirlar: list[_Satir], capa: int, onceki: int, onceki_bas: int) -> int | None:
    """Açıklamanın altında kalmış tarihin kaydı: araya giren "Beta / Lider / - Ekip yönettim" satırlarının ilki."""
    no = capa - 1
    while no > onceki and satirlar[no].govde:
        no -= 1
    son = no
    while no > onceki and not satirlar[no].govde:
        no -= 1
    if no == onceki == onceki_bas and satirlar[no].yalniz_tarih:
        return None  # Adlar, üstünde ad olmayan önceki tarihe ait.
    if no == onceki and son - no < 2 and not _GUCLU_AYIRICI.search(satirlar[son].metin):
        return None  # Üstteki tarihin hemen altındaki tek ad, o kaydın unvanı olabilir.
    return no + 1 if no < son < capa - 1 else None


def _kurum_tarihini_devret(satirlar: list[_Satir], capalar: list[int], sinirlar: list[tuple[int, bool]]) -> list[tuple[int, bool]]:
    """"Alfa 2018 - 2024" altındaki "Direktör 2022 - 2024" ve "Uzman 2018 - 2022" Alfa'daki pozisyonlardır."""
    sonuc, kurum = [], None
    unvanli = [_unvanli(satirlar[c]) for c in capalar]
    for no, ((bas, devralir), capa) in enumerate(zip(sinirlar, capalar)):
        araliklar = satirlar[capa].araliklar
        aralik = araliklar[0] if bas == capa and len(araliklar) == 1 else None
        if not unvanli[no]:
            bitisik = no + 1 < len(capalar) and capalar[no + 1] == capa + 1 and unvanli[no + 1]
            kurum = aralik if bitisik and not satirlar[capa].yalniz_tarih and not _AYIRICI.search(satirlar[capa].ad) else None
        elif kurum and aralik and kurum.bas.yil <= aralik.bas.yil:
            devralir = devralir or kurum.bit is None or (aralik.bit is not None and aralik.bit.yil <= kurum.bit.yil)
        sonuc.append((bas, devralir))
    return sonuc


def _tarihsiz_isler(satirlar: list[_Satir], sinirlar: list[tuple[int, bool]], bosluk_ayirir: bool) -> list[int]:
    """Başlığı tamamlanmış bir kaydın altında kalan "Beta / Kasiyer" veya "Beta, Kasiyer" satırlarında başlayan işler."""
    kucuk_harfli = not any(s.metin[0].isupper() for s in satirlar)

    def ozel_ad(no: int) -> bool:
        return kucuk_harfli or _ozel_ad(satirlar[no].metin)

    def tek_satirda(no: int) -> bool:
        """Kurum da unvan da bu satırda mı? ("Kasiyer, İzmir" yalnızca unvandır.)"""
        return sum(not set(re.findall(r"[^\W_]+", p)) <= _DOLGU for p in _AYIRICI.split(satirlar[no].ad)) > 1

    kumeler: list[list[int]] = []  # başlıkların dışında art arda gelen ad satırları
    bolum_unvanla: bool | None = None  # Bölümdeki işlerde unvan kurumdan önce mi yazılıyor?
    for (bas, _), (son, _) in zip(sinirlar, [*sinirlar[1:], (len(satirlar), False)]):
        ayrim = bas + _baslik_sonu(satirlar[bas:son], bosluk_ayirir, True)
        unvanlar = [_unvanli(s) for s in satirlar[bas:ayrim] if not s.dolgu]
        if bolum_unvanla is None and len(unvanlar) > 1 and unvanlar[0] != unvanlar[1]:
            bolum_unvanla = unvanlar[0]
        kume: list[int] = []
        for no in range(ayrim, son):
            satir = satirlar[no]
            if satir.govde or (bosluk_ayirir and satir.bos_sonrasi):
                kume = []
            if satir.govde or satir.dolgu:
                continue
            if not kume:
                kumeler.append(kume)
            kume.append(no)
    baslar: list[int] = []
    for kume in kumeler:
        adaylar = [_UNVAN_ADI.search(satirlar[no].ad) is not None for no in kume]
        unvanla = adaylar[0]
        if len(kume) > 2 and any(adaylar) and unvanla != bolum_unvanla and (bolum_unvanla is not None or sum(adaylar) > 1):
            baslar += kume  # Hangi unvanın hangi kuruma ait olduğu bilinemez: hiçbiri eşleştirilmez.
            continue
        for sira, no in enumerate(kume):
            if not adaylar[sira]:
                continue
            es = sira + 1 if unvanla else sira - 1
            tam = tek_satirda(no)
            esli = 0 <= es < len(kume) and not adaylar[es] and not tam
            # Kurumu da açıklaması da olmayan tek unvan, altındaki tarihli işin parçası olabilir.
            yeterli = tam or esli or (no + 1 < len(satirlar) and satirlar[no + 1].govde)
            if yeterli and (ozel_ad(no) or (esli and ozel_ad(kume[es]))):
                baslar.append(kume[es] if esli and not unvanla else no)
    return baslar


def _tarihle_bol(satirlar: list[_Satir], bosluk_ayirir: bool, is_mi: bool, proje_mi: bool) -> list[tuple[int, bool]]:
    """Her kaydın ilk satırı ve üstündeki kurumu devralıp almadığı."""
    capalar = [no for no, s in enumerate(satirlar) if s.tarihli and not s.govde]

    def basa_git(capa: int, alt_sinir: int, azami: int) -> tuple[int, int]:
        bas, sayi = capa, 0
        while bas > alt_sinir and not satirlar[bas].ayrilir and not (bosluk_ayirir and satirlar[bas].bos_sonrasi):
            ust = satirlar[bas - 1]
            if ust.govde or (not ust.dolgu and sayi == azami):
                break
            bas -= 1
            sayi += not ust.dolgu
        return bas, sayi

    ilk_bas, k = basa_git(capalar[0], 0, _AZAMI_BASLIK)
    # Baştaki tarih satırı kendi kaydını başlatır; altındaki satırlar o kayda aittir.
    sinirlar = [(ilk_bas, False)]
    for onceki, capa in zip(capalar, capalar[1:]):
        # İlk kaydın adı tarihiyle aynı satırdaysa, yalnız tarih yazan satırın adı üstündedir.
        azami = max(k, 2) if satirlar[capa].yalniz_tarih and not satirlar[capalar[0]].yalniz_tarih else k
        if satirlar[capalar[0]].yalniz_tarih and _GUCLU_AYIRICI.search(satirlar[capa].ad):
            azami = 0  # Öteki kayıtlardan farklı olarak adı da tarihi de bu satırda.
        bas, sayi = basa_git(capa, onceki + 1, azami)
        if k and not sayi and satirlar[capa].yalniz_tarih and (adli := _adli_bas(satirlar, capa, onceki, sinirlar[-1][0])):
            sinirlar.append((adli, False))
            continue
        bosluktan = bosluk_ayirir and satirlar[bas].bos_sonrasi
        if k and not bosluktan and sayi == k and bas > onceki + 1:
            # Boş satırla ayrılan kaydın başlığı ilk kayıttan uzun olabilir.
            uzun, _ = basa_git(capa, onceki + 1, _AZAMI_BASLIK)
            if bosluk_ayirir and satirlar[uzun].bos_sonrasi:
                bas = uzun
        tek_oge = not any(_AYIRICI.search(s.metin) for s in satirlar[bas:capa]) and not _AYIRICI.search(satirlar[capa].ad)
        oge_sayisi = sayi + (not satirlar[capa].dolgu)
        # "Beta / 2017 - 2020 / Analist": unvan alttaysa üstteki ad pozisyon değil kurumdur.
        alt_unvan = capa + 1 < len(satirlar) and not satirlar[capa + 1].govde and _unvanli(satirlar[capa + 1])
        kurumdur = alt_unvan and not any(map(_unvanli, satirlar[bas: capa + 1]))
        sinirlar.append((bas, bool(k) and sayi < k and oge_sayisi == 1 and tek_oge and not kurumdur))
    sinirlar = _kurum_tarihini_devret(satirlar, capalar, sinirlar)
    if ilk_bas:
        sinirlar.insert(0, (0, False))
    # Tarihli kayıtların arasındaki tarihsiz "Beta - Uzman" satırı da yeni bir kayıttır.
    basliklar = {no for (bas, _), capa in zip(sinirlar[bool(ilk_bas):], capalar) for no in range(bas, capa + 1)}
    for no in range(1, len(satirlar)):
        satir, ust = satirlar[no], satirlar[no - 1]
        if proje_mi and no not in basliklar and not (satir.govde or satir.dolgu) and (ust.govde or satir.ayrilir):
            sinirlar.append((no, False))  # Tarihsiz projenin adında unvan veya ayırıcı bulunmaz.
            continue
        if no in basliklar or satir.govde or not _GUCLU_AYIRICI.search(satir.metin):
            continue
        # Unvanı yazılmış kaydın altındaki "Beta - Lider" de, arada açıklama olmasa bile başka bir iştir.
        adli = k and no > 1 and ust.yalniz_tarih and _adi_tamam(satirlar[no - 2])
        if ust.govde or (bosluk_ayirir and satir.bos_sonrasi) or (adli and _unvanli(satir)):
            sinirlar.append((no, False))
    sinirlar.sort()
    if is_mi:
        sinirlar += [(no, False) for no in _tarihsiz_isler(satirlar, sinirlar, bosluk_ayirir)]
    return sorted(sinirlar)


def _tarihsiz_bol(satirlar: list[_Satir], bosluk_ayirir: bool, tek_tek: bool) -> list[tuple[int, bool]]:
    if all(s.govde for s in satirlar):  # Yalnızca maddelerden oluşan proje/sertifika listesi
        return [(no, False) for no, s in enumerate(satirlar) if s.madde or not no]
    baslar = [0]
    for no in range(1, len(satirlar)):
        satir, ust = satirlar[no], satirlar[no - 1]
        if satir.govde:
            continue
        ikisi_de_ayrik = _AYIRICI.search(satir.metin) and _AYIRICI.search(ust.metin)
        if satir.ayrilir or ust.govde or tek_tek or ikisi_de_ayrik or (bosluk_ayirir and satir.bos_sonrasi):
            baslar.append(no)
    return [(b, False) for b in baslar]


def _baslik_sonu(parca: list[_Satir], bosluk_ayirir: bool, is_mi: bool) -> int:
    """Kaydın tanımlayıcı satırlarının sayısı; açıklamada, boşlukta veya kurumla unvan tamamlanınca tarihten sonra biter."""
    ad_sayisi, unvan_var, ayrik, tarihli = 0, False, False, False  # bu satıra kadar görülenler
    for no, satir in enumerate(parca):
        if satir.govde:
            return no
        if ad_sayisi and bosluk_ayirir and satir.bos_sonrasi and not satir.tarihli:
            return no
        unvanli = is_mi and not satir.dolgu and _unvanli(satir)
        if is_mi and tarihli and not satir.dolgu and not satir.tarihli:
            iki_ad = ad_sayisi > 1 and (unvan_var or (parca[no - 1].yalniz_tarih and not unvanli))
            if ayrik or iki_ad or (unvan_var and _GUCLU_AYIRICI.search(satir.metin)):
                return no
        tarihli = tarihli or satir.tarihli
        if not satir.dolgu:
            ad_sayisi += 1
            unvan_var = unvan_var or unvanli
            ayrik = ayrik or bool(_GUCLU_AYIRICI.search(satir.ad) or (unvanli and _AYIRICI.search(satir.ad)))
    return len(parca)


def kayitlari_bul(metin: str) -> list[Kayit]:
    """Metni bölüm ve tarih düzenine göre kayıtlara ayırır; her satır tek bir kayda girer."""
    sonuc: list[Kayit] = []
    for tur, satirlar in _bolumlere_ayir(metin):
        if tur and tur <= {"beceri", "dil", "diger", "faaliyet", "referans"}:
            govde = bool(tur & {"diger", "faaliyet"})
            metinler = tuple(s.metin for s in satirlar)
            sonuc.append(Kayit(tur, () if govde else metinler, metinler if govde else (), (), (), (), False, False))
            continue
        is_mi = not tur or "is" in tur
        _govdeleri_isaretle(satirlar, tur)
        # Her satırın arasında boşluk olan metinde boş satır kayıt ayırmaz.
        bosluk_ayirir = 2 * sum(s.bos_sonrasi for s in satirlar[1:]) <= len(satirlar)
        belirsiz = any(a.yalniz_tarih and b.yalniz_tarih for a, b in zip(satirlar, satirlar[1:]))
        yon = None if belirsiz or not any(s.tarihli and not s.govde for s in satirlar) else _tarih_yonu(satirlar)
        belirsiz = belirsiz or yon == "belirsiz"
        if yon == "belirsiz":
            for ust, satir in zip(satirlar, satirlar[1:]):
                satir.ayrilir = satir.ayrilir or ust.yalniz_tarih
        if belirsiz:
            satirlar = [s for s in satirlar if not s.yalniz_tarih]
            if not satirlar:
                continue
        capali = not belirsiz and any(s.tarihli and not s.govde for s in satirlar)
        if yon == "altta":
            sinirlar = _ustten_bol(satirlar)
        elif capali:
            sinirlar = _tarihle_bol(satirlar, bosluk_ayirir, is_mi, tur == {"proje"})
        else:
            sinirlar = _tarihsiz_bol(satirlar, bosluk_ayirir, belirsiz and yon is None)
        onceki_baslik: tuple[str, ...] = ()
        for (bas, devralir), (son, _) in zip(sinirlar, [*sinirlar[1:], (len(satirlar), False)]):
            parca = [s for s in satirlar[bas:son] if not s.ayri]
            if not parca:
                continue
            ayrim = _baslik_sonu(parca, bosluk_ayirir, is_mi)
            if not ayrim and parca[0].madde:
                ayrim = 1  # Maddeyle başlayan kaydın adı maddenin kendisindedir.
            baslik = tuple(s.metin for s in parca[:ayrim])
            tarihliler = [s for s in parca[:ayrim] if s.tarihli] or [s for s in parca[ayrim:] if s.tarihli and not s.govde]
            kayit = Kayit(
                tur, baslik, tuple(s.metin for s in parca[ayrim:]), onceki_baslik if devralir else (),
                () if belirsiz else tuple(a for s in tarihliler for a in s.araliklar),
                () if belirsiz else tuple(t for s in tarihliler for t in s.tekiller),
                belirsiz, capali,
            )  # fmt: skip
            sonuc.append(kayit)
            if not devralir:
                onceki_baslik = baslik
    return sonuc
