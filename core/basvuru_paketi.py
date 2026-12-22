"""Kullanıcının onayladığı içerikten başvuru paketi hazırlar; başvuru göndermez.

İki adımlıdır:
1. `paket_taslagi_hazirla` uyum sonucunu ve önerileri özgün girdilerden doğrular, yalnızca
   kabul edilen içeriği toplar ve kullanıcıya gösterilecek taslağı döndürür.
2. `basvuru_paketi_olustur` taslağı aynı girdilerden yeniden kurar ve `PaketOnayi`nin tam
   olarak bu taslağa (SHA-256 özeti) ait olduğunu doğrular.

Skor, kanıt ve öneri kuralları burada yeniden yazılmaz; mevcut motorlar kullanılır. Modül ağ
çağrısı yapmaz, dosya yazmaz ve e-posta ya da başvuru gönderme işlevi içermez.

Onay ve öneri kararları sunucu tarafındaki oturumda tutulmalıdır. Özet, onayın doğru içeriğe
bağlanmasını sağlar; kararı verenin kimliğini kanıtlamaz.
"""

import hashlib
import hmac
import json
from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, ValidationError, model_validator

from core.cv_analiz import CVOnizleme
from core.cv_model import CVYapisi
from core.cv_oneri import (
    CVOnerisi,
    OneriKategorisi,
    OneriSonucu,
    _metin_guvenli,
    cv_metni_kanitli,
    cv_onerileri_uret,
)
from core.kisisel_veri import kisisel_veri_kalmis
from core.rag import Ilan, IlanGereksinimleri, guvenli_mesleki_ifade, metni_normalize
from core.uyum_skoru import UyumSonucu

# Geçici değer: insan etiketleriyle kalibre edilmedi (PROJ-06). Uygunluk veya işe kabul
# ölçütü değildir; yalnızca kullanıcıdan ek onay istenip istenmeyeceğini belirler.
VARSAYILAN_UYUM_ESIGI = 70.0
BILGILENDIRME = (
    "Bu paket yalnızca hazırlık içindir. Başvuruyu yapıp yapmamaya siz karar verir, "
    "başvuruyu kendiniz gönderirsiniz."
)
_GOSTERILEMEDI = "[güvenli biçimde gösterilemedi]"


class PaketHatasi(ValueError):
    """Paket oluşturulamadı; mesaj CV veya ilan içeriği taşımaz."""


class _PaketModeli(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)


class PaketAyarlari(_PaketModeli):
    """Sunucu tarafında belirlenen ayarlar."""

    uyum_esigi: float = Field(default=VARSAYILAN_UYUM_ESIGI, ge=0, le=100, allow_inf_nan=False)
    esik_kalibre_edildi: StrictBool = False


def _paket_metni_guvenli(metin: str, kanitli: bool) -> bool:
    """Kanıtsız beyanda kişi adı da aranır; kanıtlı metin zaten güvenli alıntıdan türemiştir."""
    return _metin_guvenli(metin) and (kanitli or guvenli_mesleki_ifade(metin) == metin)


class PaketMetni(_PaketModeli):
    """Kabul edilen CV ifadesi. `dogrulama` "kullanici_beyani" ise CV'de kanıtı yoktur."""

    oneri_id: str
    kategori: OneriKategorisi
    gereksinim: str
    metin: str = Field(min_length=1)
    dogrulama: Literal["kanitli", "kullanici_beyani"]
    kullanici_duzenledi: bool
    ilan_kaniti: str
    cv_kanitlari: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def metni_dogrula(self) -> Self:
        kanitli = cv_metni_kanitli(self.metin, self.kategori, self.gereksinim, list(self.cv_kanitlari))
        if not _paket_metni_guvenli(self.metin, kanitli):
            raise ValueError("Paket metni güvenli değil.")
        if kanitli != (self.dogrulama == "kanitli"):
            raise ValueError("Doğrulama durumu kanıtlarla uyuşmuyor.")
        if not kanitli and not self.kullanici_duzenledi:
            raise ValueError("Kanıtsız metin yalnızca kullanıcı beyanı olabilir.")
        return self


