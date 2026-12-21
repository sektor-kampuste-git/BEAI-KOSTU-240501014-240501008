"""CV ile iş ilanı arasında deterministik ve kanıta dayalı 0-100 uyum skoru.

Model veya ağ çağrısı yapmaz; aynı girdiler her zaman aynı sonucu verir.

1. CV maskeli kaynak metinle, gereksinimler ilan metniyle yeniden doğrulanır.
2. Tekrarlar ve "veya" seçenekleri tek gereksinimde birleştirilir.
3. Her gereksinim 0-1 arası bir oran alır. Belirsiz olan 0 alır ama "eksik"
   yerine ayrıca "belirsiz" olarak gösterilir.
4. Kategori oranı, gereksinim oranlarının ortalamasıdır. İlanda olmayan
   kategoriler çıkarılır ve kalan ağırlıklar 100'e normalize edilir.

Skor bir karar destek göstergesidir; işe alım kararı veya uygunluk eşiği değildir.
"""

import re
from bisect import bisect_left
from collections import Counter
from datetime import date, datetime
from typing import Any, Literal, NamedTuple, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ModelWrapValidatorHandler,
    computed_field,
    model_validator,
)

from core.cv_analiz import cv_kaynak_dogrula
from core.cv_kayit import AY, ETIKETLI_ARALIK, TARIH, YIL, Aralik, Gun, araliklari_bul, bolum_basligi, tarih_metni, tarihleri_ayikla
from core.cv_model import CVYapisi, EgitimBilgisi, IsDeneyimi
from core.kisisel_veri import kisisel_verileri_maskele
from core.rag import (
    BILINEN_TEKNOLOJILER,
    Gereksinim,
    Ilan,
    IlanGereksinimleri,
    ifade_geciyor,
    kanitlari_dogrula,
    korunan_ozellik_iceriyor,
    korunan_parcalari_cikar,
    kucuk_harf,
    mantiksal_satirlar,
    mesleki_kelime_mi,
    olumlu_geciyor,
    olumsuz_ifade_iceriyor,
    olumsuzlugu_sadelestir,
    on_ad_mi,
    sart_olumlu,
    talimat_iceriyor,
    satirli_normalize,
    tokenlestir,
)

Kategori = Literal["zorunlu_beceriler", "tercih_edilen_beceriler", "deneyim", "egitim", "dil"]
Durum = Literal["karsilandi", "kismi", "belirsiz", "eksik"]

KAPSAM_UYARISI = (
    "Değerlendirme kapsamı: Uyum puanı, iş ilanından önceden belirlenmiş ve doğrulanmış "
    "gereksinimler ile CV'nizde tespit edilen bilgilere dayanır. İlanda yer alan her kriter "
    "değerlendirmeye alınmamış olabilir. Sonucu tek başına işe uygunluk veya işe alınma garantisi "
    "olarak değerlendirmeyin; ilanı dikkatlice inceleyin."
)
AGIRLIKLAR: dict[Kategori, int] = {
    "zorunlu_beceriler": 50,
    "tercih_edilen_beceriler": 15,
    "deneyim": 20,
    "egitim": 10,
    "dil": 5,
}


# --- Çıktı modelleri ---


