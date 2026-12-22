"""OpenAI uyumlu uç noktalar üzerinden sağlayıcıdan bağımsız LLM istemcisi.

OpenRouter ve Gemini aynı OpenAI uyumlu arayüzü sunar; sağlayıcı yalnızca
ortam değişkenleriyle değişir. Anahtarlar kodda tutulmaz, loglanmaz ve
hata mesajlarına eklenmez.
"""

import asyncio
import json
import logging
import math
import os
import re
import ssl
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Self, TypeVar
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    model_validator,
)

from core.kullanim import KullanimKaydi, ModelFiyati, kayit_olustur

ModelT = TypeVar("ModelT", bound=BaseModel)

Saglayici = Literal["openrouter", "gemini"]

SAGLAYICI_ADRESLERI: dict[str, str] = {
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
}
# Anahtarın yalnızca sağlayıcının kendi alan adına HTTPS ile gönderilmesi için.
SAGLAYICI_ALAN_ADLARI: dict[str, str] = {
    "openrouter": "openrouter.ai",
    "gemini": "generativelanguage.googleapis.com",
}
VARSAYILAN_EMBEDDING_MODELI = "gemini-embedding-001"
# Tek bir ağ adımında (bağlanma, sonraki veri parçasını bekleme) izin verilen süre. Sağlayıcı
# bağlantıyı boş veriyle canlı tutarsa hiç dolmayabilir; işlemi TOPLAM_SURE sınırlar.
VARSAYILAN_ZAMAN_ASIMI = 60.0
# Bir işlemin SDK ve instructor tekrarları ile aradaki beklemeler dahil üst sınırı.
VARSAYILAN_TOPLAM_SURE = 120.0
AZAMI_MAX_TOKENS = 999_999
AZAMI_YANIT_BAYTI = 2 * 1024 * 1024
# Bütün ilanların vektörleri tek yanıtta gelir ve 2 MB'ı aşabilir.
AZAMI_EMBEDDING_BAYTI = 16 * 1024 * 1024
_AZAMI_BAGLANMA_SURESI = 10.0
_GECERLILIK_ARALIGI = 0.25

# Başka bir sağlayıcıda sonuç verebilecek erişim sorunları; diğer hatalar yedeğe geçiş nedeni değildir.
GECICI_HATALAR = frozenset({"zaman_asimi", "baglanti", "hiz_siniri", "sunucu"})
_HATA_ACIKLAMALARI = {
    "zaman_asimi": "süre sınırı aşıldı",
    "baglanti": "bağlantı kurulamadı veya koptu",
    "sertifika": "sunucu sertifikası doğrulanamadı",
    "hiz_siniri": "sağlayıcının istek sınırı doldu",
    "sunucu": "sağlayıcı geçici olarak hizmet veremiyor",
    "yetki": "erişim reddedildi",
    "kredi": "sağlayıcı bakiyesi yetersiz",
    "bulunamadi": "model bulunamadı",
    "istek": "istek kabul edilmedi",
    "saglayici_hatasi": "sağlayıcı hata bildirdi",
    "gecersiz_yanit": "yanıt okunamadı",
    "gecersiz_cikti": "model çıktısı beklenen biçimde değil",
    "kesildi": "yanıt token sınırında kesildi",
    "filtre": "içerik filtresi yanıtı engelledi",
    "bos_yanit": "model boş yanıt verdi",
}
# DEBUG düzeyinde istek ve yanıt ayrıntısı yazabilen kütüphaneler.
_KUTUPHANE_LOGLARI = ("openai", "instructor", "httpx", "httpx2", "httpcore", "httpcore2")
_IZINLI_BASLIKLAR = frozenset({"accept", "connection", "user-agent"})


class LLMHatasi(RuntimeError):
    """Anahtar, istem veya model yanıtı içermeyen güvenli hata; `tur` hatanın sınıfıdır."""

    def __init__(self, mesaj: str = "", *, tur: str = "diger") -> None:
        super().__init__(mesaj)
        self.tur = tur


class LLMYapilandirmaHatasi(LLMHatasi):
    """Eksik veya geçersiz ortam değişkeni hatası."""