class HazirlikNotu(_PaketModeli):
    """Kabul edilen tavsiye; adayın kendisi içindir, CV metni değildir."""

    oneri_id: str
    kategori: OneriKategorisi
    gereksinim: str
    metin: str


class UyumOzeti(_PaketModeli):
    skor: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    esik: float = Field(ge=0, le=100, allow_inf_nan=False)
    esik_kalibre_edildi: bool
    karsilanan: tuple[str, ...] = ()
    eksik: tuple[str, ...] = ()
    belirsiz: tuple[str, ...] = ()


TaslakDurumu = Literal["hazir", "esik_alti", "skor_hesaplanamadi", "onayli_icerik_yok"]


class PaketTaslagi(_PaketModeli):
    """Kullanıcıya onaylatılacak içerik.

    `cv_metinleri` CV'de kullanılabilir. `dogrulanmamis_beyanlar` ayrı ve etiketli gösterilmelidir.
    `uyum` ve `hazirlik_notlari` adaya özeldir; işverene gönderilmek için değildir.
    """

    ilan_id: str
    ilan_basligi: str
    sirket: str
    ilan_ozeti: str = Field(pattern=r"^[0-9a-f]{64}$")
    cv_ozeti: str = Field(pattern=r"^[0-9a-f]{64}$")
    durum: TaslakDurumu
    uyum: UyumOzeti
    cv_metinleri: tuple[PaketMetni, ...] = ()
    dogrulanmamis_beyanlar: tuple[PaketMetni, ...] = ()
    hazirlik_notlari: tuple[HazirlikNotu, ...] = ()
    uyarilar: tuple[str, ...] = ()
    bilgilendirme: Literal[BILGILENDIRME] = BILGILENDIRME

    @property
    def ozet(self) -> str:
        return _ozet(self.model_dump(mode="json"))

    @model_validator(mode="after")
    def tutarli(self) -> Self:
        if any(m.dogrulama != "kanitli" for m in self.cv_metinleri) or any(
            m.dogrulama != "kullanici_beyani" for m in self.dogrulanmamis_beyanlar
        ):
            raise ValueError("Kanıtlı metinler ile kullanıcı beyanları ayrı tutulmalıdır.")
        if self.durum != _durum(self.uyum, self._icerik_var()):
            raise ValueError("Taslak durumu içerikle tutarsız.")
        return self

    def _icerik_var(self) -> bool:
        return bool(self.cv_metinleri or self.dogrulanmamis_beyanlar or self.hazirlik_notlari)


class PaketOnayi(_PaketModeli):
    """Kullanıcının gördüğü taslağa verdiği açık onay.

    Uyum skoru eşiğin altındaysa `dusuk_uyum_onayi` ile ayrıca onaylanmalıdır.
    """

    taslak_ozeti: StrictStr
    onaylandi: StrictBool
    dusuk_uyum_onayi: StrictBool = False


class BasvuruPaketi(_PaketModeli):
    """Onaylanmış paket. Gönderim durumu tutmaz; başvuruyu kullanıcı kendisi yapar.

    Dışarıdan yüklenen bir paket kendi içinde tutarlı olsa da güvenilir sayılmaz; özgün
    girdilerle `basvuru_paketi_dogrula` çağrılmalıdır.
    """

    taslak: PaketTaslagi
    onay: PaketOnayi

    @property
    def disa_aktarilabilir_cv_metinleri(self) -> tuple[str, ...]:
        """Yalnızca kanıtlı metinler; kullanıcı beyanları ve hazırlık notları dışarıda kalır."""
        return tuple(m.metin for m in self.taslak.cv_metinleri)

    @model_validator(mode="after")
    def onayi_dogrula(self) -> Self:
        hata = _onay_hatasi(self.taslak, self.onay)
        if hata:
            raise ValueError(hata)
        return self