class _CiktiModeli(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class GereksinimDegerlendirmesi(_CiktiModeli):
    kategori: Kategori
    gereksinim: str = Field(min_length=1)
    durum: Durum
    oran: float = Field(ge=0, le=1, allow_inf_nan=False)
    ilan_kaniti: str = Field(min_length=1)
    cv_kanitlari: list[str] = Field(default_factory=list)
    aciklama: str

    @model_validator(mode="after")
    def kanitsiz_puani_reddet(self) -> Self:
        if self.oran > 0 and not any(k.strip() for k in self.cv_kanitlari):
            raise ValueError("CV kanıtı olmayan gereksinim puan alamaz.")
        if any(kisisel_verileri_maskele(k) != k for k in self.cv_kanitlari):
            raise ValueError("Kanıt maskelenmemiş kişisel veri içeremez.")
        tutarli = {
            "karsilandi": self.oran == 1,
            "kismi": 0 < self.oran < 1,
            "belirsiz": self.oran == 0,
            "eksik": self.oran == 0,
        }
        if not tutarli[self.durum]:
            raise ValueError("Durum ile oran tutarsız.")
        return self


class KategoriSonucu(_CiktiModeli):
    kategori: Kategori
    temel_agirlik: int
    normalize_agirlik: float = Field(ge=0, le=100)
    oran: float = Field(ge=0, le=1)
    puan: float = Field(ge=0, le=100)


def puanla(
    degerlendirmeler: list[GereksinimDegerlendirmesi],
) -> tuple[list[KategoriSonucu], float | None]:
    """Skorun tek hesaplama yeri: kategori ortalamaları, normalize ağırlıklar ve toplam."""
    oranlar: dict[Kategori, float] = {}
    for kategori in AGIRLIKLAR:
        degerler = [d.oran for d in degerlendirmeler if d.kategori == kategori]
        if degerler:
            oranlar[kategori] = sum(degerler) / len(degerler)
    if not oranlar:
        return [], None
    toplam = sum(AGIRLIKLAR[k] for k in oranlar)
    skor = round(100 * sum(AGIRLIKLAR[k] * oran for k, oran in oranlar.items()) / toplam, 1)
    if any(d.oran < 1 for d in degerlendirmeler):
        skor = min(skor, 99.9)  # Eksik varken 100'e yuvarlanmaz.
    kategoriler = [
        KategoriSonucu(
            kategori=k,
            temel_agirlik=AGIRLIKLAR[k],
            normalize_agirlik=round(100 * AGIRLIKLAR[k] / toplam, 2),
            oran=round(oran, 4),
            puan=round(100 * AGIRLIKLAR[k] * oran / toplam, 2),
        )
        for k, oran in oranlar.items()
    ]
    return kategoriler, min(100.0, skor)


class UyumSonucu(_CiktiModeli):
    """Skor ve türetilen listeler her doğrulamada değerlendirmelerden yeniden hesaplanır.

    Böylece `model_dump_json` çıktısı geri yüklenebilir, fakat skoru, kategorileri veya
    hesaplanan listeleri değiştirilmiş bir JSON reddedilir.
    """

    ilan_id: str
    durum: Literal["hesaplandi", "gecerli_gereksinim_yok", "dogrulanmis_cv_bilgisi_yok"]
    skor: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    kategoriler: list[KategoriSonucu] = Field(default_factory=list)
    degerlendirmeler: list[GereksinimDegerlendirmesi] = Field(default_factory=list)
    dogrulanamayan_cv_alanlari: list[str] = Field(default_factory=list)
    atilan_ilan_maddesi: int = Field(default=0, ge=0)
    korunan_ozellik_nedeniyle_atilan: int = Field(default=0, ge=0)
    uyarilar: list[str] = Field(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def hesaplanan_alanlari_dogrula(cls, veri: Any, isleyici: ModelWrapValidatorHandler[Self]) -> Self:
        gelen: dict[str, Any] = {}
        if isinstance(veri, dict):
            gelen = {ad: veri[ad] for ad in cls.model_computed_fields if ad in veri}
            veri = {ad: deger for ad, deger in veri.items() if ad not in gelen}
        sonuc = isleyici(veri)
        for ad, deger in gelen.items():
            beklenen = getattr(sonuc, ad)
            if not isinstance(deger, list) or [
                d.model_dump() if isinstance(d, BaseModel) else d for d in deger
            ] != [d.model_dump() for d in beklenen]:
                raise ValueError("Hesaplanan alan değerlendirmelerle tutarsız.")
        return sonuc

    @model_validator(mode="after")
    def skoru_yeniden_hesapla(self) -> Self:
        if self.durum == "hesaplandi":
            beklenen = puanla(self.degerlendirmeler)
            if beklenen[1] is None:
                raise ValueError("Değerlendirme olmadan skor üretilemez.")
        else:
            beklenen = ([], None)
            if self.durum == "gecerli_gereksinim_yok" and self.degerlendirmeler:
                raise ValueError("Durum ile değerlendirmeler tutarsız.")
            if any(d.oran > 0 for d in self.degerlendirmeler):
                raise ValueError("Skor üretilmeyen sonuçta puanlı gereksinim olamaz.")
        if (self.kategoriler, self.skor) != beklenen:
            raise ValueError("Skor veya kategoriler değerlendirmelerle tutarsız.")
        return self

    @computed_field
    @property
    def guclu_yonler(self) -> list[GereksinimDegerlendirmesi]:
        return [d for d in self.degerlendirmeler if d.durum == "karsilandi"]

    @computed_field
    @property
    def eksik_gereksinimler(self) -> list[GereksinimDegerlendirmesi]:
        """Hiç karşılanmayan veya yalnızca kısmen karşılanan gereksinimler."""
        return [d for d in self.degerlendirmeler if d.durum in ("eksik", "kismi")]

    @computed_field
    @property
    def belirsiz_gereksinimler(self) -> list[GereksinimDegerlendirmesi]:
        return [d for d in self.degerlendirmeler if d.durum == "belirsiz"]


class _Bulgu(NamedTuple):
    durum: Durum
    oran: float
    kanitlar: list[str]
    aciklama: str


def _eksik(aciklama: str) -> _Bulgu:
    return _Bulgu("eksik", 0.0, [], aciklama)


_SIRA = {"karsilandi": 3, "kismi": 2, "belirsiz": 1, "eksik": 0}


def _en_iyi(bulgular: list[_Bulgu]) -> _Bulgu:
    return max(bulgular, key=lambda b: (_SIRA[b.durum], b.oran))


# --- Ad ve olumsuzluk sadeleştirme ---

_VEYA = re.compile(r"\s+(?:ve\s*/\s*veya|veya|ya\s+da|yahut|veyahut|or)\s+", re.IGNORECASE)
_VE = re.compile(r"\s+(?:ve|and)\s+", re.IGNORECASE)
_PARCA = re.compile(r"[,;|•]|\s[-–—]\s")

# Aynı teknolojinin yazımları tek ada, adı başka bir teknolojiyi içeren ürünler
# bölünemez tek kelimeye çevrilir ("React Native" içinde "React" aranmaz).
# Yalnızca gerçek eş adlar eklenmelidir; ilişkili teknolojiler eşdeğer değildir.
_ADLAR = (
    (r"c\s?sharp", "c#"),
    (r"cpp", "c++"),
    (r"objective[\s-]?c", "objectivec"),
    (r"react[\s-]?native", "reactnative"),
    (r"react(?:\.|\s)?js", "react"),
    (r"vue(?:\.|\s)?js", "vue"),
    (r"angular(?:\.|\s)js", "angularjs"),
    (r"node(?:\.|\s)js", "nodejs"),
    (r"next(?:\.|\s)js", "nextjs"),
    (r"express(?:\.|\s)js", "expressjs"),
    (r"java\s?script|js", "javascript"),
    (r"type\s?script", "typescript"),
    (r"asp\.?\s?net", "aspnet"),
    (r"\.net|dotnet", "dotnet"),
    (r"pl/sql", "plsql"),
    (r"t-sql", "tsql"),
    (r"no\s?sql", "nosql"),
    (r"(?:(?:ms|microsoft)\s)?sql\sserver|ms\s?sql", "sqlserver"),
    (r"postgres|postgre\ssql", "postgresql"),
    (r"k8s", "kubernetes"),
    (r"golang", "go"),
    (r"html5", "html"),
    (r"css3", "css"),
    (r"spring\s?boot", "springboot"),
    (r"azure\sdevops", "azuredevops"),
    (r"visual\sstudio\scode|vs\s?code", "vscode"),
    (r"google\scloud(?:\splatform)?", "gcp"),
    (r"amazon\sweb\sservices", "aws"),
    (r"sklearn|scikit\slearn", "scikit-learn"),
    (r"machine\slearning|makine\söğren(?:mesi|imi|me)", "makine öğrenmesi"),
    (r"restful\sapi", "rest api"),
)
# "JAVASCRIPT" Türkçe küçük harfte "javascrıpt" olur; desenler iki i'yi de kabul eder.
_AD_DESENI = re.compile(
    r"(?<!\w)(?:"
    + "|".join(f"(?P<a{no}>{desen.replace('i', '[iı]')})" for no, (desen, _) in enumerate(_ADLAR))
    + r"|(?P<js>\w+)\.js)(?!\w)"
)


def _ad_degistir(m: re.Match[str]) -> str:
    return f"{m['js']}js" if m["js"] else _ADLAR[int(m.lastgroup[1:])][1]


def _kanonik(metin: str) -> str:
    """Küçük harfe çevirir ve teknoloji adlarını tek yazıma indirger."""
    return _AD_DESENI.sub(_ad_degistir, kucuk_harf(metin).replace("’", "'"))


# Tek başına bilgisizlik beyanı olmayan işaretler çelişki sayılmaz.
_ZAYIF_OLUMSUZ = re.compile(
    r"(?<!\w)(?:dışında|hariç|haric|olmadan|henüz|henuz|planlıyorum|öğrenmek|istemiyorum)(?!\w)"
)


def _sade(metin: str) -> str:
    return olumsuzlugu_sadelestir(_kanonik(metin))


def _eslesir(ifade: str, metin: str, olumsuzu_reddet: bool) -> bool:
    """Sadeleştirilmiş iki metinde arar. "C", "C++" veya "R&D" içinde eşleşmez."""
    if not re.search(r"[+#&]", ifade):
        metin = re.sub(r"(?<![^\W_])[^\W_]+[+#]+", "¤", metin)
        if len(ifade) <= 2:
            metin = re.sub(r"(?<!\w)\w+[-&]\w+", "¤", metin)
    bicimler = dict.fromkeys((ifade, ifade.replace("ı", "i"), ifade.replace("i", "ı")))
    ara = olumlu_geciyor if olumsuzu_reddet else ifade_geciyor
    return any(ara(b, metin) for b in bicimler)


def _gecer(ifade: str, metin: str) -> bool:
    """Olumsuz bağlam dışında geçiyor mu?"""
    return _eslesir(_sade(ifade), _sade(metin), True)


def _var(ifade: str, metin: str) -> bool:
    """Bağlamdan bağımsız olarak geçiyor mu?"""
    return _eslesir(_kanonik(ifade), _kanonik(metin), False)


def _anahtar(metin: str) -> str:
    """Tekrar denetimi için yazım farklarını (eş ad, I/ı, tire, boşluk) giderir."""
    return " ".join(re.sub(r"[-–]", " ", _kanonik(metin)).replace("ı", "i").split())


def _kelimeler(metin: str) -> list[str]:
    return re.findall(r"[^\W_]+", kucuk_harf(metin))


def _tarih_uyar(beyan: date | None, kaynak: Gun | None) -> bool:
    """Yapılandırılmış tarih kaynaktakiyle aynı mı? Doğrulamada yıl başına indirgenmiş olabilir."""
    if beyan is None or kaynak is None:
        return beyan is None and kaynak is None
    return beyan.year == kaynak.yil and (
        beyan.month == (kaynak.ay or 1) or (beyan.month, beyan.day) == (1, 1)
    )


# --- CV kaynağı: kayıtların yeri, tarihleri ve güvenli alıntılar ---

# Tarih satırında kayda ait olmayan bir bilgi bulunmadığını gösteren dolgu kelimeleri.
_TARIH_DOLGU = frozenset(
    """tam yarı zamanlı part full time uzaktan hibrit ofis remote hybrid tarih tarihler tarihi dönem
    çalışma yıl ay türkiye turkey istanbul ankara izmir bursa antalya kocaeli konya adana eskişehir
    gaziantep kayseri mersin sakarya trabzon samsun denizli""".split()
)
_ALINTI_KELIMELERI = _TARIH_DOLGU | frozenset(
    """beceriler beceri becerilerim yetenekler yetkinlikler teknik deneyim deneyimi deneyimim
    tecrübe eğitim yabancı dil diller dili proje projeler sertifika sertifikalar bilgisi düzey
    düzeyde seviye seviyesi derecede ileri orta iyi çok temel başlangıç uzman akıcı ana anadil
    anadili üstü advanced expert fluent native intermediate upper good basic a1 a2 b1 b2 c1 c2 okuma
    yazma konuşma ve ile veya için olarak and with in skills languages biliyorum kullandım
    geliştirdim çalıştım lisans yüksek ön önlisans lise lisesi meslek anadolu teknik fen doktora
    bölümü bölüm programı fakültesi üniversitesi mezun mezunu mezuniyet öğrenci öğrencisi sınıf
    halen hâlen devam ediyor etmekte günümüz bugün beri bu yana itibaren since present current now
    to bitiş staj stajı stajyer""".split()
)
_GIZLI = "[hassas içerik gizlendi]"
_BILINEN_ADLAR = BILINEN_TEKNOLOJILER | {
    k for _, yeni in _ADLAR for k in re.findall(r"[^\W_]+", yeni)
}


class _Kayit(NamedTuple):
    satir: int  # ana değerin (pozisyon, program) satırı
    kapsam: tuple[int, ...]  # ana satır ve varsa bitişik kurum satırı


class _Kaynak:
    """Maskeli CV metninin satırları ve doğrulanmış kayıtların bu satırlardaki yeri.

    Tarih yalnızca ait olduğu kayda bağlanır: önce kaydın kendi satırı, yoksa bitişik ve
    başka bilgi içermeyen bir tarih satırı. Sahibi belirsiz tarih hiçbir kayda verilmez.
    """

    def __init__(self, metin: str, cv: CVYapisi, ilan_metni: str) -> None:
        self.satirlar = mantiksal_satirlar(metin)
        self._sade = [_sade(s) for s in self.satirlar]
        self._kanonik = [_kanonik(s) for s in self.satirlar]
        self._basliklar = {i for i, s in enumerate(self.satirlar) if bolum_basligi(s)}
        self._sozluk = self._sozluk_kur(cv, ilan_metni)
        self.isler = self._yerlestir(
            [(k.pozisyon, k.kurum, k) for k in cv.is_deneyimleri], yan_zorunlu=True
        )
        self.egitimler = self._yerlestir(
            [(k.program, k.kurum, k) for k in cv.egitim_bilgileri], yan_zorunlu=False
        )
        digerleri = self._yerlestir(
            [(k.ad, None, k) for k in (*cv.projeler, *cv.sertifikalar)], yan_zorunlu=False
        )
        # Beceri listesinde geçen bir proje/sertifika adı iş kaydını bölmemeli.
        kayitlar = [k for k in (*self.isler, *self.egitimler) if k]
        dolu = {i for k in kayitlar for i in k.kapsam}
        kayitlar += [k for k in digerleri if k and k.satir not in dolu]
        self._kayitlar = sorted(set(kayitlar), key=lambda k: (min(k.kapsam), k.satir))
        self._sahip = self._tarihleri_bagla([k for k in (*self.isler, *self.egitimler) if k])

    @staticmethod
    def _sozluk_kur(cv: CVYapisi, ilan_metni: str) -> set[str]:
        """Alıntıda görünebilecek kelimeler.

        Model bir kişi adını veya hassas bilgiyi beceri, kurum ya da unvan alanına yazmış
        olabilir. Bu yüzden alan adı tek başına yeterli değildir: beceriler yalnızca ilanda
        geçiyorsa veya biliniyorsa, çok kelimeli değerler mesleki bir kelime taşıyorsa gösterilir.
        """
        ilan = set(_kelimeler(ilan_metni)) | _BILINEN_ADLAR

        def mesleki(kelime: str) -> bool:
            return mesleki_kelime_mi(kelime) or (kelime in ilan and not on_ad_mi(kelime))

        def izinli(alan: str, deger: str) -> list[str]:
            if korunan_ozellik_iceriyor(deger) or kisisel_verileri_maskele(deger) != deger:
                return []
            ham = re.findall(r"[^\W_]+", deger)
            kelimeler = [kucuk_harf(k) for k in ham]
            if alan == "aciklama":  # Büyük harfli kelime kişi adı olabilir.
                return [k for h, k in zip(ham, kelimeler) if h[0].islower() and not on_ad_mi(k)]
            if alan == "dil":
                return kelimeler if _diller(deger) else []
            if alan == "seviye":
                return kelimeler if _duzey_bul(deger) else []
            if alan == "derece":
                return kelimeler if _dereceler(deger)[0] else []
            secili = [k for k in kelimeler if mesleki(k)]
            if alan in ("ad", "teknolojiler") or any(map(on_ad_mi, kelimeler)):
                return secili
            if len(kelimeler) > 1 and (alan == "pozisyon" or not secili):
                return secili
            return kelimeler

        sozluk = {k for k in _ALINTI_KELIMELERI | ilan if not on_ad_mi(k)}
        for kayitlar in cv.model_dump(mode="python", exclude={"kisisel_bilgiler"}).values():
            for kayit in kayitlar:
                for alan, deger in kayit.items():
                    for metin in deger if isinstance(deger, list) else [deger]:
                        if isinstance(metin, str):
                            sozluk.update(izinli(alan, metin))
        return sozluk

    # Yerleştirme

    def _gecer(self, ifade: str, sira: int) -> bool:
        return 0 <= sira < len(self.satirlar) and _eslesir(_sade(ifade), self._sade[sira], True)

    def _yerlestir(self, kayitlar: list[tuple], yan_zorunlu: bool) -> list[_Kayit | None]:
        analar = {ana for ana, _, _ in kayitlar if ana}
        yanlar = {yan for _, yan, _ in kayitlar if yan}
        return [self._yerini_bul(*k, analar, yanlar, yan_zorunlu) for k in kayitlar]

    def _yerini_bul(
        self, ana: str | None, yan: str | None, kayit: object, analar: set[str], yanlar: set[str], yan_zorunlu: bool
    ) -> _Kayit | None:
        if ana is None:
            ana, yan = yan, None
        if ana is None:
            return None
        # "Kıdemli Geliştirici" satırı "Geliştirici" kaydına ait değildir.
        uzunlar = [a for a in analar if a != ana and len(a) > len(ana) and _var(ana, a)]
        tarihler = (getattr(kayit, "baslangic_tarihi", None), getattr(kayit, "bitis_tarihi", None))
        yillar = {str(t.year) for t in tarihler if t}
        dereceler = set(_dereceler(getattr(kayit, "derece", None) or "")[0])
        en_iyi: tuple[float, _Kayit] | None = None
        for sira, satir in enumerate(self.satirlar):
            if not self._gecer(ana, sira) or any(_var(u, satir) for u in uzunlar):
                continue
            kapsam, puan = (sira,), 0.0
            if yan:
                komsu = next(
                    (
                        k
                        for k in (sira + 1, sira - 1)
                        if self._gecer(yan, k) and not any(self._gecer(a, k) for a in analar)
                    ),
                    None,
                )
                if self._gecer(yan, sira):
                    puan = 30
                elif komsu is not None:
                    puan, kapsam = 20, tuple(sorted((sira, komsu)))
                elif self._ust_kurum(sira, yanlar) == yan:
                    puan = 10  # Aynı kurumdaki birden çok pozisyon
                elif yan_zorunlu:
                    continue
            puan += 3 * bool(dereceler & set(_dereceler(satir)[0])) + sum(y in satir for y in yillar)
            if en_iyi is None or puan > en_iyi[0]:
                en_iyi = (puan, _Kayit(sira, kapsam))
        return en_iyi[1] if en_iyi else None

    def _ust_kurum(self, sira: int, yanlar: set[str]) -> str | None:
        for ust in range(sira - 1, -1, -1):
            if ust in self._basliklar:
                return None
            bulunan = [y for y in yanlar if self._gecer(y, ust)]
            if bulunan:
                return max(bulunan, key=len)
        return None

    def blok(self, kayit: _Kayit) -> list[int]:
        """Kaydın ilk satırından sonraki kayda veya bölüm başlığına kadar olan satırlar."""
        sinirlar = self._basliklar | {i for k in self._kayitlar for i in k.kapsam if k != kayit}
        son = max(kayit.kapsam) + 1
        while son < len(self.satirlar) and son not in sinirlar:
            son += 1
        return list(range(min(kayit.kapsam), son))

    def baslik_metni(self, kayit: _Kayit) -> str:
        """Kaydın unvan, kurum ve tarih satırları ile yalnızca çalışma biçimi/konum yazan satırları."""
        satirlar = {*kayit.kapsam, *self.tarihler(kayit)[1]}
        satirlar |= {i for i in self.blok(kayit) if set(_kelimeler(self.satirlar[i])) <= _TARIH_DOLGU}
        return "\n".join(self.satirlar[i] for i in sorted(satirlar))

    def staj_bolumunde(self, kayit: _Kayit) -> bool:
        baslik = max((b for b in self._basliklar if b < min(kayit.kapsam)), default=None)
        return baslik is not None and _kelimeler(self.satirlar[baslik])[0].startswith("staj")

    # Tarihler

    def _tarih_satiri(self, sira: int) -> list[Aralik]:
        """Yalnızca tarih (ve konum/çalışma biçimi) içeren satırın aralıkları."""
        if not 0 <= sira < len(self.satirlar) or sira in self._basliklar:
            return []
        parcalar = [p for p in re.split(r"[,;|•]", self.satirlar[sira]) if not korunan_ozellik_iceriyor(p)]
        araliklar, tekiller, metin = tarihleri_ayikla(" | ".join(parcalar))
        if tekiller:
            return []
        metin = re.sub(r"\(?\s*\d+\s*(?:yıl|ay)(?:\s+\d+\s*ay)?\s*\)?", " ", metin)
        return araliklar if set(_kelimeler(metin)) <= _TARIH_DOLGU else []

    def _tarihleri_bagla(self, kayitlar: list[_Kayit]) -> dict[_Kayit, tuple[list[Aralik], list[int]]]:
        sahip: dict[_Kayit, tuple[list[Aralik], list[int]]] = {}
        for kayit in kayitlar:
            # Pozisyonun kendi satırı, kurumun genel tarihinden önceliklidir.
            for sira in (kayit.satir, *kayit.kapsam):
                if araliklar := araliklari_bul(self.satirlar[sira]):
                    sahip[kayit] = (araliklar, [sira])
                    break
            else:
                son = max(kayit.kapsam)
                ikili = " ".join(self.satirlar[son + 1: son + 3])
                if m := ETIKETLI_ARALIK.match(tarih_metni(ikili)):
                    if not {son + 1, son + 2} & {i for k in self._kayitlar for i in k.kapsam}:
                        sahip[kayit] = (araliklari_bul(m.group()), [son + 1, son + 2])
        tarihsiz = [k for k in self._kayitlar if k not in sahip]
        dolu = {i for k in self._kayitlar for i in k.kapsam} | {i for _, s in sahip.values() for i in s}

        adaylar = []
        for sira in range(len(self.satirlar)):
            if sira in dolu or not (araliklar := self._tarih_satiri(sira)):
                continue
            onceki = next((k for k in tarihsiz if max(k.kapsam) == sira - 1), None)
            sonraki = next((k for k in tarihsiz if min(k.kapsam) == sira + 1), None)
            bolum = max((b for b in self._basliklar if b < sira), default=-1)
            adaylar.append((sira, araliklar, onceki, sonraki, bolum))
        for sira, araliklar, onceki, sonraki, bolum in adaylar:
            if onceki and sonraki:
                # İki kayıt arasındaki tarihin sahibini bölümün geri kalan düzeni belirler.
                yonler = {bool(o) for _, _, o, s, b in adaylar if b == bolum and bool(o) != bool(s)}
                if len(yonler) != 1:
                    continue
                hedef = onceki if yonler.pop() else sonraki
            else:
                hedef = onceki or sonraki
            if hedef and hedef not in sahip:
                sahip[hedef] = (araliklar, [sira])
        return sahip

    def tarihler(self, kayit: _Kayit) -> tuple[list[Aralik], list[int]]:
        return self._sahip.get(kayit, ([], []))

    # Kanıtlar

    def olumlu_satir(self, ifade: str) -> str | None:
        """İfadenin olumlu geçtiği ilk satır; yoksa satır sonunda bölünmüş hali."""
        aranan = _sade(ifade)
        for satir, sade in zip(self.satirlar, self._sade):
            if _eslesir(aranan, sade, True):
                return satir
        if " " in aranan:
            for no in range(len(self.satirlar) - 1):
                if _eslesir(aranan, f"{self._sade[no]} {self._sade[no + 1]}", True):
                    return f"{self.satirlar[no]} {self.satirlar[no + 1]}"
        return None

    def celiskili(self, ifade: str) -> bool:
        """CV'nin bir yerinde ifade için açık bir bilgisizlik beyanı var mı?"""
        aranan, aranan_sade = _kanonik(ifade), _sade(ifade)
        return any(
            _eslesir(aranan, kanonik, False)
            and not _eslesir(aranan_sade, _ZAYIF_OLUMSUZ.sub(" ", sade), True)
            for kanonik, sade in zip(self._kanonik, self._sade)
        )

    def _guvenli(self, parca: str, yillar: set[int]) -> bool:
        if korunan_ozellik_iceriyor(parca):
            return False
        metin = re.sub(
            TARIH,
            lambda m: " " if int(re.search(YIL, m.group()).group()) in yillar else " ¤9999 ",
            tarih_metni(parca),
        )
        metin = re.sub(AY if yillar else r"(?!)", " ", metin)
        return all(
            k in self._sozluk or (k.isdigit() and len(k) == 1)
            for k in re.findall(r"[^\W_]+", re.sub(r"'[^\W\d]+", " ", metin))
        )

    def alinti(self, satir: str, ifade: str = "", yillar: set[int] = frozenset(), cv_degeri: bool = False) -> str:
        """Satırdan yalnızca doğrulanmış mesleki içerik taşıyan birebir parçayı alır.

        Ad, doğum tarihi, sağlık bilgisi gibi doğrulanmış alanlarda bulunmayan içerik
        desenle yakalanmasa bile alıntıya girmez. `cv_degeri`, ifadenin ilandan değil modelin
        doldurduğu bir CV alanından geldiğini belirtir; böyle bir ifade kendiliğinden güvenli sayılmaz.
        """
        if ifade and korunan_ozellik_iceriyor(ifade):
            return _GIZLI
        tarihli = tarih_metni(satir)  # "09/18 - 09/22" bölünmeden önce dört haneli yıla çevrilmelidir.
        if not ifade and re.search(YIL, tarihli) and all(self._guvenli(p, yillar) for p in (satir, *_PARCA.split(tarihli))):
            return satir.strip(" ,;|•")
        sinirlar = [0, *(x for m in _PARCA.finditer(satir) for x in m.span()), len(satir)]
        parcalar = list(zip(sinirlar[::2], sinirlar[1::2]))
        guvenli = [self._guvenli(satir[a:b], yillar) for a, b in parcalar]
        for no, (a, b) in enumerate(parcalar):
            ilgili = _var(ifade, satir[a:b]) if ifade else re.search(YIL, tarih_metni(satir[a:b]))
            if not (ilgili and guvenli[no]):
                continue
            bas = son = no
            while bas > 0 and guvenli[bas - 1]:
                bas -= 1
            while son + 1 < len(parcalar) and guvenli[son + 1]:
                son += 1
            return satir[parcalar[bas][0]: parcalar[son][1]].strip(" ,;|•")
        kelimeler = list(re.finditer(r"\S+", satir))
        if cv_degeri:  # Değerin yalnızca güvenli kelimelerden oluşan en uzun bölümü
            degerler = set(_kelimeler(ifade))
            en_uzun: list[re.Match[str]] = []
            dizi: list[re.Match[str]] = []
            for kelime in kelimeler:
                icerik = _kelimeler(kelime.group())
                uygun = icerik and set(icerik) <= degerler and self._guvenli(kelime.group(), yillar)
                dizi = [*dizi, kelime] if uygun else []
                en_uzun = max(en_uzun, dizi, key=len)
            if en_uzun:
                return satir[en_uzun[0].start(): en_uzun[-1].end()].strip(",;:|•()")
            return _GIZLI
        # Parça güvenli değilse yalnızca ilandaki ifadeyle eşleşen kelimeler gösterilir.
        for uzunluk in range(1, len(ifade.split()) + 3 if ifade else 1):
            for no in range(len(kelimeler) - uzunluk + 1):
                pencere = satir[kelimeler[no].start(): kelimeler[no + uzunluk - 1].end()].strip(",;:|•()")
                if _var(ifade, pencere) and not korunan_ozellik_iceriyor(pencere):
                    return pencere
        return _GIZLI


# --- İlan satırları ---


def _govde(satir: str) -> str:
    """Madde işaretini, "Yabancı dil:" gibi kısa başlığı ve son noktayı atar."""
    return re.sub(r"^[^:,(]{1,30}:\s+", "", satir.strip(" -–•*\t")).rstrip(" .")


def _ilan_satiri(madde: Gereksinim, ilan: Ilan) -> str:
    """Kanıtın geçtiği satır. Birden çok satırda geçiyorsa olumlu olan, sonra da ifadeyi
    tek başına şart koşan satır seçilir; böylece ayrı bir şart "veya"ya dönüşmez."""
    adaylar = [s for s in mantiksal_satirlar(f"{ilan.baslik}\n{ilan.metin}") if _var(madde.kanit, s)]
    if not adaylar:
        return " ".join(madde.kanit.split())
    anahtar = {_anahtar(madde.ifade)}

    def oncelik(satir: str) -> tuple[bool, bool]:
        tek = any({_anahtar(s) for s in b.secenekler} == anahtar for b in _beceri_gruplari(_govde(satir)))
        return sart_olumlu(madde, satir), tek

    return max(adaylar, key=oncelik)


def _ilan_alintisi(madde: Gereksinim) -> str:
    return kisisel_verileri_maskele(madde.kanit)


def _tercih_mi(ifade: str, satir: str) -> bool:
    return any(
        "tercih" in kucuk_harf(parca) and ifade_geciyor(ifade, parca)
        for parca in re.split(r"[,;]", satir)
    )


# --- Beceriler ---

_ILERI = frozenset("ileri uzman advanced expert".split())
_NITELEYICI = _ILERI | frozenset(
    """temel iyi çok orta düzey düzeyde düzeyinde seviye seviyede seviyesinde derecede
    bilgi bilgisi bilgisine bilen konusunda konularında deneyim deneyimi deneyimli tecrübe
    tecrübesi tecrübeli yetkin yetkinlik yetkinliği hakim hâkim hakimiyet sahip olmak olan
    becerisi en az tercihen tercih sebebi sebebidir zorunlu zorunludur şart şarttır gerekli
    gereklidir""".split()
)
_YIL_IFADESI = re.compile(r"(?:en\s+az\s+)?\d+(?:\s*[-–]\s*\d+)?\s*\+?\s*yıl(?:lık)?", re.IGNORECASE)
_BIRI = re.compile(
    r"\s+(?:[^\W\d_]+l[ae]r[ıi]n?d[ae]n\s+)?(?:en\s+az\s+|herhangi\s+)?bir(?:i|ini|ine|inde|isi|isini|isine)(?!\w)",
    re.IGNORECASE,
)
# Birbirinin yerine istenebilen teknolojiler. "A, B veya C" ve "A/B" yalnızca bütün
# öğeler aynı sınıftaysa kesin olarak seçenek listesi sayılır.
_SINIFLAR = tuple(
    frozenset(satir.split("|"))
    for satir in (
        "python|java|go|c|c++|c#|javascript|typescript|php|ruby|rust|kotlin|swift|scala|r|dart|perl|matlab|objectivec",
        "aws|azure|gcp",
        "postgresql|mysql|oracle|sqlserver|mariadb|sqlite|mongodb",
        "react|angular|vue|svelte",
        "django|flask|fastapi|springboot|laravel|aspnet|expressjs",
        "power bi|tableau|qlik|looker",
        "redis|memcached",
        "pytorch|tensorflow|keras",
        "jenkins|gitlab ci|github actions",
    )
)


class _Beceri(NamedTuple):
    secenekler: tuple[str, ...]
    ileri: bool = False
    # "Git, Docker, Redis veya Memcached": ilişkinin VE mi VEYA mı olduğu belirsiz komşular
    iliskili: tuple[str, ...] = ()

    @property
    def anahtar(self) -> frozenset[str]:
        return frozenset(map(_anahtar, self.secenekler))


def _ayni_sinif(adlar: list[str]) -> bool:
    anahtarlar = set(map(_anahtar, adlar))
    return any(anahtarlar <= sinif for sinif in _SINIFLAR)


def _beceri_temizle(metin: str) -> str:
    """Baştaki ve sondaki niteleyicileri atar: "ileri düzey Excel bilgisi" → "Excel"."""
    kelimeler = _YIL_IFADESI.sub(" ", metin).strip(" ;:-•").rstrip(" .").split()

    def niteleyici(kelime: str) -> bool:
        return kucuk_harf(kelime).strip("().:") in _NITELEYICI

    while kelimeler and niteleyici(kelimeler[0]):
        kelimeler.pop(0)
    while kelimeler and niteleyici(kelimeler[-1]):
        kelimeler.pop()
    # "Python ile (çalışma)": edat beceri adının parçası değildir.
    return re.sub(r"\s+ile(?:\s+(?:çalış\w*|ilgili))?$", "", " ".join(kelimeler), flags=re.IGNORECASE)


def _secenekler(metin: str) -> list[str]:
    """ "veya" ve aynı sınıftaki "/" ile ayrılmış seçenekler."""
    sonuc = []
    for parca in _VEYA.split(metin):
        temiz = _beceri_temizle(re.sub(r"\s*/\s*", "/", parca))
        bolunmus = temiz.split("/")
        sonuc += bolunmus if len(bolunmus) > 1 and _ayni_sinif(bolunmus) else [temiz]
    return [s for s in sonuc if s and not korunan_ozellik_iceriyor(s)]


def _beceri_gruplari(metin: str) -> list[_Beceri]:
    """Metni ayrı ayrı gereken becerilere böler.

    "Python veya Java ve Git" → {Python | Java}, {Git}
    "Python ve Java dillerinden biri" → {Python | Java}
    """
    metin = _VEYA.sub(" veya ", metin)  # "ve/veya", "ve" ayırıcısına takılmasın
    if biri := _BIRI.search(metin):
        liste, kalan = metin[: biri.start()], metin[biri.end():]
        secenekler = [s for p in re.split(r"[,;]", _VE.sub(",", liste)) for s in _secenekler(p)]
        return ([_Beceri(tuple(secenekler))] if secenekler else []) + _beceri_gruplari(kalan)

    gruplar: list[_Beceri] = []
    for bolum in _VE.split(metin):
        bekleyen: list[str] = []
        for parca in re.split(r"[,;]", bolum):
            secenekler = _secenekler(parca)
            if len(secenekler) < 2:
                bekleyen += secenekler
            elif not _VEYA.search(parca) or not bekleyen:
                gruplar += [_Beceri((b,)) for b in bekleyen] + [_Beceri(tuple(secenekler))]
                bekleyen = []
            elif _ayni_sinif(bekleyen + secenekler):
                gruplar.append(_Beceri(tuple(bekleyen + secenekler)))
                bekleyen = []
            else:
                hepsi = bekleyen + secenekler
                gruplar += [
                    _Beceri((b,), iliskili=tuple(h for h in hepsi if h != b)) for b in bekleyen
                ]
                gruplar.append(_Beceri(tuple(secenekler), iliskili=tuple(bekleyen)))
                bekleyen = []
        gruplar += [_Beceri((b,)) for b in bekleyen]
    return gruplar


def _becerileri_ayristir(madde: Gereksinim, satir: str) -> list[_Beceri]:
    kanit_gruplari = _beceri_gruplari(_govde(madde.kanit))
    satir_gruplari = [b for b in _beceri_gruplari(_govde(satir)) if len(b.secenekler) > 1 or b.iliskili]
    sonuc = []
    for grup in _beceri_gruplari(madde.ifade):
        adaylar = [grup]
        if len(grup.secenekler) == 1 and not _var(grup.secenekler[0], madde.kanit):
            # "Python Django" ↔ "Python, Django": kanıttaki ayrı becerilere böl.
            ad = grup.secenekler[0]
            adaylar = [b for b in kanit_gruplari if any(_var(s, ad) for s in b.secenekler)] or [grup]
        for aday in adaylar:
            if len(aday.secenekler) == 1:
                # İlanda "Python veya Java" yazıyorsa tek başına çıkarılan "Python"
                # da bu seçenek grubuna bağlanır.
                aday = next((b for b in satir_gruplari if aday.anahtar <= b.anahtar), aday)
            ileri = any(
                _ILERI & set(_kelimeler(parca))
                for parca in re.split(r"[,;]|\s+ve\s+", f"{madde.ifade};{madde.kanit}")
                if any(_var(s, parca) for s in aday.secenekler)
            )
            sonuc.append(aday._replace(ileri=ileri))
    return sonuc


def _cv_beceri_alanlari(cv: CVYapisi) -> list[str]:
    alanlar = [b.ad for b in cv.teknik_beceriler]
    alanlar += [s.ad for s in cv.sertifikalar]
    for proje in cv.projeler:
        alanlar += [proje.ad, proje.aciklama, *proje.teknolojiler]
    for deneyim in cv.is_deneyimleri:
        alanlar += [deneyim.pozisyon, deneyim.aciklama]
    return [a for a in alanlar if a]


def _tek_beceri(ad: str, ileri: bool, alanlar: list[str], kaynak: _Kaynak) -> _Bulgu:
    # Hem yapılandırılmış alanda hem kaynak metinde olumlu geçiş aranır.
    satir = kaynak.olumlu_satir(ad) if any(_gecer(ad, alan) for alan in alanlar) else None
    if satir is None:
        parcalar = ad.split("/")
        if len(parcalar) > 1 and all(parcalar):  # "HTML/CSS" ↔ "HTML, CSS"
            bulgular = [_tek_beceri(p, ileri, alanlar, kaynak) for p in parcalar]
            kanitlar = list(dict.fromkeys(k for b in bulgular for k in b.kanitlar))
            if all(b.durum == "karsilandi" for b in bulgular):
                return _Bulgu("karsilandi", 1.0, kanitlar, f"CV'de kanıtlandı: {ad}.")
            if kanitlar:
                return _Bulgu("belirsiz", 0.0, kanitlar, f"{ad} yalnızca kısmen kanıtlandı.")
        return _eksik("CV'de doğrulanmış kanıt bulunamadı.")
    if kaynak.celiskili(ad):
        return _Bulgu("belirsiz", 0.0, [kaynak.alinti(satir, ad)], f"CV'de {ad} hakkında çelişkili ifadeler var.")
    if ileri:
        ileri_satir = next(
            (
                s
                for s in kaynak.satirlar
                for p in _PARCA.split(s)
                if _ILERI & set(_kelimeler(p)) and _gecer(ad, p)
            ),
            None,
        )
        if ileri_satir is None:
            return _Bulgu(
                "belirsiz",
                0.0,
                [kaynak.alinti(satir, ad)],
                "Beceri CV'de var; istenen ileri düzey doğrulanamadı.",
            )
        satir = ileri_satir
    return _Bulgu("karsilandi", 1.0, [kaynak.alinti(satir, ad)], f"CV'de kanıtlandı: {ad}.")


def _beceri_degerlendir(beceri: _Beceri, cv: CVYapisi, kaynak: _Kaynak) -> _Bulgu:
    alanlar = _cv_beceri_alanlari(cv)
    bulgu = _en_iyi([_tek_beceri(s, beceri.ileri, alanlar, kaynak) for s in beceri.secenekler])
    if bulgu.durum == "eksik" and any(
        _tek_beceri(s, False, alanlar, kaynak).durum == "karsilandi" for s in beceri.iliskili
    ):
        return _Bulgu(
            "belirsiz", 0.0, [], "CV'de yok; ilandaki listenin seçenek mi zorunluluk mu olduğu belirsiz."
        )
    return bulgu


# --- Diller ---

_DILLER = {
    ad: ad
    for ad in """ingilizce almanca fransızca ispanyolca italyanca rusça arapça çince japonca
    korece türkçe portekizce hollandaca farsça lehçe yunanca ukraynaca bulgarca romence
    isveççe norveççe danca fince macarca çekçe ibranice azerice kürtçe""".split()
} | {
    "english": "ingilizce", "german": "almanca", "french": "fransızca",
    "spanish": "ispanyolca", "italian": "italyanca", "russian": "rusça",
    "arabic": "arapça", "turkish": "türkçe", "felemenkçe": "hollandaca",
}  # fmt: skip
_DIL_DESENI = re.compile(rf"(?<!\w)({'|'.join(_DILLER)})(?!\w{{4}})")

# Seviye aralıkları: A1=1 ... C2=6, ana dil=7. Sözel düzeyler CEFR'de bir aralığa
# karşılık gelir; aralık gereksinimi kesin karşılamıyorsa sonuç belirsizdir.
_SOZEL_DUZEYLER = (
    (r"ana\s*dil\w*|native", (7, 7)),
    (r"orta[\s-]*üstü|üst[\s-]*orta|upper[\s-]*intermediate", (4, 4)),
    (r"çok\s+iyi|ileri|akıcı|advanced|fluent", (5, 6)),
    (r"iyi|good", (4, 5)),
    (r"orta|intermediate", (3, 4)),
    (r"başlangıç|temel|beginner|basic|elementary", (1, 2)),
)
_CEFR = {"a1": 1, "a2": 2, "b1": 3, "b2": 4, "c1": 5, "c2": 6}
_DUZEY_EKI = re.compile(r"(?:seviye|düzey|derece|level)\w*|[\s():.\-–/+]")


class _Duzey(NamedTuple):
    alt: int
    ust: int
    sozel: bool


def _duzey_bul(metin: str) -> _Duzey | None:
    metin = kucuk_harf(metin)
    araliklar = [(_CEFR[k], _CEFR[k]) for k in re.findall(r"(?<!\w)([abc][12])(?!\w)", metin)]
    sozel = not araliklar
    if sozel:
        for desen, aralik in _SOZEL_DUZEYLER:
            metin, sayi = re.subn(rf"(?<!\w)(?:{desen})(?!\w)", " ", metin)
            if sayi:
                araliklar.append(aralik)
    if not araliklar:
        return None
    return _Duzey(min(a for a, _ in araliklar), max(u for _, u in araliklar), sozel)


def _diller(metin: str) -> list[str]:
    return list(dict.fromkeys(_DILLER[d] for d in _DIL_DESENI.findall(kucuk_harf(metin))))


def _dil_parcasi(dil: str, metin: str) -> str | None:
    """Yalnızca bu dile ait parça: "İngilizce B2, Almanca A1" → "ingilizce b2"."""
    # Parantez içindeki virgüller parçayı bölmemeli.
    metin = re.sub(r"\([^)]*\)", lambda m: m.group().replace(",", " "), satirli_normalize(metin))
    parcalar = [p.strip() for p in re.split(r"[,;|•\n]|\s+(?:ve|veya|ya da)\s+", metin)]
    for sira, parca in enumerate(parcalar):
        if dil not in _diller(parca):
            continue
        if len(_diller(parca)) > 1:  # "İngilizce B2 Almanca A1"
            baslar = list(_DIL_DESENI.finditer(parca))
            for no, m in enumerate(baslar):
                if _DILLER[m.group(1)] == dil:
                    son = baslar[no + 1].start() if no + 1 < len(baslar) else len(parca)
                    return parca[m.start(): son]
        if _duzey_bul(parca) is None and sira + 1 < len(parcalar):
            sonraki = parcalar[sira + 1]
            kalan = _DUZEY_EKI.sub("", sonraki)
            # "İngilizce, B2" veya alt satırda yalnızca düzey yazan biçim.
            if _duzey_bul(sonraki) and len(kalan) <= 9 and len(sonraki.split()) <= 3 and not _diller(sonraki):
                return f"{parca} {sonraki}"
        return parca
    return None


def _dil_gruplari(satir: str) -> list[list[str]]:
    """Satırdaki dilleri "veya" seçeneklerine göre gruplar."""
    metin = kucuk_harf(satir)
    gruplar: list[list[str]] = []
    for bolum in _VE.split(_VEYA.sub(" veya ", metin)):
        bekleyen: list[str] = []
        for parca in re.split(r"[,;]", bolum):
            diller = _diller(parca)
            if len(diller) > 1 and re.search(r"\sveya\s|/", parca):
                gruplar.append(bekleyen + diller)
                bekleyen = []
            else:
                bekleyen += diller
        gruplar += [[d] for d in bekleyen]
    return gruplar


class _Dil(NamedTuple):
    secenekler: tuple[tuple[str, _Duzey | None, bool], ...]  # (dil, düzey, yalnız okuma)

    @property
    def anahtar(self) -> frozenset[str]:
        return frozenset(dil for dil, _, _ in self.secenekler)

    @property
    def zorluk(self) -> tuple[int, ...]:
        return tuple(d.alt if d else 0 for _, d, _ in sorted(self.secenekler, key=lambda s: s[0]))


def _ortak_duzeyler(satir: str) -> dict[str, _Duzey | None]:
    """Satırdaki her dilin düzeyi; "ve/veya" ile bağlı dillerde ortak düzey paylaşılır.

    Sondaki düzey öncekileri ("İngilizce veya Almanca (iyi)"), baştaki düzey sonrakileri
    ("iyi derecede İngilizce ve Almanca") niteler.
    """
    metin = _VEYA.sub(" veya ", kucuk_harf(satir))
    gecisler = list(_DIL_DESENI.finditer(metin))
    diller = [_DILLER[m.group(1)] for m in gecisler]
    duzeyler: list[_Duzey | None] = []
    basta: list[bool] = []
    for dil in diller:
        parca = _dil_parcasi(dil, satir) or dil
        duzeyler.append(_duzey_bul(parca))
        basta.append(_duzey_bul(_DIL_DESENI.split(parca)[0]) is not None)
    aralar = [metin[a.end(): b.start()] for a, b in zip(gecisler, gecisler[1:])]
    bagli = [bool(re.search(r"\s(?:ve|and|veya)\s|/", a)) and "tercih" not in a for a in aralar]
    for no in range(len(aralar) - 2, -1, -1):  # "A, B veya C": virgül de bağlaçtır
        bagli[no] = bagli[no] or (aralar[no].strip() == "," and bagli[no + 1])
    for no in range(len(aralar) - 1, -1, -1):
        if bagli[no] and duzeyler[no] is None and not basta[no + 1]:
            duzeyler[no] = duzeyler[no + 1]
    for no in range(len(aralar)):
        if bagli[no] and duzeyler[no + 1] is None and basta[no]:
            duzeyler[no + 1], basta[no + 1] = duzeyler[no], True
    return dict(zip(diller, duzeyler))


def _dilleri_ayristir(ifade: str, satir: str) -> list[_Dil]:
    istenen = set(_diller(ifade))
    duzeyler = _ortak_duzeyler(_govde(satir))
    sonuc = []
    for grup in _dil_gruplari(satir):
        if not istenen & set(grup):
            continue
        secenekler = []
        for dil in dict.fromkeys(grup):
            parca = _dil_parcasi(dil, _govde(satir)) or dil
            duzey = duzeyler.get(dil)
            secenekler.append((dil, duzey, duzey is None and "okuma" in parca))
        sonuc.append(_Dil(tuple(secenekler)))
    return sonuc


def _yalniz_dil(ad: str) -> bool:
    """ "Anadili Türkçe" bir dil şartıdır; "Türkçe NLP" değildir."""
    kalan = _DIL_DESENI.sub(" ", kucuk_harf(ad))
    for desen, _ in _SOZEL_DUZEYLER:
        kalan = re.sub(rf"(?<!\w)(?:{desen})(?!\w)", " ", kalan)
    kalan = re.sub(r"(?<!\w)[abc][12](?!\w)", " ", kalan)
    return bool(_diller(ad)) and not _DUZEY_EKI.sub("", kalan)


def _dil_degerlendir(gereksinim: _Dil, cv: CVYapisi, kaynak: _Kaynak) -> _Bulgu:
    satirlar = kaynak.satirlar
    bulgular = [_eksik("CV'de doğrulanmış dil bilgisi bulunamadı.")]
    for dil, istenen, okuma in gereksinim.secenekler:
        for kayit in cv.yabanci_diller:
            if not kayit.dil or dil not in _diller(kayit.dil):
                continue
            satir = kaynak.olumlu_satir(kayit.dil)
            if satir is None:
                continue
            kanitlar = [kaynak.alinti(satir, kayit.dil, cv_degeri=True)]
            if kaynak.celiskili(kayit.dil):
                bulgular.append(
                    _Bulgu("belirsiz", 0.0, kanitlar, f"CV'de {_dil_adi(dil)} hakkında çelişkili ifadeler var.")
                )
                continue
            sira = satirlar.index(satir) if satir in satirlar else len(satirlar)
            parca = _dil_parcasi(dil, "\n".join([satir, *satirlar[sira + 1: sira + 2]])) or ""
            duzey = _duzey_bul(parca)
            beyan = _duzey_bul(kayit.seviye or "")
            if beyan and beyan != duzey:
                duzey = None  # Seviye bu dile ait değil ya da metinle çelişiyor.
            elif duzey and _duzey_bul(satir) is None:
                kanitlar.append(kaynak.alinti(satirlar[sira + 1], kayit.seviye or "", cv_degeri=True))
            bulgular.append(_dil_karsilastir(dil, istenen, okuma, duzey, parca, kanitlar))
    return _en_iyi(bulgular)


def _dil_adi(dil: str) -> str:
    return ("İ" if dil[0] == "i" else dil[0].upper()) + dil[1:]


def _dil_karsilastir(
    dil: str, istenen: _Duzey | None, okuma: bool, duzey: _Duzey | None, parca: str, kanitlar: list[str]
) -> _Bulgu:
    ad = _dil_adi(dil)
    tamam = _Bulgu("karsilandi", 1.0, kanitlar, f"{ad} gereksinimi CV'de kanıtlandı.")
    belirsiz = _Bulgu("belirsiz", 0.0, kanitlar, f"{ad} CV'de var; istenen seviye doğrulanamadı.")
    if okuma:
        return tamam if "okuma" in parca or (duzey and duzey.alt >= 3) else belirsiz
    if istenen is None:
        return tamam
    if duzey is None:
        return belirsiz
    # Ana dil şartı kökene dayalı ayrım yaratmasın: C2 yeterli sayılır.
    esik = min(istenen.alt, 6)
    if duzey.alt >= esik:
        return tamam
    if duzey.ust < esik or (duzey.sozel and istenen.sozel):
        return _Bulgu("eksik", 0.0, kanitlar, f"{ad} CV'de var; seviye istenenin altında.")
    return belirsiz


# --- Eğitim ---

_LISE, _ON_LISANS, _LISANS, _YUKSEK, _DOKTORA = range(1, 6)
_DERECELER = (  # Sıra önemli: "yüksek lisans" ve "ön lisans", "lisans"tan önce aranır.
    (r"doktora|ph\.?\s?d\.?", _DOKTORA),
    (r"yüksek\s*lisans|lisansüstü|master|m\.?sc\.?|mba", _YUKSEK),
    (r"ön\s*-?\s*lisans|associate", _ON_LISANS),
    (r"lisans|bachelor|b\.?sc\.?", _LISANS),
    (r"lise(?:si|leri|sinden|lerinden|den)?", _LISE),
)
_EGITIM_DOLGU = frozenset(
    """eğitim eğitimi mezun mezunu mezunları mezuniyet mezuniyeti olmak olan bölüm bölümü
    bölümleri bölümlerinden bölümünden programı program fakülte fakülteleri fakültesi
    fakültelerinden üniversite üniversitelerin üniversitesi derecesi derecesinde düzeyinde
    en az tercihen tercih sebebi sebebidir öğrencisi öğrenci öğrencileri alanında
    alanlarında ilgili benzer seviyesinde yıllık""".split()
)
_SINIF = re.compile(r"\d\.?(?:\s*(?:veya|ve|ya da|,|-|–|/)\s*\d\.?)*\s*sınıf\w*")
_MEZUN_VEYA_OGRENCI = re.compile(
    r"mezun\w*\s*(?:veya|/)\s*(?:\w+\s+){0,3}?öğrenci|öğrenci\w*\s*(?:veya|/)\s*(?:\w+\s+){0,3}?mezun"
)
_MESLEK_LISESI = re.compile(r"(?:(?:meslek\w*|teknik|endüstri)\s+(?:ve\s+)?)+(?:anadolu\s+)?(?=lise)")
_DEVAM = re.compile(
    r"(?<!\w)(?:öğrenci\w*|halen|hâlen|devam\w*|günümüz|sınıf\w*|terk|present|ongoing|student)(?!\w)"
)

# Eğitimin tamamlanmadığını söyleyen ifadeler. `aday` süren eğitim olabilir; `basvuru` henüz başlamamıştır.
_TAMAMLANMAMIS = re.compile(
    r"(?<!\w)(?:(?P<aday>aday(?:[ıi](?:y[ıi]m)?|[ıi]m|lığı\w*|(?!\s*\w))|cand[iı]date(?!\s+(?!(?:[iı]n|at|of)\s)\w)|[iı]n\s+progress|sürüyor|tez\s+aşamasında)"
    r"|(?P<basvuru>başvur(?:dum|du|uyorum|uldu|u(?:m|su\w*)?)|appl[iı]ed\s+(?:to|for))"
    r"|(?:yarım\s+|yarıda\s+)?bırak(?:tı\w*|mış\w*|ıldı|ılmış\w*)|(?:yarım|yarıda)\s+kal(?:dı\w*|mış(?!\s*\w))|yarım(?=\W*$)"
    r"|kay(?:ıt|dı\w*)\s+dondurma|dondu(?:rdu\w*|ruldu|r(?:ul)?muş\w*(?!\s+(?!durum)\w))?|tamamla(?:n|na|ya)?ma(?:dı|mış|dan)\w*"
    r"|bitire?me(?:di|miş)\w*|bitmedi|diploma\w*\s+(?:yok|alma(?:dı|mış)\w*|alamadı\w*)|(?:beklenen|tahmini)\s+mezuniyet|mezuniyet\s+aşamasında\w*"
    r"|kay(?:ıt|dı\w*)\s+sil(?:dir|in)\w*|(?:okul|üniversite|program|bölüm)\w*d[ae]n\s+(?:ayrıl|çekil)(?:dı|di|mış|miş)\w*"
    r"|(?:eğitim|öğrenim|okul)\w*\s+ara\s+ver\w+|expected\s+graduat[iı]on|pursu[iı]ng|mezun\w*\s+(?:değ[iı]l\w*|ol(?:a|un)?ma(?:dı|mış)\w*)"
    r"|dropped\s+out|(?:not|never)\s+(?:completed|f[iı]n[iı]shed)|(?:[iı]ncomplete|unf[iı]n[iı]shed)(?!\s+\w)|w[iı]thdrew)(?!\w)"
)
_OKUL_SOZU = re.compile(r"(?<!\w)(?:eğitim|öğrenim|okul|bölüm|program|üniversite|fakülte|kayıt|kayd|tez)\w*")
_EK_SOZ = frozenset("bu henüz yapıldı yaptım yapılmıştır olarak değerlendiriliyor in at of".split())
# Derecenin kendisi olmayan programlar ve konu adları: "Yandal programını tamamlamadım", "Lisans tezi: Aday ilaçlar"
_BASKA_KONU = re.compile(
    r"(?<!\w)(?:(?:okul|üniversite|fakülte)\w*\s+(?:takım|kulü[bp]|koro|dergi|gazete)|erasmus|değişim|yaz\s|kurs|sertifika|yan\s?dal|(?:çift\s)?ana\s?dal|doçent|doktora\s+sonrası"
    r"|burs\w*\s+(?:programına\s+)?başvur|(?:tez|proje|konu|ders|ödül|danışman)\w*\s*:)"
)
_EGITIM_PARCASI = re.compile(r"[,;|•()]|\s[-–—/]\s|\.\s")
_ANILAN_DERECE = re.compile(
    "|".join(rf"(?P<d{no}>(?<!\w)(?:{desen}{'|doctoral' if no == _DOKTORA else ''})\w{{0,8}})" for desen, no in _DERECELER)
)


def _dereceler(metin: str) -> tuple[list[int], str]:
    """Metindeki dereceleri ve derece ifadeleri çıkarılmış metni döndürür."""
    metin, bulunan = kucuk_harf(metin), []
    for desen, derece in _DERECELER:
        metin, sayi = re.subn(rf"(?<!\w)(?:{desen})(?!\w)", " ", metin)
        if sayi:
            bulunan.append(derece)
    return bulunan, metin


def _alan_adi(metin: str) -> str:
    metin = re.sub(r"\([^)]*\)", " ", _dereceler(metin)[1])
    metin = re.sub(r"elektrik\s*(?:[-–/]|ve)\s*elektronik", "elektrik elektronik", metin)
    kelimeler = [k for k in re.findall(r"[^\W_]+", metin) if k not in _EGITIM_DOLGU]
    return " ".join(kelimeler)


class _EgitimSecenegi(NamedTuple):
    alan: str  # boşsa her bölüm kabul edilir
    derece: int | None


class _Egitim(NamedTuple):
    secenekler: tuple[_EgitimSecenegi, ...]
    acik_uclu: bool  # "ilgili bölüm" gibi sınırı belli olmayan seçenek
    ogrenci: bool
    siniflar: frozenset[str]
    universite: bool  # derece belirtmeyen "üniversite mezunu"
    mezun_da: bool = False  # "mezunu veya öğrencisi"
    meslek_lisesi: bool = False

    @property
    def anahtar(self) -> "_Egitim":
        return self._replace(secenekler=tuple(sorted(self.secenekler, key=str)))


def _egitimi_ayristir(metin: str) -> _Egitim | None:
    metin = kucuk_harf(_govde(metin))
    metin = re.sub(r"elektrik\s*/\s*elektronik", "elektrik-elektronik", metin)
    sinif = _SINIF.search(metin)
    siniflar = frozenset(re.findall(r"\d", sinif.group())) if sinif else frozenset()
    metin = _VEYA.sub(" veya ", _SINIF.sub(" ", metin))
    mezun_da = bool(_MEZUN_VEYA_OGRENCI.search(metin))
    meslek_lisesi = bool(_MESLEK_LISESI.search(metin))
    metin = _MESLEK_LISESI.sub("", metin)
    ogrenci = bool(sinif) or "öğrenci" in metin
    acik_uclu = bool(re.search(r"(?:ilgili|benzer)\s+\w*(?:bölüm|alan|fakülte|program)|bilimler", metin))

    ham: list[tuple[str, int | None]] = []
    for parca in re.split(r"[,;/]", metin.replace(" veya ", ",")):
        if re.search(r"deneyim|tecrübe|\bbilgisi|\bbilen|\byıl\b", parca) or korunan_ozellik_iceriyor(parca):
            continue  # Aynı cümledeki başka şartlar eğitim alanı değildir.
        dereceler, _ = _dereceler(parca)
        alan = _alan_adi(parca)
        if alan or dereceler:
            ham.append((alan, min(dereceler) if dereceler else None))

    alanlar = [alan for alan, _ in ham if alan]
    # "Bilgisayar veya Elektrik Mühendisliği": ortak son kelime ilk seçeneğe de eklenir.
    ortak = alanlar[-1].split()[-1] if len(alanlar) > 1 and " " in alanlar[-1] else ""
    secenekler: list[_EgitimSecenegi] = []
    for sira, (alan, derece) in enumerate(ham):
        if derece is None:  # Derece sondaki seçenekten öncekilere de uygulanır.
            sonraki = [d for _, d in ham[sira + 1:] if d]
            onceki = [d for _, d in ham[:sira] if d]
            derece = sonraki[0] if sonraki else onceki[-1] if onceki else None
        if alan:
            secenekler.append(_EgitimSecenegi(alan, derece))
            if ortak and " " not in alan:
                secenekler.append(_EgitimSecenegi(f"{alan} {ortak}", derece))
        elif alanlar:  # "Grafik Tasarım lisans veya ön lisans"
            secenekler += [_EgitimSecenegi(a, derece) for a in alanlar]
        elif not acik_uclu:
            secenekler.append(_EgitimSecenegi("", derece))
    universite = "üniversite" in metin and all(d is None for _, d in ham)
    if universite and not secenekler:
        secenekler.append(_EgitimSecenegi("", _LISANS))
    if not secenekler and acik_uclu:
        secenekler = [_EgitimSecenegi("", d) for _, d in ham if d]
    if not secenekler and not (ogrenci or acik_uclu):
        return None
    return _Egitim(
        tuple(dict.fromkeys(secenekler)), acik_uclu, ogrenci, siniflar, universite, mezun_da, meslek_lisesi
    )


def _alan_uyumu(istenen: str, program: str) -> Durum:
    if not istenen:
        return "karsilandi"
    if not program:
        return "belirsiz"
    if _anahtar(istenen) == _anahtar(program):
        return "karsilandi"
    if istenen in ("mühendislik", "mühendisliği"):
        return "karsilandi" if program.endswith("mühendisliği") else "eksik"
    # "İletişim" ↔ "Görsel İletişim Tasarımı": aynı bölüm olduğu varsayılmaz.
    return "belirsiz" if ifade_geciyor(istenen, program) or ifade_geciyor(program, istenen) else "eksik"


def _egitim_degerlendir(gereksinim: _Egitim, cv: CVYapisi, kaynak: _Kaynak, referans: date) -> _Bulgu:
    bulgular = [_eksik("CV'de bu gereksinimi karşılayan doğrulanmış eğitim bulunamadı.")]
    for kayit, yer in zip(cv.egitim_bilgileri, kaynak.egitimler):
        if yer is None:
            continue
        ana = kaynak.satirlar[yer.satir]
        # Ana satır önce gelir; blok komşu eğitim, iş veya bölüm başlığında biter.
        is_degerleri = [d for i in cv.is_deneyimleri for d in (i.pozisyon, i.kurum) if d and d != kayit.kurum]
        blok = []
        for i in kaynak.blok(yer):
            if i > max(yer.kapsam) + 2 or (
                i not in yer.kapsam and any(_var(d, kaynak.satirlar[i]) for d in is_degerleri)
            ):
                break
            blok.append(i)
        baglam = [ana, *(kaynak.satirlar[i] for i in blok if i != yer.satir)]
        yillar = {t.year for t in (kayit.baslangic_tarihi, kayit.bitis_tarihi) if t}
        kanitlar = [kaynak.alinti(ana, kayit.program or kayit.kurum or "", yillar, cv_degeri=True)]
        if not _dereceler(ana)[0] and kayit.derece:  # Derece alt satırda yazıyorsa o da kanıttır.
            kanitlar += [kaynak.alinti(s, kayit.derece, yillar, cv_degeri=True) for s in baglam[1:] if _var(kayit.derece, s)]
        mezuniyet = _mezuniyet(kayit, baglam, kaynak.tarihler(yer)[0], referans)
        durum, aciklama = _egitim_kaydi(gereksinim, kayit, baglam, mezuniyet)
        if durum != "eksik":
            bulgular.append(_Bulgu(durum, float(durum == "karsilandi"), kanitlar, aciklama))
    return _en_iyi(bulgular)


def _tamamlanmamis(kayit: EgitimBilgisi, baglam: list[str]) -> Literal["aday", "yarida"] | None:
    """Kaydın kendi derecesi için "doktora adayı", "yarım bıraktım" gibi bir ifade var mı?

    "Lisans mezunu, doktora adayı" lisansı düşürmez: ifade kendi parçasındaki dereceye, orada yoksa
    en son anılan dereceye aittir. Derece anmayan parçanın eğitimle ilgili olması gerekir.
    """
    kendi = set(_dereceler(kayit.derece or "")[0] or _dereceler(kayit.program or "")[0])
    kendi_adlari = _EK_SOZ | set(_kelimeler(f"{kayit.program or ''} {kayit.kurum or ''}"))
    son_derece, aday = None, False
    for no, satir in enumerate(map(kucuk_harf, baglam)):
        if no and kayit.kurum and "üniversite" in satir and not _var(kayit.kurum, satir):
            break  # Modelin çıkarmadığı başka bir eğitim başlıyor.
        for parca in _EGITIM_PARCASI.split(satir):
            anilanlar = [(d.start(), int(d.lastgroup[1:])) for d in _ANILAN_DERECE.finditer(parca)]
            kalan = _kelimeler(_OKUL_SOZU.sub(" ", _TAMAMLANMAMIS.sub(" ", parca)))
            ilgisiz = any(not k.isdigit() and k not in kendi_adlari for k in kalan)
            okulsuz = not _OKUL_SOZU.search(parca)
            for m in () if _BASKA_KONU.search(parca) else _TAMAMLANMAMIS.finditer(parca):
                # Kendinden önceki en yakın derece, yoksa parçadaki ilk derece
                derece = anilanlar[max(bisect_left(anilanlar, (m.start(),)) - 1, 0)][1] if anilanlar else son_derece
                if derece and kendi and derece not in kendi:
                    continue
                if not anilanlar and ilgisiz and (m["aday"] or m["basvuru"] or okulsuz):
                    continue  # "Yılın girişimi ödülü adayı", "İşi yarım bıraktım"
                # "Lisans adayı" henüz kayıtlı olmayabilir; doktora adayı yeterliği geçmiş öğrencidir.
                if not m["aday"] or (m["aday"].startswith("aday") and (derece or min(kendi, default=None)) != _DOKTORA):
                    return "yarida"
                aday = True
            son_derece = anilanlar[-1][1] if anilanlar else son_derece
    return "aday" if aday else None


def _mezuniyet(
    kayit: EgitimBilgisi, baglam: list[str], araliklar: list[Aralik], referans: date
) -> Literal["mezun", "suruyor", "belirsiz"]:
    """Mezuniyet yalnızca kaydın kendi satırlarındaki bilgiye dayanır."""
    normal = satirli_normalize("\n".join(baglam))
    bas, bit = kayit.baslangic_tarihi, kayit.bitis_tarihi
    if re.search(r"(?<!\w)terk(?!\w)", normal):
        return "belirsiz"
    if tamamlanmamis := _tamamlanmamis(kayit, baglam):
        bitti = (bit and bit <= referans) or any(a.bit and a.bit.yil < referans.year for a in araliklar)
        return "suruyor" if tamamlanmamis == "aday" and not bitti else "belirsiz"
    if _DEVAM.search(normal):
        return "suruyor"
    if araliklar:
        aralik = next((a for a in araliklar if _tarih_uyar(bas, a.bas) and _tarih_uyar(bit, a.bit)), None)
        if aralik is None and bas is None and bit is not None:
            aralik = next((a for a in araliklar if _tarih_uyar(bit, a.bit)), None)
        bitisler = [a.bit for a in araliklar]
        if any(b is None or (b.yil, b.ay or 1) > (referans.year, referans.month) for b in bitisler):
            return "suruyor"
        if aralik is None:
            return "belirsiz"  # Beyan edilen tarih bu kaydın satırında yok.
    elif bit is not None and not re.search(rf"(?<!\d){bit.year}(?!\d)", normal):
        return "belirsiz"
    if re.search(r"(?<!\w)mezun", normal):
        return "mezun"
    if bit is None:
        # Başlangıcı olup bitişi olmayan eğitimin tamamlandığı varsayılmaz.
        return "mezun" if bas is None else "belirsiz"
    if bit > referans:
        return "suruyor"
    # Yalnızca içinde bulunulan yıl yazıyorsa mezuniyet gerçekleşmemiş olabilir.
    return "belirsiz" if bit == date(referans.year, 1, 1) else "mezun"


def _egitim_kaydi(
    gereksinim: _Egitim, kayit: EgitimBilgisi, baglam: list[str], mezuniyet: str
) -> tuple[Durum, str]:
    # "Lisans" beyanı metindeki "Ön Lisans" ile doğrulanmış sayılmaz.
    normal = satirli_normalize("\n".join(baglam))
    metin_dereceleri = _dereceler(baglam[0])[0] or _dereceler(normal)[0]
    beyan = _dereceler(kayit.derece or "")[0] or _dereceler(kayit.program or "")[0]
    derece = beyan[0] if len(beyan) == 1 and beyan[0] in metin_dereceleri else None
    program = _alan_adi(kayit.program or "")

    uygunluk: list[Durum] = []
    for secenek in gereksinim.secenekler:
        alan = _alan_uyumu(secenek.alan, program)
        if alan == "eksik" and gereksinim.acik_uclu:
            alan = "belirsiz"
        seviye: Durum
        if secenek.derece is None:
            seviye = "karsilandi"
        elif derece is None:
            seviye = "belirsiz"
        elif secenek.derece == _LISE and gereksinim.meslek_lisesi:
            # Üst derece, meslek lisesi mezuniyetini kanıtlamaz.
            seviye = "belirsiz" if derece > _LISE else "karsilandi" if _MESLEK_LISESI.search(normal) else "eksik"
        elif derece >= secenek.derece:
            seviye = "karsilandi"
        else:
            seviye = "belirsiz" if gereksinim.universite and derece == _ON_LISANS else "eksik"
        uygunluk.append(min(alan, seviye, key=_SIRA.__getitem__))
    if not uygunluk:  # Yalnızca "öğrenci" yazan ya da bölümü açık uçlu şart
        uygunluk = ["belirsiz" if gereksinim.acik_uclu else "karsilandi"]
    sonuc = max(uygunluk, key=_SIRA.__getitem__)
    if sonuc == "eksik":
        return "eksik", ""
    if sonuc == "belirsiz":
        return "belirsiz", "Eğitimin bölümü veya derecesi ilandaki şartla kesin eşleştirilemedi."

    if mezuniyet == "mezun" and (gereksinim.mezun_da or not gereksinim.ogrenci):
        return "karsilandi", "Bölüm ve derece şartı CV'de kanıtlandı."
    if not gereksinim.ogrenci:
        return "belirsiz", "Bölüm uygun; mezuniyet CV'den doğrulanamadı."
    if mezuniyet != "suruyor":
        if mezuniyet == "mezun" and kayit.bitis_tarihi is not None:
            return "eksik", ""
        return "belirsiz", "Öğrencilik durumu CV'den doğrulanamadı."
    if gereksinim.siniflar:
        cv_sinifi = _SINIF.search(normal)
        if not cv_sinifi:
            return "belirsiz", "Sınıf bilgisi CV'den doğrulanamadı."
        if not gereksinim.siniflar & set(re.findall(r"\d", cv_sinifi.group())):
            return "eksik", ""
    return "karsilandi", "Öğrencilik durumu ve bölüm CV'de kanıtlandı."


# --- Deneyim ---

_DENEYIM_DOLGU = re.compile(
    r"(?<!\w)(?:\d+|en|az|minimum|asgari|yıl\w*|ilgili|deneyim\w*|tecrübe\w*|experience|sahip|olan|olmak"
    r"|olarak|alan\w*|konu\w*|sektör\w*|iş|benzer|pozisyon\w*|rol\w*|görev\w*|çalış\w*|tercih\w*|sebebi\w*"
    r"|profesyonel|mesleki|toplam|bir|bu|ile|için|aranan|nitelikler|gerekli\w*|zorunlu\w*|şart\w*"
    r"|staj\w*|dahil|hariç|harici|dışı\w*|tam|yarı|zamanlı|part|time|gönüllü\w*|freelance"
    r"|sayıl\w*|kabul|edil\w*|değerlendiril\w*|değil\w*)(?![\w+#])"
)
_KIDEM = frozenset("kıdemli stajyer junior senior uzun dönem yeni mezun manuel ilan".split())
_UNVAN_ES_ADLARI = {"developer": "geliştirici", "engineer": "mühendis", "software": "yazılım"}
_STAJ = re.compile(
    r"(?<!\w)(?:staj\w*(?!\w)(?!\s+(?:koordinat|sorumlu|yönetic|danışman))|intern|internship|trainee)(?!\w)"
)
_STAJ_DAHIL = re.compile(r"staj\w*\s+(?:\w+\s+){0,2}dahil(?!\w)(?!\s+değil)")
_PROFESYONEL = re.compile(
    r"(?<!\w)(?:profesyonel|professional|tam\s+zamanlı|full[\s-]time)\s+(?:\w+\s+){0,3}?"
    r"(?:deneyim|tecrübe|experience)"
)


def _staj_sayilmaz(ilan: Ilan, kanit: str) -> bool:
    """İlan stajı açıkça dışlıyor veya profesyonel deneyim istiyor mu?"""
    metin = _sade(ilan.metin)
    if _STAJ_DAHIL.search(metin):
        return False
    for cumle in re.split(r"[;\n]|\.(?=\s|$)", metin):
        if _STAJ.search(cumle) and not re.search(r"şart|zorunlu|gerek|aran", cumle):
            if re.search(r"(?<!\w)(?:hariç|haric|harici|dışı|dışında|yok|değil|exclud\w+)(?!\w)", cumle):
                return True
    return _PROFESYONEL.search(kucuk_harf(kanit)) is not None


_YARI_ZAMANLI = r"(?:yarı\s+zamanlı|part[\s-]time)"
_TAM_ZAMANLI = r"(?:tam\s+zamanlı|full[\s-]time)"
_DENEYIM_ADI = r"(?:\s+(?:deneyim|tecrübe|çalışma|iş)\w*)?"
_YARI_ZAMANLI_HARIC = re.compile(
    rf"(?<!\w){_YARI_ZAMANLI}{_DENEYIM_ADI}"
    rf"(?:\s*(?:,|ve|veya)\s*(?:staj\w*|gönüllü\w*|freelance){_DENEYIM_ADI}){{0,3}}\s+harici(?!\w)"
)
_TAM_ZAMANLI_SART = re.compile(rf"(?<!\w){_TAM_ZAMANLI}\s+(?:\w+\s+){{0,3}}?(?:deneyim|tecrübe|experience)")


def _yari_zamanli_sayilmaz(ilan: Ilan, kanit: str) -> bool:
    """İlan yarı zamanlı deneyimi açıkça dışlıyor veya tam zamanlı deneyim istiyor mu?"""
    return bool(_YARI_ZAMANLI_HARIC.search(_sade(ilan.metin)) or _TAM_ZAMANLI_SART.search(kucuk_harf(kanit)))


def _calisma_bicimi(metin: str) -> Literal["tam", "yari"] | None:
    """Kaydın başlık satırlarında açıkça yazan çalışma biçimi; yoksa veya çelişkiliyse None."""
    metin = kucuk_harf(metin)
    tam = re.search(rf"(?<!\w){_TAM_ZAMANLI}(?!\w)", metin)
    yari = re.search(rf"(?<!\w){_YARI_ZAMANLI}(?!\w)", metin)
    if bool(tam) == bool(yari):
        return None
    return "tam" if tam else "yari"


def _deneyim_konulari(kanit: str) -> list[_Beceri]:
    """ "3 yıl Python veya Java deneyimi" → {Python | Java}; genel şartta boş."""
    metin = _DENEYIM_DOLGU.sub(" ", _govde(kucuk_harf(kanit))).strip(" .()")
    # Dolgu kelimeleri silinince boşta kalan bağlaç ("yarı zamanlı ve staj hariç") konu değildir.
    metin = re.sub(r"^(?:(?:ve|veya)(?:\s+|$))+|(?:(?:^|\s+)(?:ve|veya))+$", "", metin)
    return _beceri_gruplari(metin)


def _konu_kanitli(konu: str, metin: str) -> bool:
    """Konu metinde olumlu geçiyor mu? Yalnızca uzun kelimelerde kök eşleşmesi kullanılır
    ("geliştirme" ↔ "geliştirici"); kısa teknoloji adları birebir aranır."""
    if _gecer(konu, metin):
        return True
    kokler = {
        kok
        for parca in re.split(r"[;,\n]|\.(?=\s|$)", _sade(metin))
        if not olumsuz_ifade_iceriyor(parca) and not korunan_ozellik_iceriyor(parca)
        for kelime in re.findall(r"[^\W_]{7,}", parca)
        for kok in tokenlestir(kelime)
    }
    kelimeler = _kanonik(konu).split()
    # Tek kelimelik konu çoğunlukla teknoloji adıdır; kök eşleşmesi yanlış eşdeğerlik üretir.
    return len(kelimeler) > 1 and all(
        _gecer(k, metin) or (len(k) >= 7 and set(tokenlestir(k)) <= kokler) for k in kelimeler
    )


def _unvan_kokleri(unvan: str) -> set[str]:
    kelimeler = [
        _UNVAN_ES_ADLARI.get(k, k)
        for k in _kelimeler(re.sub(r"\([^)]*\)", " ", unvan))
        if k not in _KIDEM and not korunan_ozellik_iceriyor(k)
    ]
    return set(tokenlestir(" ".join(kelimeler)))


def _ilgili_mi(
    kayit: IsDeneyimi, blok: str, ilan: Ilan, konular: list[_Beceri], zorunlular: list[_Beceri]
) -> bool:
    """Deneyimin ilanla ilgisi hem yapılandırılmış alanda hem kendi bloğunda kanıtlanmalı."""
    metin = "\n".join(d for d in (kayit.pozisyon, kayit.aciklama) if d)
    if konular:
        return all(
            any(_konu_kanitli(s, metin) and _konu_kanitli(s, blok) for s in konu.secenekler)
            for konu in konular
        )
    ilan_unvani = _unvan_kokleri(ilan.baslik)
    if ilan_unvani and ilan_unvani <= _unvan_kokleri(kayit.pozisyon or ""):
        return True
    eslesen = sum(any(_gecer(s, metin) and _gecer(s, blok) for s in b.secenekler) for b in zorunlular)
    return bool(zorunlular) and eslesen >= min(2, len(zorunlular))


def _kesin_aylar(aralik: Aralik, referans: date) -> set[int]:
    """Aralığın kesin kapsadığı ay numaraları.

    Yalnızca yıl yazan tarihlerde kesin olan en kısa süre alınır
    ("2020 - 2023" → 2021 ve 2022 yılları).
    """
    bas, bit = aralik
    bugun = referans.year * 12 + referans.month - 1
    ilk = bas.yil * 12 + bas.ay - 1 + ((bas.gun or 1) > 15) if bas.ay else (bas.yil + 1) * 12
    son = bugun if bit is None else bit.yil * 12 + (bit.ay or 1) - 1 + ((bit.gun or 1) >= 28)
    return set(range(ilk, min(son, bugun)))


def _deneyim_degerlendir(
    sart: "_Deneyim",
    cv: CVYapisi,
    kaynak: _Kaynak,
    ilan: Ilan,
    zorunlular: list[_Beceri],
    referans: date,
) -> _Bulgu:
    yil, kanit, konular = sart.yil, sart.kanit, sart.konular
    staj_sayilmaz = _staj_sayilmaz(ilan, kanit)
    aylar: set[int] = set()  # Küme birleşimi çakışan ayları bir kez sayar.
    kanitlar: list[str] = []
    belirsizler: list[str] = []
    yari_sayilmaz = _yari_zamanli_sayilmaz(ilan, kanit)
    sayilan_staj = dislanan_staj = dislanan_yari = bicimsiz = 0
    ayni_satir = Counter(yer.satir for yer in kaynak.isler if yer)
    for kayit, yer in zip(cv.is_deneyimleri, kaynak.isler):
        if yer is None:
            continue
        satir = kaynak.satirlar[yer.satir]
        araliklar, tarih_satirlari = kaynak.tarihler(yer)
        if ayni_satir[yer.satir] > 1 and len(araliklar) > 1:
            araliklar = []  # Tek satırda birden çok iş: hangi tarih kimin, belirsiz.
        aralik = next(
            (
                a
                for a in araliklar
                if _tarih_uyar(kayit.baslangic_tarihi, a.bas) and _tarih_uyar(kayit.bitis_tarihi, a.bit)
            ),
            None,
        )
        yillar = aralik.yillar if aralik else set()
        alinti = kaynak.alinti(satir, kayit.pozisyon or kayit.kurum or "", yillar, cv_degeri=True)
        blok = "\n".join(kaynak.satirlar[i] for i in kaynak.blok(yer))
        kesin = (
            _kesin_aylar(aralik, referans)
            if aralik and _ilgili_mi(kayit, blok, ilan, konular, zorunlular)
            else set()
        )
        staj = _STAJ.search(kucuk_harf(f"{kayit.pozisyon or ''}\n{satir}")) or kaynak.staj_bolumunde(yer)
        if kesin and staj and staj_sayilmaz:
            dislanan_staj += 1
            kesin = set()
        if kesin and yari_sayilmaz:
            bicim = _calisma_bicimi(kaynak.baslik_metni(yer))
            if bicim != "tam":  # Yazmayan çalışma biçimi tam zamanlı varsayılmaz.
                dislanan_yari += bicim == "yari"
                bicimsiz += bicim is None
                kesin = set()
        if not kesin:
            belirsizler.append(alinti)
            continue
        sayilan_staj += bool(staj)
        aylar |= kesin
        kanitlar.append(alinti)
        kanitlar += [
            kaynak.alinti(kaynak.satirlar[i], yillar=yillar) for i in tarih_satirlari if i != yer.satir
        ]

    kanitlar = list(dict.fromkeys(kanitlar))
    ek = f" {sayilan_staj} ilgili staj tam süreyle sayıldı." if sayilan_staj else ""
    if dislanan_staj:
        ek += f" {dislanan_staj} staj, ilan stajı kapsamadığı için sayılmadı."
    if dislanan_yari:
        ek += f" {dislanan_yari} yarı zamanlı deneyim, ilan kapsam dışı bıraktığı için sayılmadı."
    if bicimsiz:
        ek += f" {bicimsiz} deneyimin çalışma biçimi CV'de açıkça yazmadığı için sayılmadı."
    diger = len(belirsizler) - dislanan_staj - dislanan_yari - bicimsiz
    if diger and aylar:
        ek += (
            f" {diger} deneyim, ilgisi veya süresi doğrulanamadığı için sayılmadı."
        )
    if len(aylar) >= yil * 12:
        return _Bulgu("karsilandi", 1.0, kanitlar, f"Doğrulanan ilgili deneyim: {len(aylar)} ay.{ek}")
    if aylar:
        return _Bulgu(
            "kismi",
            len(aylar) / (yil * 12),
            kanitlar,
            f"Doğrulanan ilgili deneyim: {len(aylar)} ay; istenen: {yil * 12} ay.{ek}",
        )
    if belirsizler or cv.is_deneyimleri:
        return _Bulgu(
            "belirsiz",
            0.0,
            list(dict.fromkeys(belirsizler)),
            f"İstenen deneyimin ilgisi veya süresi doğrulanamadı.{ek}",
        )
    return _eksik("CV'de doğrulanmış iş deneyimi bulunamadı.")


# --- Şart türleri ---
# Model bir şartı yanlış listeye yazabilir veya birkaç listede tekrarlayabilir. Tür, listenin
# adından değil ilandaki ifadeden belirlenir.

SartTuru = Literal["beceri", "deneyim", "egitim", "belirsiz"]

_SART_AYIRAC = re.compile(
    r"\([^)]*\)"  # parantez içi bölünmez
    rf"|(?P<veya>{_VEYA.pattern})|(?P<ve>{_VE.pattern})|(?P<diger>\s*[,;]\s*|\.\s+(?=(?-i:[A-ZÇĞİÖŞÜ]))"
    # "Python bilen üniversite mezunu": ayraçsız iki şart
    r"|(?:(?<=\bbilen)|(?<=\bsahip)|(?<=\bdeneyimli)|(?<=\btecrübeli))\s+(?=[^,;]*\bmezun))",
    re.IGNORECASE,
)
_DENEYIM_SOZU = re.compile(r"(?<!\w)(?:deneyim|tecrübe|experience)\w*")
# "4 yıllık üniversite" öğrenim süresidir, deneyim süresi değildir.
_SURE = re.compile(
    r"(?<![\d.,])(\d{1,2})(?:\s*[-–]\s*\d+)?\s*\+?\s*"
    r"yıl(?!lık\s+(?:\w+\s+)?(?:üniversite|lisans|önlisans|fakülte|bölüm|yüksekokul|program|eğitim|öğrenim))\w*"
)
_UST_SINIR = re.compile(r"(?<!\w)(?:en\s+(?:fazla|çok)|maksimum|azami)\s*$")
_BECERI_SOZU = re.compile(r"(?<!\w)(?:bilgi(?:si|sine|ye)?|bilen|bilmek|hakim\w*|hâkim\w*|yetkin\w*|beceri\w*)(?!\w)")
_EGITIM_SOZU = re.compile(
    r"(?<!\w)mezun(?:u|lar|ları|larından)?(?!\w)"
    # Derece yalnızca ifadenin sonunda eğitim şartıdır: "lisans yönetimi" bir beceridir.
    r"|(?<!\w)(?:lisans|önlisans|lisansüstü|doktora|lise|üniversite)"
    r"(?:\s+(?:derece|düzey|seviye|eğitim|program|diploma|öğrenci|mezuniyet)\w*)*$"
    r"|(?<!\w)(?:bölüm|fakülte)(?:ü|leri|lerinden|ünden|si|sinden)?(?:\s+öğrenci\w*)?$"
    r"|(?<!\w)(?:öğrencisi|öğrencileri)$"
    r"|(?<!\w)(?:bachelor|master)(?:['’]?s)?\s+degree(?!\w)"
)
_COGUL_BOLUM = re.compile(r"(?<!\w)(?:bölüm|fakülte|program|alan)ler|(?<!\w)(?:program|alan)lar")


class _Sart(NamedTuple):
    tur: SartTuru
    metin: str  # verilen metnin birebir parçası


def _teknoloji_mi(metin: str) -> bool:
    kelimeler = _kanonik(_beceri_temizle(metin)).split()
    return bool(kelimeler) and all(k in _BILINEN_ADLAR or k in {"c++", "c#"} for k in kelimeler)


def _sartlara_ayir(metin: str) -> list[_Sart]:
    """Metni türü belli, birebir parçalara ayırır; hiçbir parça atılmaz.

    "Git bilgisi, Python ve Go ile 2 yıl deneyim, lisans mezunu" →
    beceri "Git bilgisi", deneyim "Python ve Go ile 2 yıl deneyim", eğitim "lisans mezunu".
    """
    ayiraclar = [m for m in _SART_AYIRAC.finditer(metin) if m.lastgroup]
    baslar = [0, *(m.end() for m in ayiraclar)]
    sonlar = [*(m.start() for m in ayiraclar), len(metin)]
    parcalar = [kucuk_harf(metin[b:s]) for b, s in zip(baslar, sonlar)]
    baglar = [m.lastgroup for m in ayiraclar]  # baglar[i]: i ile i+1 arasındaki ayraç
    adet = len(parcalar)
    turler: list[SartTuru] = [
        "egitim" if _EGITIM_SOZU.search(_beceri_temizle(p)) and not _SURE.search(p) else "beceri"
        for p in parcalar
    ]

    def serbest(i: int) -> bool:
        """Kendi başına şart bildirmeyen, komşusunun listesine ait olabilecek parça."""
        return (
            0 <= i < adet
            and turler[i] == "beceri"
            and not (_BECERI_SOZU.search(parcalar[i]) or _DENEYIM_SOZU.search(parcalar[i]))
            and not (_SURE.search(parcalar[i]) or _yalniz_dil(parcalar[i]))
        )

    def dolgu(i: int) -> bool:  # "staj hariç" gibi yalnızca deneyimi niteleyen parça
        return serbest(i) and not re.search(r"\w", _DENEYIM_DOLGU.sub(" ", parcalar[i]))

    # Her süre ayrı bir deneyim şartıdır; diğer türlerde komşu parçalar birlikte kalır.
    sart_no = [-1] * adet
    for i in reversed(range(adet)):
        parca = parcalar[i]
        sure = _SURE.search(parca)
        if sure is None:
            continue
        bas = son = i
        if not _DENEYIM_SOZU.search(parca):  # "2 yıl Java | ve | Spring deneyimi"
            while serbest(son + 1):
                son += 1
            if son + 1 < adet and turler[son + 1] == "beceri" and _DENEYIM_SOZU.search(parcalar[son + 1]):
                son += 1
            elif son + 1 == adet or turler[son + 1] != "deneyim":
                continue  # "2 yıl Python | ve | 3 yıl Java deneyimi" ise ortak "deneyimi" sonda
        if re.search(r"\w", _DENEYIM_DOLGU.sub(" ", parca[: sure.start()])) and bas and baglar[bas - 1] != "diger":
            while serbest(bas - 1):  # "Python, Go | ve | Django ile 2 yıl deneyim"
                bas -= 1
        while dolgu(son + 1):
            son += 1
        ust_sinir = _UST_SINIR.search(parca[: sure.start()])
        turler[bas : son + 1] = ["belirsiz" if ust_sinir else "deneyim"] * (son + 1 - bas)
        sart_no[bas : son + 1] = [i] * (son + 1 - bas)

    for i in [i for i, t in enumerate(turler) if t == "egitim"]:
        # "Bilgisayar, Yazılım veya Elektrik Mühendisliği mezunu": ortak eğitim listesi
        bas = i
        while serbest(bas - 1) and not _teknoloji_mi(parcalar[bas - 1]):
            bas -= 1
        if "veya" in baglar[bas:i] or _COGUL_BOLUM.search(parcalar[i]):
            turler[bas:i] = ["egitim"] * (i - bas)
        elif bas < i and baglar[i - 1] == "ve" and _alan_adi(parcalar[i]):
            turler[i - 1] = "egitim"  # "İktisadi ve İdari Bilimler lisans": tek bölüm adı
        son = i
        while serbest(son + 1) and baglar[son] == "veya" and not _teknoloji_mi(parcalar[son + 1]):
            son += 1
            turler[son] = "egitim"

    # "Lisans mezunu veya 5 yıl deneyim" iki ayrı zorunluluk değildir; tek türle puanlanamaz.
    if any(
        b == "veya" and (turler[i], sart_no[i]) != (turler[i + 1], sart_no[i + 1]) for i, b in enumerate(baglar)
    ):
        return [_Sart("belirsiz", metin)]
    sartlar, bas = [], 0
    for i in range(adet):
        if i + 1 == adet or (turler[i], sart_no[i]) != (turler[i + 1], sart_no[i + 1]):
            sartlar.append(_Sart(turler[i], metin[baslar[bas] : sonlar[i]].strip()))
            bas = i + 1
    return [s for s in sartlar if s.metin]


def sart_turu(metin: str) -> SartTuru:
    """Tek bir gereksinim ifadesinin türü; birden çok tür içeriyorsa "belirsiz"."""
    turler = {s.tur for s in _sartlara_ayir(metin)}
    return turler.pop() if len(turler) == 1 else "belirsiz"


def _parcayi_sec(metin: str, tur: SartTuru, ifade: str) -> str:
    """Birleşik alıntının, ifadeyi taşıyan ve istenen türdeki birebir parçası; yoksa tamamı."""
    adaylar = [s.metin for s in _sartlara_ayir(metin) if s.tur == tur]
    return next((a for a in adaylar if _var(ifade, a)), adaylar[0] if len(adaylar) == 1 else metin)


# --- Skor ---


class _Deneyim(NamedTuple):
    kategori: Kategori
    yil: int
    kanit: str
    satir: str
    konular: list[_Beceri]
    notr: bool = False  # `min_deneyim_yili` alanından; zorunlu mu tercih mi bildirmez

    def ayni_sart(self, diger: "_Deneyim") -> bool:
        """Aynı süre ve konu; aynı satırda kırpılmış (konusuz) alıntı da aynı şarttır."""
        bu, o = ({k.anahtar for k in d.konular} for d in (self, diger))
        return self.yil == diger.yil and (bu == o or (self.satir == diger.satir and (not bu or not o or bool(bu & o))))


def _konu_adlari(deneyim: _Deneyim) -> str:
    """Konuları ilandaki yazımıyla döndürür: {go} → "Go"."""
    kucuk = kucuk_harf(deneyim.kanit)

    def yazim(konu: str) -> str:
        yer = kucuk.find(konu)
        return deneyim.kanit[yer : yer + len(konu)] if yer >= 0 and len(kucuk) == len(deneyim.kanit) else konu

    return ", ".join(" veya ".join(map(yazim, k.secenekler)) for k in deneyim.konular) or "genel"


class _Toplayici:
    """Gereksinimleri kategoriye göre tekilleştirerek toplar."""

    def __init__(self) -> None:
        self.beceriler: dict[frozenset[str], tuple[Kategori, _Beceri, str]] = {}
        self.diller: dict[frozenset[str], tuple[Kategori, _Dil, str]] = {}
        self.egitimler: dict[_Egitim, tuple[Kategori, _Egitim, str]] = {}
        self.deneyimler: list[_Deneyim] = []
        self.ayristirilamayan = 0

    def deneyim_ekle(self, yeni: _Deneyim) -> None:
        for sira, onceki in enumerate(self.deneyimler):
            if onceki.ayni_sart(yeni):
                konular = max(onceki.konular, yeni.konular, key=len)
                kategori = yeni.kategori if onceki.notr else onceki.kategori
                self.deneyimler[sira] = onceki._replace(konular=konular, kategori=kategori, notr=False)
                return
        self.deneyimler.append(yeni)

    def beceri_ekle(self, kategori: Kategori, madde: Gereksinim, satir: str) -> None:
        if _tercih_mi(madde.ifade, satir):
            kategori = "tercih_edilen_beceriler"
        beceriler = _becerileri_ayristir(madde, satir)
        self.ayristirilamayan += not beceriler
        for beceri in beceriler:
            if all(map(_yalniz_dil, beceri.secenekler)):
                # Beceri listesine de yazılmış dil iki kez puanlanmaz.
                self.dil_ekle(
                    "dil" if kategori == "zorunlu_beceriler" else kategori,
                    Gereksinim(ifade=" ".join(beceri.secenekler), kanit=madde.kanit),
                    satir,
                )
                continue
            onceki = self.beceriler.get(beceri.anahtar)
            if onceki is None:
                self.beceriler[beceri.anahtar] = (kategori, beceri, _ilan_alintisi(madde))
            elif beceri.ileri and not onceki[1].ileri and kategori == onceki[0]:
                self.beceriler[beceri.anahtar] = (kategori, beceri, _ilan_alintisi(madde))

    def dil_ekle(self, kategori: Kategori, madde: Gereksinim, satir: str) -> None:
        if _tercih_mi(madde.ifade, satir):
            kategori = "tercih_edilen_beceriler"
        diller = _dilleri_ayristir(madde.ifade, satir)
        self.ayristirilamayan += not diller
        for dil in diller:
            onceki = self.diller.get(dil.anahtar)
            # Zorunlu dil tercih edilene, yüksek seviye düşük seviyeye üstün gelir.
            if onceki is None or (kategori == "dil", dil.zorluk) > (onceki[0] == "dil", onceki[1].zorluk):
                self.diller[dil.anahtar] = (kategori, dil, _ilan_alintisi(madde))

    def egitim_ekle(self, maddeler: list[Gereksinim], satir: str, tercih: bool) -> None:
        """Aynı ilan satırından çıkarılan maddeler tek eğitim şartıdır."""
        kanitlar = sorted({m.kanit for m in maddeler}, key=lambda k: (-len(k), k))
        tekil: list[str] = []
        for kanit in kanitlar:
            if not any(ifade_geciyor(kanit, t) for t in tekil):
                tekil.append(kanit)
        egitim_satiri = _parcayi_sec(satir, "egitim", tekil[0])
        metin = egitim_satiri if _VEYA.search(egitim_satiri) else " ".join(tekil)
        egitim = _egitimi_ayristir(metin)
        if egitim is None:
            self.ayristirilamayan += 1
            return
        kategori: Kategori = "tercih_edilen_beceriler" if tercih else "egitim"
        # Gösterilen kanıt her zaman ilandan birebir alıntıdır.
        alinti = tekil[0]
        onceki = self.egitimler.get(egitim.anahtar)
        if onceki is None or (onceki[0] != "egitim" and kategori == "egitim"):
            self.egitimler[egitim.anahtar] = (kategori, egitim, alinti)


def _son_denetim(kanit: str) -> str:
    """Alıntı kuralları bir boşluk bıraksa bile bilinen hassas içerik çıktıya yazılmaz."""
    if korunan_ozellik_iceriyor(kanit) or kisisel_verileri_maskele(kanit) != kanit:
        return _GIZLI
    return kanit


def uyum_skoru_hesapla(
    cv: CVYapisi,
    cv_metni: str,
    ilan: Ilan,
    gereksinimler: IlanGereksinimleri,
    *,
    referans_tarihi: date,
) -> UyumSonucu:
    """CV'nin ilana uyumunu kanıtlarıyla birlikte hesaplar.

    `cv_metni` CV'nin çıkarıldığı maskeli metindir (`CVOnizleme.maskeli_metin`).
    `referans_tarihi` süren işler ve mezuniyet için "bugün"dür; sonucun tekrar
    üretilebilmesi için sistem saati okunmaz, çağıran verir.
    Geçerli gereksinim veya doğrulanmış CV bilgisi yoksa `skor` None olur.
    """
    if gereksinimler.ilan_id and gereksinimler.ilan_id != ilan.id:
        raise ValueError("Gereksinimler bu ilana ait değil.")
    if isinstance(referans_tarihi, datetime):
        referans_tarihi = referans_tarihi.date()
    if not isinstance(referans_tarihi, date):
        raise TypeError("referans_tarihi bir date olmalıdır (ör. date.today()).")

    metin = kisisel_verileri_maskele(cv_metni)
    # Talimat cümlesinde adı geçen beceri adayın beyanı değildir; kanıt olarak kullanılmaz.
    metin = "\n".join(s for s in metin.splitlines() if not talimat_iceriyor(s))
    cikarim = cv_kaynak_dogrula(cv, metin)
    dogru_cv = cikarim.cv
    kaynak = _Kaynak(metin, dogru_cv, f"{ilan.baslik}\n{ilan.metin}")
    dogrulanmis = kanitlari_dogrula(ilan, gereksinimler)
    atilan = gereksinimler.atilan_madde_sayisi + dogrulanmis.atilan_madde_sayisi
    korunan = (
        gereksinimler.korunan_ozellik_nedeniyle_atilan + dogrulanmis.korunan_ozellik_nedeniyle_atilan
    )
    yil, deneyim_kaniti = dogrulanmis.min_deneyim_yili, dogrulanmis.deneyim_kaniti

    # Geçerlilik kararı tek yerde, kanitlari_dogrula'da verilir; burada yalnızca satır bulunur.
    def satirli(maddeler: list[Gereksinim]) -> list[tuple[Gereksinim, str]]:
        return [(m, korunan_parcalari_cikar(_ilan_satiri(m, ilan)) or m.kanit) for m in maddeler]

    toplayici = _Toplayici()
    # Zorunlular önce eklenir; tercih edilenlerde tekrarı yeniden puanlanmaz.
    beceri_maddeleri: list[tuple[Kategori, Gereksinim, str]] = []
    dil_maddeleri: list[tuple[Gereksinim, str]] = []
    egitim_satirlari: dict[str, list[tuple[str, Gereksinim]]] = {}
    deneyimler: list[_Deneyim] = []
    if yil and deneyim_kaniti:  # 0 yıl bir şart değildir; bedava puan vermez.
        satir = _ilan_satiri(Gereksinim(ifade=deneyim_kaniti, kanit=deneyim_kaniti), ilan)
        # Aynı alıntıdaki eğitim şartı deneyimin konusu değildir.
        konu_metni = ", ".join(s.metin for s in _sartlara_ayir(deneyim_kaniti) if s.tur != "egitim")
        kategori = "tercih_edilen_beceriler" if _tercih_mi(deneyim_kaniti, satir) else "deneyim"
        deneyimler.append(_Deneyim(kategori, yil, deneyim_kaniti, satir, _deneyim_konulari(konu_metni), notr=True))
    for liste in ("zorunlu_beceriler", "tercih_edilen_beceriler", "egitim", "diller"):
        for madde, satir in satirli(getattr(dogrulanmis, liste)):
            for tur, ifade in _sartlara_ayir(madde.ifade):
                if tur == "belirsiz":
                    toplayici.ayristirilamayan += 1
                elif tur == "deneyim":
                    kanit = ifade if _var(ifade, madde.kanit) else _parcayi_sec(madde.kanit, tur, ifade)
                    sure = int(_SURE.search(kucuk_harf(ifade)).group(1))
                    tercih = liste == "tercih_edilen_beceriler" or _tercih_mi(ifade, satir)
                    kategori = "tercih_edilen_beceriler" if tercih else "deneyim"
                    if sure:
                        konular = _deneyim_konulari(ifade)
                        deneyimler.append(_Deneyim(kategori, sure, kanit, satir, konular))
                elif tur == "egitim" or (
                    liste == "egitim"
                    and not (_teknoloji_mi(ifade) or _yalniz_dil(ifade) or _BECERI_SOZU.search(kucuk_harf(ifade)))
                ):
                    kanit = _parcayi_sec(madde.kanit, "egitim", ifade)
                    egitim_satirlari.setdefault(satir, []).append((liste, Gereksinim(ifade=ifade, kanit=kanit)))
                elif liste == "diller" and _diller(ifade):
                    dil_maddeleri.append((Gereksinim(ifade=ifade, kanit=madde.kanit), satir))
                else:
                    kategori = "tercih_edilen_beceriler" if liste == "tercih_edilen_beceriler" else "zorunlu_beceriler"
                    beceri_maddeleri.append((kategori, Gereksinim(ifade=ifade, kanit=madde.kanit), satir))
    beceri_maddeleri.sort(
        key=lambda m: m[0] != "zorunlu_beceriler" or _tercih_mi(m[1].ifade, m[2])
    )
    for kategori, madde, satir in beceri_maddeleri:
        toplayici.beceri_ekle(kategori, madde, satir)
    for madde, satir in dil_maddeleri:
        toplayici.dil_ekle("dil", madde, satir)
    for satir, kaynakli in egitim_satirlari.items():
        # `egitim` listesi zorunluluk bildirmez; tercih listesindeki tekrarı şartı tercih yapar.
        tercihte = any(liste == "tercih_edilen_beceriler" for liste, _ in kaynakli)
        tercih = all(
            _tercih_mi(m.ifade, satir) or (tercihte and liste != "zorunlu_beceriler") for liste, m in kaynakli
        )
        toplayici.egitim_ekle([m for _, m in kaynakli], satir, tercih)
    for deneyim in deneyimler:
        toplayici.deneyim_ekle(deneyim)

    degerlendirmeler: list[GereksinimDegerlendirmesi] = []

    def ekle(kategori: Kategori, ad: str, kanit: str, bulgu: _Bulgu) -> None:
        degerlendirmeler.append(
            GereksinimDegerlendirmesi(
                kategori=kategori,
                gereksinim=ad,
                durum=bulgu.durum,
                oran=bulgu.oran,
                ilan_kaniti=kanit,
                cv_kanitlari=[_son_denetim(k) for k in bulgu.kanitlar],
                aciklama=bulgu.aciklama,
            )
        )

    for kategori, beceri, kanit in toplayici.beceriler.values():
        ad = " veya ".join(beceri.secenekler) + (" (ileri düzey)" if beceri.ileri else "")
        ekle(kategori, ad, kanit, _beceri_degerlendir(beceri, dogru_cv, kaynak))

    zorunlular = [b for k, b, _ in toplayici.beceriler.values() if k == "zorunlu_beceriler"]
    adlar: set[str] = set()
    for d in toplayici.deneyimler:
        ad = f"En az {d.yil} yıl deneyim"
        if ad in adlar:  # Öneriler gereksinim adıyla eşleştiği için adlar benzersiz olmalı.
            ad += f" ({_konu_adlari(d)})"
        adlar.add(ad)
        ekle(
            d.kategori,
            ad,
            kisisel_verileri_maskele(d.kanit),
            _deneyim_degerlendir(d, dogru_cv, kaynak, ilan, zorunlular, referans_tarihi),
        )

    for kategori, egitim, kanit in toplayici.egitimler.values():
        ekle(kategori, _govde(kanit) or kanit, kanit, _egitim_degerlendir(egitim, dogru_cv, kaynak, referans_tarihi))
    for kategori, dil, kanit in toplayici.diller.values():
        ad = " veya ".join(_dil_adi(d) for d, _, _ in dil.secenekler)
        ekle(kategori, ad, kanit, _dil_degerlendir(dil, dogru_cv, kaynak))

    uyarilar = []
    if toplayici.ayristirilamayan:
        uyarilar.append(
            f"{toplayici.ayristirilamayan} ilan maddesi yorumlanamadığı için skora katılmadı."
        )
    ortak = {
        "ilan_id": ilan.id,
        "dogrulanamayan_cv_alanlari": cikarim.dogrulanamayan_alanlar,
        "atilan_ilan_maddesi": atilan,
        "korunan_ozellik_nedeniyle_atilan": korunan,
    }
    if not degerlendirmeler:
        uyarilar.append("İlanda doğrulanmış gereksinim bulunamadı; skor üretilmedi.")
        return UyumSonucu(durum="gecerli_gereksinim_yok", uyarilar=uyarilar, **ortak)
    if not any(
        (
            _cv_beceri_alanlari(dogru_cv),
            dogru_cv.is_deneyimleri,
            dogru_cv.egitim_bilgileri,
            dogru_cv.yabanci_diller,
        )
    ):
        uyarilar.append("CV'de doğrulanmış bilgi bulunamadı; skor üretilmedi.")
        return UyumSonucu(
            durum="dogrulanmis_cv_bilgisi_yok",
            degerlendirmeler=degerlendirmeler,
            uyarilar=uyarilar,
            **ortak,
        )

    kategoriler, skor = puanla(degerlendirmeler)
    uyarilar.append(KAPSAM_UYARISI)
    if not any(k.kategori == "zorunlu_beceriler" for k in kategoriler):
        uyarilar.append("İlanda doğrulanmış zorunlu beceri yok; skor sınırlı bilgiye dayanıyor.")
    if any(d.durum == "belirsiz" for d in degerlendirmeler):
        uyarilar.append("Belirsiz gereksinimler puan almadı; CV'deki bilgiyi gözden geçirin.")
    return UyumSonucu(
        durum="hesaplandi",
        skor=skor,
        kategoriler=kategoriler,
        degerlendirmeler=degerlendirmeler,
        uyarilar=uyarilar,
        **ortak,
    )
