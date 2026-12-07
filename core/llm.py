"""OpenAI uyumlu uç noktalar üzerinden sağlayıcıdan bağımsız LLM istemcisi.

OpenRouter ve Gemini aynı OpenAI uyumlu arayüzü sunar; sağlayıcı yalnızca
ortam değişkenleriyle değişir. Anahtarlar kodda tutulmaz, loglanmaz ve
hata mesajlarına eklenmez.
"""

import asyncio
import math
import os
import re
from collections.abc import Awaitable, Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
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


class LLMHatasi(RuntimeError):
    """Anahtar, istem veya model yanıtı içermeyen güvenli hata."""


class LLMYapilandirmaHatasi(LLMHatasi):
    """Eksik veya geçersiz ortam değişkeni hatası."""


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


def ayarlari_yukle(
    onek: Literal["LLM", "EMBEDDING"] = "LLM",
    ortam: Mapping[str, str] | None = None,
) -> LLMAyarlari:
    """`<ONEK>_PROVIDER`, `<ONEK>_API_KEY`, `<ONEK>_MODEL` ve isteğe bağlı
    `<ONEK>_BASE_URL`, `<ONEK>_TIMEOUT`, `<ONEK>_TOTAL_TIMEOUT` değişkenlerinden ayar üretir.
    İsteğe bağlı `LLM_MAX_TOKENS` yalnızca sohbet modeli için okunur.

    `ortam` verilmezse .env dosyası (varsa) yüklenir ve os.environ okunur.
    EMBEDDING için sağlayıcı varsayılanı gemini, model varsayılanı
    gemini-embedding-001'dir; LLM için model adı zorunludur.
    """
    if ortam is None:
        from dotenv import load_dotenv

        load_dotenv(override=False)
        ortam = os.environ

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

    max_tokens = oku("MAX_TOKENS") if onek == "LLM" else ""
    if max_tokens and not re.fullmatch(r"[1-9][0-9]{0,5}", max_tokens):
        raise LLMYapilandirmaHatasi(
            f"LLM_MAX_TOKENS 1 ile {AZAMI_MAX_TOKENS} arasında bir tam sayı olmalıdır."
        )

    zaman_asimi = oku("TIMEOUT") or VARSAYILAN_ZAMAN_ASIMI
    try:
        return LLMAyarlari(
            saglayici=saglayici,
            base_url=base_url or SAGLAYICI_ADRESLERI[saglayici],
            api_key=SecretStr(anahtar),
            model=model,
            zaman_asimi=zaman_asimi,
            toplam_sure=oku("TOTAL_TIMEOUT") or VARSAYILAN_TOPLAM_SURE,
            max_tokens=int(max_tokens) if max_tokens else None,
        )
    except ValidationError:
        raise LLMYapilandirmaHatasi(
            f"{onek} ayarları geçersiz (adres, model veya zaman aşımı)."
        ) from None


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
            from openai import AsyncOpenAI

            sdk_istemcisi = AsyncOpenAI(
                base_url=ayarlar.base_url,
                api_key=ayarlar.api_key.get_secret_value(),
                timeout=ayarlar.zaman_asimi,
                max_retries=2,
            )
        self._sdk = sdk_istemcisi
        self._yapilandirilmis = None

    def __repr__(self) -> str:
        return (
            f"LLMIstemcisi(saglayici={self.ayarlar.saglayici!r}, "
            f"model={self.ayarlar.model!r})"
        )

    def _sinirli_calistir(self, islem: Callable[[Any], Awaitable[Any]]) -> Any:
        """İşlemi toplam süre sınırıyla çalıştırır; süre dolarsa TimeoutError yükseltir."""
        from openai import DefaultAsyncHttpxClient

        async def calistir() -> Any:
            async with asyncio.timeout(self.ayarlar.toplam_sure):
                # Bağlantı havuzu olay döngüsüne bağlıdır; her işlem kendi havuzunu açıp kapatır.
                # Yönlendirme izlenmez: CV metni, doğrulanmış sağlayıcı adresinin dışına gidebilirdi.
                async with DefaultAsyncHttpxClient(
                    timeout=self.ayarlar.zaman_asimi, follow_redirects=False
                ) as http:
                    return await islem(self._sdk.with_options(http_client=http))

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
    ) -> ModelT:
        """Yanıtı Pydantic modeline göre doğrulanmış olarak döndürür."""
        istek = {
            "model": self.ayarlar.model,
            "response_model": model_tipi,
            "max_retries": deneme,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": sistem},
                {"role": "user", "content": kullanici},
            ],
        }
        if self.ayarlar.max_tokens is not None:
            istek["max_tokens"] = self.ayarlar.max_tokens

        def asenkron(sdk: Any) -> Awaitable[ModelT]:
            import instructor

            sarili = instructor.from_openai(sdk, mode=instructor.Mode.JSON)
            return sarili.chat.completions.create(**istek)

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

    def embed(self, metinler: list[str]) -> list[list[float]]:
        """Metinlerin embedding vektörlerini girdi sırasıyla döndürür."""
        istek = {"model": self.ayarlar.model, "input": metinler}
        try:
            if self._sureli:
                yanit = self._sinirli_calistir(lambda sdk: sdk.embeddings.create(**istek))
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
