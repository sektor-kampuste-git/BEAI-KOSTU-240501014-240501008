"""Model isteklerinin token ve maliyet kaydı; ağ, CV içeriği ve oturum bilgisi içermez.

Maliyetin üç durumu birbirinden ayrı tutulur:
- `saglayici`: OpenRouter'ın bildirdiği gerçek tutar (kredi).
- `hesaplanan`: token sayısı ve ayarlardaki fiyatla bulunan tahmin (USD).
- `hesaplanamadi`: bilgi eksik; tutar None'dır ve sıfır sayılmaz.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field

MaliyetKaynagi = Literal["saglayici", "hesaplanan", "hesaplanamadi"]

_MILYON = Decimal(1_000_000)
_AZAMI_TOKEN = 1_000_000_000
_AZAMI_MALIYET = 1_000_000
_AZAMI_ONDALIK = 30
# Yanıttaki usage alanı bu sonuçlarda ücretlenen miktarı göstermeyebilir.
_UCRETI_BELIRSIZ = frozenset({"filtre", "bos_yanit"})


class ModelFiyati(BaseModel):
    """1 milyon token başına USD fiyat; yalnızca adı eşleşen modele uygulanır."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str = Field(min_length=1)
    girdi: Decimal = Field(ge=0, le=_AZAMI_MALIYET)
    cikti: Decimal = Field(ge=0, le=_AZAMI_MALIYET)
    son_gecerlilik: date | None = None


class Tokenlar(NamedTuple):
    girdi: int | None = None
    cikti: int | None = None
    toplam: int | None = None


@dataclass(frozen=True)
class KullanimKaydi:
    """Tek HTTP isteğinin teknik kaydı."""

    saglayici: str
    istenen_model: str
    donen_model: str | None
    girdi_token: int | None
    cikti_token: int | None
    toplam_token: int | None
    sure_ms: int
    sonuc: str
    maliyet: Decimal | None
    maliyet_kaynagi: MaliyetKaynagi

    @property
    def birim(self) -> Literal["kredi", "USD"] | None:
        return {"saglayici": "kredi", "hesaplanan": "USD"}.get(self.maliyet_kaynagi)

    @property
    def kullanim_bilgisi(self) -> Literal["tam", "eksik", "yok"]:
        eksik = (self.girdi_token, self.cikti_token, self.toplam_token).count(None)
        return "tam" if eksik == 0 else "yok" if eksik == 3 else "eksik"

    def log_satiri(self) -> str:
        """Dönen model adı sağlayıcıdan geldiği için yazılmaz; yalnızca eşleşip eşleşmediği belirtilir."""
        donen = "yok" if self.donen_model is None else "ayni" if self.donen_model == self.istenen_model else "farkli"
        maliyet = "hesaplanamadi" if self.maliyet is None else f"{_yaz(self.maliyet)} {self.birim}"
        return (
            f"saglayici={self.saglayici} model={self.istenen_model} donen_model={donen} "
            f"girdi={self.girdi_token} cikti={self.cikti_token} toplam={self.toplam_token} "
            f"kullanim={self.kullanim_bilgisi} sure_ms={self.sure_ms} sonuc={self.sonuc} "
            f"maliyet={maliyet} kaynak={self.maliyet_kaynagi}"
        )


@dataclass(frozen=True)
class MaliyetOzeti:
    """Gerçek kredi ve tahmini USD ayrı toplanır; hiç kayıt yoksa ilgili tutar None'dır."""

    gercek_kredi: Decimal | None
    tahmini_usd: Decimal | None
    bilinmeyen: int

    def metin(self) -> str:
        parcalar = []
        if self.gercek_kredi is not None:
            parcalar.append(f"{_goster(self.gercek_kredi)} kredi (gerçek)")
        if self.tahmini_usd is not None:
            parcalar.append(f"{_goster(self.tahmini_usd)} $ (tahmini)")
        bilinen = " + ".join(parcalar)
        if self.bilinmeyen and not bilinen:
            return f"hesaplanamadı ({self.bilinmeyen} istek bilinmiyor)"
        # Sağlayıcı hatası gibi token bildirmeyen istekler tutara girmez; bu açıkça yazılır.
        ek = f"; maliyeti bilinmeyen {self.bilinmeyen} istek dahil değil" if self.bilinmeyen else ""
        return f"{bilinen}{ek}" if bilinen else "kullanım kaydı yok"


