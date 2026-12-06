"""Hassas veriyi dışarıda tutan, yapılandırılmış CV Pydantic modelleri."""

from collections.abc import Mapping
from datetime import date
import json
import re
from typing import Annotated, Any, Self, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator

from core.kisisel_veri import kisisel_verileri_maskele


_EN_ESKI_YIL = 1900
_EN_GEC_YIL = 2100
ModelT = TypeVar("ModelT", bound=BaseModel)


def _hassas_veri_var_mi(deger: Any) -> bool:
    """İç içe verilerdeki her metni mevcut maskeleme desenleriyle tarar."""
    if isinstance(deger, str):
        return kisisel_verileri_maskele(deger) != deger

    # Bazı girdiler TCKN veya telefon gibi değerleri sayı türünde taşıyabilir.
    if isinstance(deger, int) and not isinstance(deger, bool):
        return kisisel_verileri_maskele(str(deger)) != str(deger)

    if isinstance(deger, BaseModel):
        return _hassas_veri_var_mi(deger.model_dump(mode="python"))

    if isinstance(deger, Mapping):
        return any(
            _hassas_veri_var_mi(anahtar) or _hassas_veri_var_mi(deger_degeri)
            for anahtar, deger_degeri in deger.items()
        )

    if isinstance(deger, (list, tuple, set)):
        return any(_hassas_veri_var_mi(eleman) for eleman in deger)

    return False