class IslemIptalHatasi(LLMHatasi):
    """İşlemin izni ortadan kalktı; yeni istek gönderilmedi ve süren bağlantı kapatıldı."""

    def __init__(self, mesaj: str = "Onay artık geçerli olmadığı için işlem durduruldu.") -> None:
        super().__init__(mesaj, tur="iptal")


@dataclass(frozen=True)
class IstekDenetimi:
    """Tek işlemin HTTP isteklerini denetleyen geri çağrılar.

    `once` her HTTP isteğinden hemen önce çalışır; LLMHatasi verirse istek gönderilmez.
    `gecerli` yanıt beklenirken düzenli sorulur; False ise bağlantı kapatılır.
    `kaydet` gönderilen her HTTP isteğinin kullanım kaydını alır.
    """

    once: Callable[[], None]
    gecerli: Callable[[], bool]
    kaydet: Callable[[KullanimKaydi], None]


class LLMAyarlari(BaseModel):
    """Tek bir sağlayıcı bağlantısının ayarları; anahtar SecretStr ile gizlenir."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    saglayici: Saglayici
    base_url: str
    api_key: SecretStr
    model: str = Field(min_length=1)
    zaman_asimi: float = Field(default=VARSAYILAN_ZAMAN_ASIMI, gt=0, allow_inf_nan=False)
    toplam_sure: float = Field(default=VARSAYILAN_TOPLAM_SURE, gt=0, allow_inf_nan=False)
    # Tek yanıtın token üst sınırı; None ise istekte gönderilmez ve sağlayıcının varsayılanı geçerlidir.
    max_tokens: int | None = Field(default=None, ge=1, le=AZAMI_MAX_TOKENS)
    fiyat: ModelFiyati | None = None

    @model_validator(mode="after")
    def adresi_dogrula(self) -> Self:
        """Adres HTTPS olmalı ve seçilen sağlayıcının alan adını göstermelidir."""
        try:
            adres = urlsplit(self.base_url)
            port = adres.port
        except ValueError:
            raise ValueError("base_url geçersiz.") from None
        if (
            adres.scheme != "https"
            or adres.hostname != SAGLAYICI_ALAN_ADLARI[self.saglayici]
            or adres.username is not None
            or adres.password is not None
            or port not in (None, 443)
        ):
            raise ValueError("base_url sağlayıcıya ait bir HTTPS adresi olmalıdır.")
        return self


def embedding_dogrula(
    vektorler: Any, adet: int, boyut: int | None = None
) -> list[list[float]]:
    """Embedding sayısını, boyut tutarlılığını ve sonlu değerleri denetler.

    Geçersiz durumda içerik taşımayan LLMHatasi verir; çağıran taraf seyrek
    aramaya dönebilir.
    """
    try:
        sonuc = [[float(deger) for deger in vektor] for vektor in vektorler]
    except (TypeError, ValueError):
        raise LLMHatasi("Embedding sayısal olmayan değer içeriyor.") from None

    if adet < 1 or len(sonuc) != adet:
        raise LLMHatasi("Embedding sayısı girdi sayısıyla eşleşmiyor.")
    beklenen = boyut if boyut is not None else len(sonuc[0])
    if beklenen < 1 or any(len(vektor) != beklenen for vektor in sonuc):
        raise LLMHatasi("Embedding boyutları tutarsız.")
    if not all(math.isfinite(deger) for vektor in sonuc for deger in vektor):
        raise LLMHatasi("Embedding sonlu olmayan değer içeriyor.")
    if any(not any(vektor) for vektor in sonuc):
        # Sıfır vektör kosinüs benzerliğinde tanımsızdır.
        raise LLMHatasi("Embedding sıfır vektör içeriyor.")
    return sonuc


def _gemini_indekslerini_normalize(indeksler: list[Any]) -> list[Any]:
    """Gemini'nin OpenAI uyumlu uç noktası sıfır indeksini None döndürebiliyor
    (canlı yanıtta [None, 1] ve tek metinde [None] gözlemlendi).

    Yalnızca tam olarak bir None varsa ve diğer indeksler 1..n-1 aralığını
    benzersiz, eksiksiz tamsayılarla dolduruyorsa None 0 kabul edilir. Diğer her
    durumda liste değiştirilmeden döner ve genel doğrulama onu reddeder.
    """
    if indeksler.count(None) != 1:
        return indeksler
    digerleri = [i for i in indeksler if i is not None]
    if all(type(i) is int for i in digerleri) and sorted(digerleri) == list(
        range(1, len(indeksler))
    ):
        return [0 if i is None else i for i in indeksler]
    return indeksler


def _ortami_al(ortam: Mapping[str, str] | None) -> Mapping[str, str]:
    if ortam is None:
        from dotenv import load_dotenv

        load_dotenv(override=False)
        ortam = os.environ
    return ortam


def _fiyati_oku(onek: str, oku: Callable[[str], str]) -> ModelFiyati | None:
    """`<ONEK>_PRICE_MODEL`, `_INPUT`, `_OUTPUT` (1M token başına USD) ve isteğe bağlı `_VALID_UNTIL`."""
    model, girdi, cikti, son = (oku(f"PRICE_{ad}") for ad in ("MODEL", "INPUT", "OUTPUT", "VALID_UNTIL"))
    if not (model or girdi or cikti or son):
        return None
    if model and all(re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,8})?", tutar) for tutar in (girdi, cikti)):
        try:
            if son and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", son):
                raise ValueError
            return ModelFiyati(
                model=model,
                girdi=Decimal(girdi),
                cikti=Decimal(cikti),
                son_gecerlilik=date.fromisoformat(son) if son else None,
            )
        except ValueError:
            pass
    raise LLMYapilandirmaHatasi(
        f"{onek}_PRICE_MODEL, {onek}_PRICE_INPUT ve {onek}_PRICE_OUTPUT birlikte ve geçerli olmalıdır; "
        f"{onek}_PRICE_VALID_UNTIL verilirse YYYY-AA-GG biçiminde olmalıdır."
    )


def ayarlari_yukle(
    onek: Literal["LLM", "LLM_YEDEK", "EMBEDDING"] = "LLM",
    ortam: Mapping[str, str] | None = None,
) -> LLMAyarlari:
    """`<ONEK>_PROVIDER`, `<ONEK>_API_KEY`, `<ONEK>_MODEL` ve isteğe bağlı
    `<ONEK>_BASE_URL`, `<ONEK>_TIMEOUT`, `<ONEK>_TOTAL_TIMEOUT` değişkenlerinden ayar üretir.
    İsteğe bağlı `MAX_TOKENS` ve `PRICE_*` yalnızca sohbet modelleri için okunur.

    `ortam` verilmezse .env dosyası (varsa) yüklenir ve os.environ okunur.
    EMBEDDING için sağlayıcı varsayılanı gemini, model varsayılanı
    gemini-embedding-001'dir; LLM için model adı zorunludur.
    """
    ortam = _ortami_al(ortam)

    def oku(ad: str) -> str:
        return (ortam.get(f"{onek}_{ad}") or "").strip()

    varsayilan_saglayici = "gemini" if onek == "EMBEDDING" else ""
    saglayici = (oku("PROVIDER") or varsayilan_saglayici).lower()
    base_url = oku("BASE_URL")

    if not saglayici and base_url:
        # Geriye uyumluluk: yalnızca adres verilmişse sağlayıcıyı adresten çıkar.
        saglayici = next(
            (ad for ad, adres in SAGLAYICI_ADRESLERI.items() if adres in base_url),
            "",
        )
    if saglayici not in SAGLAYICI_ADRESLERI:
        raise LLMYapilandirmaHatasi(
            f"{onek}_PROVIDER 'openrouter' veya 'gemini' olmalıdır."
        )

    anahtar = oku("API_KEY")
    if not anahtar or anahtar == "buraya-anahtar":
        raise LLMYapilandirmaHatasi(f"{onek}_API_KEY tanımlı değil.")

    model = oku("MODEL")
    if not model and onek == "EMBEDDING":
        model = VARSAYILAN_EMBEDDING_MODELI
    if not model:
        raise LLMYapilandirmaHatasi(f"{onek}_MODEL tanımlı değil.")

    max_tokens = oku("MAX_TOKENS") if onek != "EMBEDDING" else ""
    if max_tokens and not re.fullmatch(r"[1-9][0-9]{0,5}", max_tokens):
        raise LLMYapilandirmaHatasi(
            f"{onek}_MAX_TOKENS 1 ile {AZAMI_MAX_TOKENS} arasında bir tam sayı olmalıdır."
        )

    fiyat = _fiyati_oku(onek, oku) if onek != "EMBEDDING" else None
    # Tanımlanmayan süre aktarılmaz; `model_fields_set` açıkça verilen değeri varsayılandan ayırır.
    sureler = {"zaman_asimi": oku("TIMEOUT"), "toplam_sure": oku("TOTAL_TIMEOUT")}
    try:
        return LLMAyarlari(
            saglayici=saglayici,
            base_url=base_url or SAGLAYICI_ADRESLERI[saglayici],
            api_key=SecretStr(anahtar),
            model=model,
            max_tokens=int(max_tokens) if max_tokens else None,
            fiyat=fiyat,
            **{ad: deger for ad, deger in sureler.items() if deger},
        )
    except ValidationError:
        raise LLMYapilandirmaHatasi(
            f"{onek} ayarları geçersiz (adres, model veya zaman aşımı)."
        ) from None


def yedek_ayarlari_yukle(birincil: LLMAyarlari, ortam: Mapping[str, str] | None = None) -> LLMAyarlari | None:
    """`LLM_YEDEK_*` ayarlarını okur; hiçbiri yoksa None döner, yarım tanımlıysa hata verir."""
    ortam = _ortami_al(ortam)
    if not any(ad.startswith("LLM_YEDEK_") and (deger or "").strip() for ad, deger in ortam.items()):
        return None
    yedek = ayarlari_yukle("LLM_YEDEK", ortam)
    if yedek.saglayici == birincil.saglayici:
        raise LLMYapilandirmaHatasi("LLM_YEDEK_PROVIDER birincil sağlayıcıdan farklı olmalıdır.")
    return yedek


# --- HTTP isteklerinin denetimi ---


class _Durdur(Exception):
    """HTTP kancasından çıkış. ValueError türleri kullanılmaz: instructor onlarda yeniden istek gönderir."""


class _YanitReddi(Exception):
    """Yanıt boyut sınırını aştı."""


def _durum_turu(durum: int) -> str:
    if durum >= 500:
        return "sunucu"
    return {401: "yetki", 402: "kredi", 403: "yetki", 404: "bulunamadi", 408: "zaman_asimi", 429: "hiz_siniri"}.get(
        durum, "istek"
    )


def _ondalik(metin: str) -> Decimal | None:
    try:
        return Decimal(metin)
    except InvalidOperation:
        return None


def _govdeyi_coz(veri: bytes) -> Any:
    """Yanıtı çözer; okunamıyorsa None döner. Gemini hatayı tek öğeli liste içinde gönderebiliyor."""
    try:
        govde = json.loads(veri, parse_float=_ondalik, parse_constant=lambda _: None)
    except (ValueError, RecursionError):
        return None
    return govde[0] if isinstance(govde, list) and len(govde) == 1 else govde


def _yanit_sorunu(durum: int, govde: Any) -> str | None:
    """Yeni istekle düzelmeyecek yanıtın hata türü; model çıktısı denetlenebilir durumdaysa None."""
    if not 200 <= durum < 300:
        return _durum_turu(durum)
    if not isinstance(govde, dict):
        return "gecersiz_yanit"
    secimler = govde.get("choices")
    secim = secimler[0] if isinstance(secimler, list) and secimler and isinstance(secimler[0], dict) else {}
    bitis = secim.get("finish_reason")
    # Yanıt üretilirken oluşan hata HTTP 200 içinde gelebilir.
    hata = govde.get("error") or secim.get("error")
    if hata or bitis == "error":
        kod = str(hata.get("code")) if isinstance(hata, dict) else ""
        return _durum_turu(int(kod)) if re.fullmatch(r"[45][0-9]{2}", kod) else "saglayici_hatasi"
    if not secim:
        return "gecersiz_yanit"
    mesaj = secim.get("message") if isinstance(secim.get("message"), dict) else {}
    if bitis == "length":
        return "kesildi"
    if str(bitis).startswith("content_filter") or mesaj.get("refusal"):
        return "filtre"
    if mesaj.get("tool_calls") or mesaj.get("function_call"):
        # Araç istenmez. Düzeltme isteğinde Pydantic bu alanların değerini uyarı olarak stderr'e yazabilir.
        return "gecersiz_yanit"
    icerik = mesaj.get("content")
    return None if isinstance(icerik, str) and icerik.strip() else "bos_yanit"


def _zincirde(hata: BaseException | None, *turler: type[BaseException]) -> bool:
    gorulen: set[int] = set()
    while hata is not None and id(hata) not in gorulen:
        if isinstance(hata, turler):
            return True
        gorulen.add(id(hata))
        hata = hata.__cause__ or hata.__context__
    return False


@dataclass
class _Istek:
    baslangic: float
    sure_ms: int | None = None
    usage: Any = None
    model: Any = None
    sonuc: str | None = None


class _IslemTakibi:
    """Tek işlemin HTTP istekleri; işlemler arasında paylaşılmaz."""

    def __init__(self, ayarlar: LLMAyarlari, denetim: IstekDenetimi) -> None:
        self._ayarlar, self._denetim = ayarlar, denetim
        self._istekler: list[_Istek] = []
        self.engel: LLMHatasi | None = None  # Kütüphaneler hatayı sardığı için özgün tür burada saklanır.

    def gonderilecek(self) -> None:
        if self._istekler and self._istekler[-1].sonuc is None:
            self._istekler[-1].sonuc = "gecersiz_cikti"  # instructor yalnızca bu durumda yeniden dener.
        try:
            self._denetim.once()
        except LLMHatasi as hata:
            # Düzeltme isteğinde önceki hata zincire eklenir; model çıktısı taşıyabilir.
            hata.__cause__ = hata.__context__ = None
            self.engel = hata.with_traceback(None)
        except Exception:
            self.engel = IslemIptalHatasi()
        if self.engel is not None:
            raise _Durdur from None
        self._istekler.append(_Istek(time.monotonic()))

    def yanit_geldi(self, durum: int, veri: bytes | None) -> None:
        """`veri` None ise gövde okunmadan reddedilmiştir."""
        istek = self._istekler[-1]
        istek.sure_ms = self._gecen(istek)
        govde = _govdeyi_coz(veri) if veri is not None else None
        if isinstance(govde, dict):
            istek.usage, istek.model = govde.get("usage"), govde.get("model")
        istek.sonuc = _yanit_sorunu(durum, govde)
        if istek.sonuc is not None:
            raise _Durdur

    def gecerliligi_denetle(self) -> None:
        try:
            gecerli = self._denetim.gecerli() is True
        except Exception:
            gecerli = False
        if not gecerli:
            self.engel = IslemIptalHatasi()
            if self._istekler:
                self._istekler[-1].sonuc = "iptal"
            raise _Durdur

    def hata(self, hata: Exception) -> LLMHatasi:
        """Kütüphane hatasını içerik taşımayan, türü belli bir hataya çevirir."""
        from openai import APIConnectionError, APITimeoutError

        if self.engel is not None:
            return self.engel
        son = self._istekler[-1] if self._istekler else None
        if isinstance(hata, TimeoutError):
            tur = "zaman_asimi"
        elif son is None:
            tur = "diger"
        elif son.sure_ms is not None:
            tur = son.sonuc or "gecersiz_cikti"
        elif _zincirde(hata, ssl.SSLCertVerificationError):
            tur = "sertifika"
        elif _zincirde(hata, APITimeoutError):
            tur = "zaman_asimi"
        else:
            tur = "baglanti" if _zincirde(hata, APIConnectionError) else "diger"
        if son is not None:
            son.sonuc = tur
        return LLMHatasi(
            f"{self._ayarlar.saglayici} yapılandırılmış yanıt üretemedi "
            f"({_HATA_ACIKLAMALARI.get(tur, 'beklenmeyen hata')}).",
            tur=tur,
        )

    def basarili(self) -> None:
        if self._istekler:
            self._istekler[-1].sonuc = "basarili"

    def kaydet(self) -> None:
        """Yanıtı gelmeyenler dahil gönderilen bütün istekleri kaydeder."""
        for istek in self._istekler:
            self._denetim.kaydet(
                kayit_olustur(
                    saglayici=self._ayarlar.saglayici,
                    istenen_model=self._ayarlar.model,
                    donen_model=istek.model,
                    usage=istek.usage,
                    sure_ms=self._gecen(istek) if istek.sure_ms is None else istek.sure_ms,
                    sonuc=istek.sonuc or "diger",
                    fiyat=self._ayarlar.fiyat,
                    bugun=datetime.now(UTC).date(),
                )
            )

    @staticmethod
    def _gecen(istek: _Istek) -> int:
        return round((time.monotonic() - istek.baslangic) * 1000)


class _BeklemeyenHavuz(ThreadPoolExecutor):
    """Olay döngüsü kapanırken süren DNS sorgusunu beklemez; süre sınırı ve iptal gecikmez."""

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        super().shutdown(wait=False, cancel_futures=True)


def _loglari_kis() -> None:
    # Her işlemde uygulanır: OPENAI_LOG gibi ayarlar düzeyi kütüphane yüklenirken değiştirebilir.
    for ad in _KUTUPHANE_LOGLARI:
        kayitci = logging.getLogger(ad)
        if kayitci.getEffectiveLevel() < logging.WARNING:
            kayitci.setLevel(logging.WARNING)


async def _gorevi_izle(gorev: asyncio.Future, takip: _IslemTakibi) -> Any:
    """Görevi izin geçerli kaldıkça bekler; hangi yoldan çıkılırsa çıkılsın görev sonlandırılır."""
    try:
        while not (await asyncio.wait({gorev}, timeout=_GECERLILIK_ARALIGI))[0]:
            takip.gecerliligi_denetle()
        sonuc = gorev.result()
        takip.gecerliligi_denetle()  # İzin, yanıtla aynı anda kalkmış olabilir.
        return sonuc
    finally:
        gorev.cancel()
        # Sonucu alınmayan görevin hatası, CV içerebilen metniyle asyncio loguna yazılır.
        await asyncio.gather(gorev, return_exceptions=True)


def _http_istemcisi(ayarlar: LLMAyarlari, yanit_siniri: int, takip: _IslemTakibi | None) -> Any:
    """Yalnızca ayarlardaki adrese, yalnızca ayarlardaki anahtarla bağlanan HTTP istemcisi."""
    from httpx2 import URL, AsyncByteStream
    from openai import DefaultAsyncHttpxClient

    hedef = URL(ayarlar.base_url)

    class SinirliAkis(AsyncByteStream):
        def __init__(self, akis: Any) -> None:
            self._akis = akis

        async def __aiter__(self) -> AsyncIterator[bytes]:
            toplam = 0
            async for parca in self._akis:
                toplam += len(parca)
                if toplam > yanit_siniri:
                    raise _YanitReddi
                yield parca

        async def aclose(self) -> None:
            await self._akis.aclose()

    async def istekten_once(istek: Any) -> None:
        if (istek.url.scheme, istek.url.host, istek.url.port) != (hedef.scheme, hedef.host, hedef.port):
            raise _Durdur
        # SDK, OPENAI_CUSTOM_HEADERS gibi ortam değişkenlerinden anahtarı ve hedefi değiştiren başlık ekleyebilir.
        for ad in set(istek.headers) - _IZINLI_BASLIKLAR:
            del istek.headers[ad]
        istek.headers["Host"] = hedef.netloc.decode("ascii")
        istek.headers["Authorization"] = f"Bearer {ayarlar.api_key.get_secret_value()}"
        istek.headers["Accept-Encoding"] = "identity"
        istek.headers["Content-Type"] = "application/json"
        istek.headers["Content-Length"] = str(len(istek.content))
        if takip is not None:
            takip.gonderilecek()

    async def yanittan_once(yanit: Any) -> None:
        veri = None
        # Sıkıştırılmış küçük bir yanıt bellekte yüzlerce megabayta açılabilir.
        if yanit.headers.get("Content-Encoding", "identity").strip().lower() in ("", "identity"):
            yanit.stream = SinirliAkis(yanit.stream)
            try:
                veri = await yanit.aread()
            except _YanitReddi:
                pass
        if takip is not None:
            takip.yanit_geldi(yanit.status_code, veri)
        if veri is None:
            raise _Durdur

    return DefaultAsyncHttpxClient(
        timeout=ayarlar.zaman_asimi,
        # Yönlendirme izlenmez: CV metni, doğrulanmış sağlayıcı adresinin dışına gidebilirdi.
        follow_redirects=False,
        # Ortamdaki vekil sunucu ve sertifika ayarları kullanılmaz.
        trust_env=False,
        event_hooks={"request": [istekten_once], "response": [yanittan_once]},
    )


class LLMIstemcisi:
    """Yapılandırılmış yanıt ve embedding için ortak istemci.

    Metotlar eşzamanlıdır; istekler içeride asenkron SDK ile yapılır. Böylece `toplam_sure`
    dolunca süren istek gerçekten iptal edilir ve bağlantısı kapanır. Dışarıdan verilen
    `sdk_istemcisi` eşzamanlı kullanılır ve süre sınırı onu verenin sorumluluğundadır.
    """

    def __init__(self, ayarlar: LLMAyarlari, sdk_istemcisi: Any = None) -> None:
        self.ayarlar = ayarlar
        self._sureli = sdk_istemcisi is None
        if sdk_istemcisi is None:
            from openai import AsyncOpenAI, DefaultAsyncHttpxClient

            sdk_istemcisi = AsyncOpenAI(
                base_url=ayarlar.base_url,
                api_key=ayarlar.api_key.get_secret_value(),
                timeout=ayarlar.zaman_asimi,
                max_retries=2,
                # İstekler `_http_istemcisi` ile gönderilir; SDK'nın ortam ayarlarını okuması engellenir.
                http_client=DefaultAsyncHttpxClient(trust_env=False),
            )
        self._sdk = sdk_istemcisi
        self._yapilandirilmis = None

    def __repr__(self) -> str:
        return (
            f"LLMIstemcisi(saglayici={self.ayarlar.saglayici!r}, "
            f"model={self.ayarlar.model!r})"
        )

    def _sinirli_calistir(
        self,
        islem: Callable[[Any], Awaitable[Any]],
        takip: _IslemTakibi | None = None,
        yanit_siniri: int = AZAMI_YANIT_BAYTI,
    ) -> Any:
        """İşlemi toplam süre sınırıyla çalıştırır; süre dolarsa TimeoutError yükseltir.

        `takip` verilirse SDK'nın kendi tekrarları kapanır ve izin kalkınca bağlantı kesilir.
        """
        from openai import Timeout

        _loglari_kis()
        sure = self.ayarlar.zaman_asimi

        async def calistir() -> Any:
            asyncio.get_running_loop().set_default_executor(_BeklemeyenHavuz(max_workers=2))
            async with asyncio.timeout(self.ayarlar.toplam_sure):
                # Bağlantı havuzu olay döngüsüne bağlıdır; her işlem kendi havuzunu açıp kapatır.
                async with _http_istemcisi(self.ayarlar, yanit_siniri, takip) as http:
                    if takip is None:
                        return await islem(self._sdk.with_options(http_client=http))
                    sdk = self._sdk.with_options(
                        http_client=http,
                        max_retries=0,
                        timeout=Timeout(sure, connect=min(sure, _AZAMI_BAGLANMA_SURESI)),
                    )
                    return await _gorevi_izle(asyncio.ensure_future(islem(sdk)), takip)

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(calistir())
        # Çağıran zaten bir olay döngüsündeyse ayrı iş parçacığında çalıştırılır ve beklenir.
        with ThreadPoolExecutor(max_workers=1) as havuz:
            return havuz.submit(asyncio.run, calistir()).result()

    def _instructor(self) -> Any:
        if self._yapilandirilmis is None:
            import instructor

            self._yapilandirilmis = instructor.from_openai(
                self._sdk, mode=instructor.Mode.JSON
            )
        return self._yapilandirilmis

    def yapilandirilmis_yanit(
        self,
        model_tipi: type[ModelT],
        sistem: str,
        kullanici: str,
        deneme: int = 2,
        denetim: IstekDenetimi | None = None,
    ) -> ModelT:
        """Yanıtı Pydantic modeline göre doğrulanmış olarak döndürür.

        `denetim` verilirse her HTTP isteği önce ona sorulur, en fazla bir düzeltme istenir ve
        hata, `LLMHatasi.tur` alanında sınıflandırılır.
        """
        istek = {
            "model": self.ayarlar.model,
            "response_model": model_tipi,
            "max_retries": deneme if denetim is None else min(deneme, 1),
            "temperature": 0,
            "messages": [
                {"role": "system", "content": sistem},
                {"role": "user", "content": kullanici},
            ],
        }
        if self.ayarlar.max_tokens is not None:
            istek["max_tokens"] = self.ayarlar.max_tokens
        if self.ayarlar.saglayici == "openrouter":
            # OpenRouter isteği alt sağlayıcılara dağıtır; kullanıcı verisi toplayanlar dışlanır.
            istek["extra_body"] = {"provider": {"data_collection": "deny"}}

        def asenkron(sdk: Any) -> Awaitable[ModelT]:
            import instructor

            sarili = instructor.from_openai(sdk, mode=instructor.Mode.JSON)
            return sarili.chat.completions.create(**istek)

        if denetim is not None:
            return self._denetimli_yanit(istek, asenkron, denetim)
        try:
            if self._sureli:
                return self._sinirli_calistir(asenkron)
            return self._instructor().chat.completions.create(**istek)
        except TimeoutError:
            tur = "toplam süre sınırı aşıldı"
        except Exception as hata:
            # Özgün mesaj istem, yanıt veya hassas veri içerebilir; taşımıyoruz.
            tur = type(hata).__name__
            if tur == "IncompleteOutputException":
                tur = "yanıt token sınırında kesildi"
        raise LLMHatasi(
            f"{self.ayarlar.saglayici} yapılandırılmış yanıt üretemedi ({tur})."
        ) from None

    def _denetimli_yanit(
        self, istek: dict[str, Any], asenkron: Callable[[Any], Awaitable[Any]], denetim: IstekDenetimi
    ) -> Any:
        takip = _IslemTakibi(self.ayarlar, denetim)
        try:
            if self._sureli:
                yanit = self._sinirli_calistir(asenkron, takip)
            else:
                # Dışarıdan verilen SDK'nın HTTP katmanı izlenemez; izin yalnızca çağrıdan önce aranır.
                denetim.once()
                yanit = self._instructor().chat.completions.create(**istek)
            takip.basarili()
            return yanit
        except LLMHatasi as hata:
            sonuc = hata
        except Exception as hata:
            sonuc = takip.hata(hata)
        finally:
            takip.kaydet()
        raise sonuc from None

    def embed(self, metinler: list[str]) -> list[list[float]]:
        """Metinlerin embedding vektörlerini girdi sırasıyla döndürür."""
        istek = {"model": self.ayarlar.model, "input": metinler}
        try:
            if self._sureli:
                yanit = self._sinirli_calistir(
                    lambda sdk: sdk.embeddings.create(**istek), yanit_siniri=AZAMI_EMBEDDING_BAYTI
                )
            else:
                yanit = self._sdk.embeddings.create(**istek)
            kayitlar = list(yanit.data)
            indeksler = [kayit.index for kayit in kayitlar]
        except TimeoutError:
            tur = "toplam süre sınırı aşıldı"
        except Exception as hata:
            tur = type(hata).__name__
        else:
            if self.ayarlar.saglayici == "gemini":
                indeksler = _gemini_indekslerini_normalize(indeksler)
            # Her girdi için tam bir kayıt olmalı: indeksler 0..n-1, benzersiz ve eksiksiz.
            if all(type(i) is int for i in indeksler) and sorted(indeksler) == list(
                range(len(metinler))
            ):
                sirali = sorted(zip(indeksler, kayitlar), key=lambda cift: cift[0])
                vektorler = [kayit.embedding for _, kayit in sirali]
                return embedding_dogrula(vektorler, len(metinler))
            tur = "eksik veya yinelenen indeks"
        raise LLMHatasi(
            f"{self.ayarlar.saglayici} embedding üretemedi ({tur})."
        ) from None
