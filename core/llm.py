"""OpenAI uyumlu uç noktalar üzerinden sağlayıcıdan bağımsız LLM istemcisi.

OpenRouter ve Gemini aynı OpenAI uyumlu arayüzü sunar; sağlayıcı yalnızca
ortam değişkenleriyle değişir. Anahtarlar kodda tutulmaz, loglanmaz ve
hata mesajlarına eklenmez.
"""

import math
import os
from collections.abc import Mapping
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
VARSAYILAN_ZAMAN_ASIMI = 60.0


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
    zaman_asimi: float = Field(default=VARSAYILAN_ZAMAN_ASIMI, gt=0)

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
    `<ONEK>_BASE_URL` değişkenlerinden ayar üretir.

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

    zaman_asimi = oku("TIMEOUT") or VARSAYILAN_ZAMAN_ASIMI
    try:
        return LLMAyarlari(
            saglayici=saglayici,
            base_url=base_url or SAGLAYICI_ADRESLERI[saglayici],
            api_key=SecretStr(anahtar),
            model=model,
            zaman_asimi=zaman_asimi,
        )
    except ValidationError:
        raise LLMYapilandirmaHatasi(
            f"{onek} ayarları geçersiz (adres, model veya zaman aşımı)."
        ) from None


class LLMIstemcisi:
    """Yapılandırılmış yanıt ve embedding için ortak istemci."""

    def __init__(self, ayarlar: LLMAyarlari, sdk_istemcisi: Any = None) -> None:
        self.ayarlar = ayarlar
        if sdk_istemcisi is None:
            from openai import OpenAI

            sdk_istemcisi = OpenAI(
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
        try:
            return self._instructor().chat.completions.create(
                model=self.ayarlar.model,
                response_model=model_tipi,
                max_retries=deneme,
                temperature=0,
                messages=[
                    {"role": "system", "content": sistem},
                    {"role": "user", "content": kullanici},
                ],
            )
        except Exception as hata:
            # Özgün mesaj istem, yanıt veya hassas veri içerebilir; taşımıyoruz.
            tur = type(hata).__name__
        raise LLMHatasi(
            f"{self.ayarlar.saglayici} yapılandırılmış yanıt üretemedi ({tur})."
        ) from None

    def embed(self, metinler: list[str]) -> list[list[float]]:
        """Metinlerin embedding vektörlerini girdi sırasıyla döndürür."""
        try:
            yanit = self._sdk.embeddings.create(
                model=self.ayarlar.model, input=metinler
            )
            kayitlar = list(yanit.data)
            indeksler = [kayit.index for kayit in kayitlar]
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