def _goster(tutar: Decimal) -> str:
    """Ekran için dört basamağa yuvarlar; yuvarlayınca sıfır görünecek küçük tutarı olduğu gibi yazar."""
    kisa = tutar.quantize(Decimal("0.0001"))
    return _yaz(kisa if kisa or not tutar else tutar).replace(".", ",")


def _yaz(tutar: Decimal) -> str:
    metin = f"{tutar:f}"
    return metin.rstrip("0").rstrip(".") if "." in metin else metin


def _token(deger: Any) -> int | None:
    return deger if type(deger) is int and 0 <= deger <= _AZAMI_TOKEN else None


def tokenlari_oku(usage: Any) -> Tokenlar:
    """Geçersiz veya eksik sayaç None kalır; tahmin edilmez."""
    if not isinstance(usage, dict):
        return Tokenlar()
    return Tokenlar(*(_token(usage.get(ad)) for ad in ("prompt_tokens", "completion_tokens", "total_tokens")))


def model_adini_temizle(ad: Any) -> str | None:
    """Sağlayıcıdan gelen adı yalnızca kısa ve düz bir model kimliğiyse kabul eder."""
    if not isinstance(ad, str) or not re.fullmatch(r"[A-Za-z0-9._:/@~-]{1,100}", ad):
        return None
    return ad.removeprefix("models/") or None


def _bildirilen_maliyet(saglayici: str, usage: Any) -> Decimal | None:
    # BYOK'ta `cost` yalnızca OpenRouter ücretidir, toplam tutar değildir.
    if saglayici != "openrouter" or not isinstance(usage, dict) or usage.get("is_byok"):
        return None
    deger = usage.get("cost")
    if type(deger) not in (int, float, Decimal) or not 0 <= deger <= _AZAMI_MALIYET:
        return None
    tutar = Decimal(str(deger))
    # Aşırı küçük üslü sayı metne çevrilirken belleği doldurabilir.
    return tutar if tutar.as_tuple().exponent >= -_AZAMI_ONDALIK else None


def _hesaplanan_maliyet(
    saglayici: str, donen_model: str | None, tokenlar: Tokenlar, fiyat: ModelFiyati | None, bugun: date
) -> Decimal | None:
    if fiyat is None or donen_model != fiyat.model.removeprefix("models/"):
        return None
    if fiyat.son_gecerlilik is not None and bugun > fiyat.son_gecerlilik:
        return None
    girdi, cikti, toplam = tokenlar
    if not girdi or cikti is None:  # Her istekte girdi vardır; 0 değeri eksik bilgidir.
        return None
    if saglayici == "gemini":
        # completion_tokens düşünme tokenlarını içermez ama onlar da çıktı fiyatıyla ücretlenir.
        if toplam is None or toplam < girdi + cikti:
            return None
        cikti = toplam - girdi
    return (girdi * fiyat.girdi + cikti * fiyat.cikti) / _MILYON


def kayit_olustur(
    *,
    saglayici: str,
    istenen_model: str,
    donen_model: Any,
    usage: Any,
    sure_ms: int,
    sonuc: str,
    fiyat: ModelFiyati | None,
    bugun: date,
) -> KullanimKaydi:
    """Sağlayıcıdan gelen güvenilmeyen alanlardan kayıt üretir; bozuk alan hata değil, eksik bilgidir."""
    tokenlar, donen = tokenlari_oku(usage), model_adini_temizle(donen_model)
    kaynak: MaliyetKaynagi = "saglayici"
    maliyet = _bildirilen_maliyet(saglayici, usage)
    if maliyet is None and sonuc not in _UCRETI_BELIRSIZ:
        kaynak, maliyet = "hesaplanan", _hesaplanan_maliyet(saglayici, donen, tokenlar, fiyat, bugun)
    return KullanimKaydi(
        saglayici, istenen_model, donen, *tokenlar, sure_ms, sonuc,
        maliyet, "hesaplanamadi" if maliyet is None else kaynak,
    )  # fmt: skip


def maliyet_ozeti(kayitlar: Iterable[KullanimKaydi]) -> MaliyetOzeti:
    """Düzeltme ve yedek istekleri dahil bütün kayıtları birimleri karıştırmadan toplar."""
    tutarlar: dict[str, list[Decimal]] = {"saglayici": [], "hesaplanan": []}
    bilinmeyen = 0
    for kayit in kayitlar:
        if kayit.maliyet is None:
            bilinmeyen += 1
        else:
            tutarlar[kayit.maliyet_kaynagi].append(kayit.maliyet)
    gercek, tahmini = (sum(t, Decimal(0)) if t else None for t in tutarlar.values())
    return MaliyetOzeti(gercek, tahmini, bilinmeyen)