def _iso_tarihi_cevir(deger: Any) -> Any:
    """Yalnızca YYYY-AA-GG metnini tarihe çevirir; gerisini Pydantic'in kendi denetimine bırakır.

    instructor yanıtı katı modda doğrular. Önceki doğrulayıcılar JSON'u Python nesnesine
    çevirdiği için katı mod, JSON'da zorunlu olarak metin yazılan tarihi de reddeder.
    """
    if isinstance(deger, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", deger.strip()):
        try:
            return date.fromisoformat(deger.strip())
        except ValueError:
            return deger
    return deger


IsoTarih = Annotated[date | None, BeforeValidator(_iso_tarihi_cevir)]


class CVAltModel(BaseModel):
    """Bütün CV modelleri için ortak ek alan, PII ve tarih kontrolleri."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    @model_validator(mode="before")
    @classmethod
    def ham_hassas_veriyi_reddet(cls, deger: Any) -> Any:
        if _hassas_veri_var_mi(deger):
            raise ValueError(
                "Maskelenmemiş hassas veri bulundu; CV modeline eklenemez."
            )
        return deger

    @model_validator(mode="after")
    def tarihleri_dogrula(self) -> Self:
        tarih_ciftleri = (
            ("baslangic_tarihi", "bitis_tarihi"),
            ("verilis_tarihi", "gecerlilik_tarihi"),
        )

        for baslangic_adi, bitis_adi in tarih_ciftleri:
            baslangic = getattr(self, baslangic_adi, None)
            bitis = getattr(self, bitis_adi, None)

            for tarih in (baslangic, bitis):
                if tarih is not None and not (
                    _EN_ESKI_YIL <= tarih.year <= _EN_GEC_YIL
                ):
                    raise ValueError(
                        f"Tarih yılı {_EN_ESKI_YIL} ile {_EN_GEC_YIL} arasında olmalı."
                    )

            if baslangic is not None and bitis is not None and bitis < baslangic:
                raise ValueError("Bitiş tarihi başlangıç tarihinden önce olamaz.")

        return self


class KisiselBilgiler(CVAltModel):
    """Doğrudan kimlik ve iletişim bilgisi içermeyen profesyonel özet alanları."""

    profesyonel_unvan: str | None = None
    konum_sehir: str | None = None
    profesyonel_ozet: str | None = None


class EgitimBilgisi(CVAltModel):
    kurum: str | None = None
    program: str | None = None
    derece: str | None = None
    baslangic_tarihi: IsoTarih = None
    bitis_tarihi: IsoTarih = None


class IsDeneyimi(CVAltModel):
    kurum: str | None = None
    pozisyon: str | None = None
    aciklama: str | None = None
    baslangic_tarihi: IsoTarih = None
    bitis_tarihi: IsoTarih = None


class TeknikBeceri(CVAltModel):
    ad: str | None = None
    seviye: str | None = None


class Proje(CVAltModel):
    ad: str | None = None
    aciklama: str | None = None
    teknolojiler: list[str] = Field(default_factory=list)
    baslangic_tarihi: IsoTarih = None
    bitis_tarihi: IsoTarih = None


class Sertifika(CVAltModel):
    ad: str | None = None
    veren_kurum: str | None = None
    verilis_tarihi: IsoTarih = None
    gecerlilik_tarihi: IsoTarih = None


class YabanciDil(CVAltModel):
    dil: str | None = None
    seviye: str | None = None


class CVYapisi(CVAltModel):
    """CV'nin hassas olmayan, yapılandırılmış alanlarını tutar; ham CV metni tutmaz."""

    kisisel_bilgiler: KisiselBilgiler = Field(default_factory=KisiselBilgiler)
    egitim_bilgileri: list[EgitimBilgisi] = Field(default_factory=list)
    is_deneyimleri: list[IsDeneyimi] = Field(default_factory=list)
    teknik_beceriler: list[TeknikBeceri] = Field(default_factory=list)
    projeler: list[Proje] = Field(default_factory=list)
    sertifikalar: list[Sertifika] = Field(default_factory=list)
    yabanci_diller: list[YabanciDil] = Field(default_factory=list)


class GuvenliCVDogrulamaHatasi(ValueError):
    """Ham girdi taşımayan, kullanıcıya aktarılabilecek doğrulama hatası."""

    def __init__(self, hatalar: list[dict[str, Any]]) -> None:
        self._hatalar = tuple(
            {
                "loc": (
                    (*hata["loc"][:-1], "[BILINMEYEN_ALAN]")
                    if hata["type"] == "extra_forbidden"
                    and hata["loc"]
                    else tuple(hata["loc"])
                ),
                "type": hata["type"],
                "msg": kisisel_verileri_maskele(hata["msg"]),
            }
            for hata in hatalar
        )
        ozet = "; ".join(
            f"{'.'.join(map(str, hata['loc'])) or 'cv'}: "
            f"{hata['type']} - {hata['msg']}"
            for hata in self._hatalar
        )
        super().__init__(f"CV doğrulama hatası: {ozet}")

    def errors(self) -> list[dict[str, Any]]:
        """Alan yolu, hata türü ve güvenli mesajları döndürür; input içermez."""
        return [dict(hata) for hata in self._hatalar]

    def json(self) -> str:
        """Güvenli hata ayrıntılarını JSON olarak verir; input içermez."""
        return json.dumps(self.errors(), ensure_ascii=False)


def guvenli_model_dogrula(model_tipi: type[ModelT], veri: Any) -> ModelT:
    """Modeli doğrular ve ham Pydantic hatasını güvenli hataya dönüştürür.

    Uygulama katmanında model sınıfını doğrudan çağırmak yerine bu işlevi kullanın.
    Pydantic'in kendi ValidationError nesnesi güvenli hata olarak dışarı çıkmaz.
    """
    # Ön tarama, model_construct() ile doğrulanmadan oluşturulmuş örnekleri de kapsar.
    if _hassas_veri_var_mi(veri):
        raise GuvenliCVDogrulamaHatasi(
            [
                {
                    "loc": (),
                    "type": "value_error",
                    "msg": "Maskelenmemiş hassas veri bulundu; CV modeline eklenemez.",
                }
            ]
        )

    guvenli_hata: GuvenliCVDogrulamaHatasi | None = None
    try:
        return model_tipi.model_validate(veri)
    except ValidationError as hata:
        # Pydantic'in errors() çağrısında input alanını özellikle kapatıyoruz.
        ayrintilar = hata.errors(include_input=False)
        guvenli_hata = GuvenliCVDogrulamaHatasi(ayrintilar)

    # except bloğunun dışından yükseltmek ham hatayı __context__ olarak taşımaz.
    assert guvenli_hata is not None
    raise guvenli_hata from None


def cv_yapisi_dogrula(veri: Any) -> CVYapisi:
    """CVYapisi için uygulama katmanının kullanacağı güvenli doğrulama girişi."""
    return guvenli_model_dogrula(CVYapisi, veri)