def _ozet(veri: object) -> str:
    return hashlib.sha256(json.dumps(veri, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _durum(uyum: UyumOzeti, icerik_var: bool) -> TaslakDurumu:
    if uyum.skor is None:
        return "skor_hesaplanamadi"
    if not icerik_var:
        return "onayli_icerik_yok"
    return "hazir" if uyum.skor >= uyum.esik else "esik_alti"


def _onay_hatasi(taslak: PaketTaslagi, onay: PaketOnayi | None) -> str | None:
    if taslak.durum == "skor_hesaplanamadi":
        return "Uyum skoru hesaplanamadığı için paket oluşturulamaz."
    if taslak.durum == "onayli_icerik_yok":
        return "Kabul edilmiş ve kullanılabilir bir öneri olmadan paket oluşturulamaz."
    if not isinstance(onay, PaketOnayi) or onay.onaylandi is not True:
        return "Paket, kullanıcı taslağı açıkça onaylamadan oluşturulamaz."
    if not hmac.compare_digest(onay.taslak_ozeti.encode("utf-8"), taslak.ozet.encode("utf-8")):
        return "Onaylanan taslak ile oluşturulacak paket aynı değil."
    if taslak.durum == "esik_alti" and onay.dusuk_uyum_onayi is not True:
        return "Uyum skoru eşiğin altında; devam etmek için ayrıca onay gerekir."
    return None


def _onerileri_dogrula(oneriler: OneriSonucu, beklenen: OneriSonucu) -> tuple[CVOnerisi, ...]:
    """Önerileri, aynı girdilerden yeniden üretilen kural tabanlı önerilerle karşılaştırır.

    Model yalnızca önerilen metni değiştirebilir; kaynak, kanıt, gerekçe, öncelik ve kategori
    birebir aynı olmalıdır. Model metnini CVOnerisi doğrulaması kanıtla yeniden denetler.
    """
    try:
        # model_copy ile değiştirilmiş nesneler de bütün doğrulamalardan geçer.
        oneriler = OneriSonucu.model_validate(oneriler.model_dump(warnings=False))
    except (ValidationError, AttributeError):
        raise PaketHatasi("Öneriler geçersiz veya değiştirilmiş.") from None

    def sabit(o: CVOnerisi) -> tuple:
        return o.kaynak, o.kategori, o.oncelik, o.gerekce

    temel = {o.kaynak.gereksinim: o for o in beklenen.oneriler}
    gelen = {o.kaynak.gereksinim: o for o in oneriler.oneriler}
    if (
        oneriler.ilan_id != beklenen.ilan_id
        or oneriler.uyum_skoru != beklenen.uyum_skoru
        or len(gelen) != len(oneriler.oneriler)
        or gelen.keys() != temel.keys()
        or any(sabit(o) != sabit(temel[ad]) for ad, o in gelen.items())
        or any(o.metin_turu == "yonlendirme" and o.id != temel[ad].id for ad, o in gelen.items())
    ):
        raise PaketHatasi("Öneriler bu CV, ilan ve uyum sonucuna ait değil.")
    return oneriler.oneriler


def _paket_metni(oneri: CVOnerisi) -> PaketMetni | None:
    """Kabul edilen metni yeniden doğrular; güvenli olmayan kullanıcı düzenlemesinde None döner."""
    metin = " ".join((oneri.duzenlenen_metin or oneri.onerilen_metin).split())
    kanitlar = oneri.kaynak.cv_kanitlari
    kanitli = cv_metni_kanitli(metin, oneri.kategori, oneri.kaynak.gereksinim, list(kanitlar))
    if not metin or not _paket_metni_guvenli(metin, kanitli):
        return None
    return PaketMetni(
        oneri_id=oneri.id,
        kategori=oneri.kategori,
        gereksinim=oneri.kaynak.gereksinim,
        metin=metin,
        dogrulama="kanitli" if kanitli else "kullanici_beyani",
        kullanici_duzenledi=metin != oneri.onerilen_metin,
        ilan_kaniti=oneri.kaynak.ilan_kaniti,
        cv_kanitlari=kanitlar,
    )


def paket_taslagi_hazirla(
    cv: CVYapisi,
    onizleme: CVOnizleme,
    ilan: Ilan,
    gereksinimler: IlanGereksinimleri,
    uyum: UyumSonucu,
    oneriler: OneriSonucu,
    *,
    referans_tarihi: date,
    ayarlar: PaketAyarlari | None = None,
) -> PaketTaslagi:
    """Doğrulanmış sonuçlardan ve yalnızca kabul edilen önerilerden taslak hazırlar.

    Başka CV'ye veya ilana ait ya da değiştirilmiş sonuçlarda PaketHatasi yükseltir.
    """
    ayarlar = PaketAyarlari.model_validate((ayarlar or PaketAyarlari()).model_dump(warnings=False))
    if kisisel_veri_kalmis(onizleme.maskeli_metin):
        raise PaketHatasi("CV metninde maskelenmemiş olası kişisel veri var.")
    try:
        # Uyum sonucunu skor motoruyla doğrular ve temel önerileri yerelde yeniden üretir.
        temel = cv_onerileri_uret(cv, onizleme, ilan, gereksinimler, uyum, referans_tarihi=referans_tarihi)
    except ValueError:
        raise PaketHatasi("Uyum sonucu bu CV ve ilana ait değil veya değiştirilmiş.") from None

    cv_metinleri: list[PaketMetni] = []
    beyanlar: list[PaketMetni] = []
    notlar: list[HazirlikNotu] = []
    gorulen: set[str] = set()
    atlanan = 0
    for oneri in _onerileri_dogrula(oneriler, temel):
        if oneri.karar != "kabul":
            continue
        if oneri.metin_turu == "yonlendirme":
            notlar.append(
                HazirlikNotu(
                    oneri_id=oneri.id,
                    kategori=oneri.kategori,
                    gereksinim=oneri.kaynak.gereksinim,
                    metin=oneri.onerilen_metin,
                )
            )
            continue
        metin = _paket_metni(oneri)
        if metin is None:
            atlanan += 1
            continue
        anahtar = metni_normalize(metin.metin).rstrip(" .")
        if anahtar not in gorulen:
            gorulen.add(anahtar)
            (cv_metinleri if metin.dogrulama == "kanitli" else beyanlar).append(metin)

    def adlar(*durumlar: str) -> tuple[str, ...]:
        return tuple(o.kaynak.gereksinim for o in temel.oneriler if o.kaynak.uyum_durumu in durumlar)

    ozet = UyumOzeti(
        skor=uyum.skor,
        esik=ayarlar.uyum_esigi,
        esik_kalibre_edildi=ayarlar.esik_kalibre_edildi,
        karsilanan=adlar("karsilandi"),
        eksik=adlar("eksik", "kismi"),
        belirsiz=adlar("belirsiz"),
    )
    durum = _durum(ozet, bool(cv_metinleri or beyanlar or notlar))
    uyarilar = list(uyum.uyarilar)  # Skorun sınırlamaları onaylanan taslakta da görünür.
    if durum == "skor_hesaplanamadi":
        uyarilar.append("Yeterli doğrulanmış bilgi olmadığı için uyum skoru hesaplanamadı.")
    elif uyum.skor < ayarlar.uyum_esigi:
        uyarilar.append("Uyum skoru eşiğin altında. Bu bir ret kararı değildir; devam etmek sizin tercihinizdir.")
    if not ayarlar.esik_kalibre_edildi:
        uyarilar.append("Uyum eşiği geçicidir ve insan değerlendirmeleriyle kalibre edilmemiştir.")
    if beyanlar:
        uyarilar.append("Bazı düzenlemeleriniz CV kanıtıyla doğrulanamadı; kendi beyanınız olarak ayrı gösterilir.")
    if atlanan:
        uyarilar.append(f"{atlanan} düzenleme, hassas veya güvenli olmayan içerik nedeniyle pakete alınmadı.")
    return PaketTaslagi(
        ilan_id=ilan.id,
        ilan_basligi=ilan.baslik if _metin_guvenli(ilan.baslik) else _GOSTERILEMEDI,
        sirket=ilan.sirket if _metin_guvenli(ilan.sirket) else _GOSTERILEMEDI,
        ilan_ozeti=_ozet(ilan.model_dump(mode="json")),
        cv_ozeti=_ozet([onizleme.maskeli_metin, cv.model_dump(mode="json")]),
        durum=durum,
        uyum=ozet,
        cv_metinleri=tuple(cv_metinleri),
        dogrulanmamis_beyanlar=tuple(beyanlar),
        hazirlik_notlari=tuple(notlar),
        uyarilar=tuple(uyarilar),
    )


def basvuru_paketi_olustur(
    cv: CVYapisi,
    onizleme: CVOnizleme,
    ilan: Ilan,
    gereksinimler: IlanGereksinimleri,
    uyum: UyumSonucu,
    oneriler: OneriSonucu,
    onay: PaketOnayi,
    *,
    referans_tarihi: date,
    ayarlar: PaketAyarlari | None = None,
) -> BasvuruPaketi:
    """Taslağı girdilerden yeniden kurar ve onay bu taslağa aitse paketi döndürür.

    Taslak parametre olarak alınmaz; böylece tarayıcıdan dönen içerik pakete giremez.
    """
    taslak = paket_taslagi_hazirla(
        cv, onizleme, ilan, gereksinimler, uyum, oneriler, referans_tarihi=referans_tarihi, ayarlar=ayarlar
    )
    hata = _onay_hatasi(taslak, onay)
    if hata:
        raise PaketHatasi(hata)
    return BasvuruPaketi(taslak=taslak, onay=onay)


def basvuru_paketi_dogrula(
    paket: BasvuruPaketi,
    cv: CVYapisi,
    onizleme: CVOnizleme,
    ilan: Ilan,
    gereksinimler: IlanGereksinimleri,
    uyum: UyumSonucu,
    oneriler: OneriSonucu,
    *,
    referans_tarihi: date,
    ayarlar: PaketAyarlari | None = None,
) -> None:
    """Dışarıdan yüklenen paketin özgün girdilerden üretilenle aynı olduğunu doğrular."""
    beklenen = basvuru_paketi_olustur(
        cv, onizleme, ilan, gereksinimler, uyum, oneriler, paket.onay,
        referans_tarihi=referans_tarihi, ayarlar=ayarlar,
    )  # fmt: skip
    if paket != beklenen:
        raise PaketHatasi("Paket değiştirilmiş.")


def paket_metni(paket: BasvuruPaketi) -> str:
    """Onaylı paketin indirilebilir düz metni. Kanıtsız beyanlar ayrı başlıkta ve etiketli durur."""
    t = paket.taslak
    skor = "hesaplanamadı" if t.uyum.skor is None else f"%{t.uyum.skor:g}".replace(".", ",")

    def bolum(baslik: str, ogeler: tuple[str, ...]) -> list[str]:
        maddeler = [f"- {' '.join(oge.split())}" for oge in ogeler]
        return ["", baslik, *maddeler] if maddeler else []

    satirlar = [
        "BEAI BAŞVURU HAZIRLIK NOTLARI",
        "Bu dosya size özeldir; işverene göndermek için hazırlanmamıştır.",
        "",
        f"İlan: {t.ilan_basligi}",
        f"Şirket: {t.sirket}",
        f"Uyum puanı: {skor} (karar destek göstergesidir)",
        *bolum("KABUL ETTİĞİNİZ ÖNERİLER", tuple(n.metin for n in t.hazirlik_notlari)),
        *bolum("CV'NİZDE KULLANABİLECEĞİNİZ İFADELER", tuple(m.metin for m in t.cv_metinleri)),
        *bolum("CV KANITIYLA DOĞRULANMAYAN KENDİ BEYANLARINIZ", tuple(m.metin for m in t.dogrulanmamis_beyanlar)),
        *bolum("KARŞILANAN GEREKSİNİMLER", t.uyum.karsilanan),
        *bolum("EKSİK VEYA KISMEN KARŞILANAN GEREKSİNİMLER", t.uyum.eksik),
        *bolum("BELİRSİZ GEREKSİNİMLER", t.uyum.belirsiz),
        *bolum("UYARILAR", t.uyarilar),
        "",
        BILGILENDIRME,
    ]
    return "\n".join(satirlar) + "\n"
