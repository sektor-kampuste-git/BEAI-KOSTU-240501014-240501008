"""Kullanıcı oturumu, paylaşılan ilan indeksi ve kullanım sınırları.

Kullanıcıya ait her şey yalnızca `st.session_state` içindeki `Oturum` nesnesinde durur; ham CV
metni hiç saklanmaz. `st.cache_resource` bütün kullanıcılar arasında paylaşılır. Bu yüzden
önbellekteki işlevler kullanıcı verisi parametresi almaz: yalnızca sentetik ilanlar ve onların
indeksi paylaşılır. Günlük sayaçlar modül düzeyindedir ve yalnızca gün ile adet tutar.

Bir analiz oturumdan tek hak, günlük sınırdan ise gönderilen her HTTP isteği için bir hak düşer.
"""

import copy
import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from threading import Lock, RLock
from typing import Any

import streamlit as st

from core.basvuru_paketi import BasvuruPaketi, PaketAyarlari, basvuru_paketi_dogrula
from core.cv_analiz import CVCikarimSonucu, CVOnizleme, GozdenGecirmeOnayi
from core.cv_oneri import OneriSonucu
from core.kullanim import KullanimKaydi
from core.llm import (
    GECICI_HATALAR,
    IslemIptalHatasi,
    IstekDenetimi,
    LLMAyarlari,
    LLMHatasi,
    LLMIstemcisi,
    LLMYapilandirmaHatasi,
    ayarlari_yukle,
    yedek_ayarlari_yukle,
)
from core.rag import Ilan, IlanGereksinimleri, IlanIndeksi, ilanlari_yukle
from core.uyum_skoru import UyumSonucu

_OTURUM_ANAHTARI = "beai_oturum"
VARSAYILAN_OTURUM_SINIRI = 15
VARSAYILAN_GUNLUK_SINIR = 200
AZAMI_ANALIZ_ISTEGI = 4
AZAMI_SAGLAYICI_ISTEGI = 2
# Ortam değişkenleri bu değerleri düşürebilir, yükseltemez.
BIRINCIL_SURE_SINIRI = 240.0
YEDEK_SURE_SINIRI = 60.0
# Yedek sağlayıcı yoksa sunucu hatasında (5xx) bu bekleme süreleriyle yeniden denenir.
SUNUCU_HATASI_BEKLEMELERI = (1.0, 2.0, 4.0)
CIKTI_TOKEN_SINIRI = 16_000
_SAGLAYICI_ADLARI = {"openrouter": "OpenRouter", "gemini": "Google Gemini"}
_GUNLUK_SINIR_MESAJI = "Uygulamanın günlük yapay zekâ kullanım sınırı doldu. Lütfen yarın yeniden deneyin."
_kullanim_logu = logging.getLogger("beai.kullanim")
# Kayıtlar yalnızca sağlayıcı, model, token, süre ve maliyet taşır. Python varsayılan olarak INFO kaydını
# göstermediği için düzey ve çıktı burada açılır; Streamlit Cloud bu çıktıyı uygulama günlüğünde gösterir.
_kullanim_logu.setLevel(logging.INFO)
if not _kullanim_logu.handlers:
    _kullanim_logu.addHandler(logging.StreamHandler())
# Embedding servisi geçici olarak kapalıysa indeks yerel aramayla kurulur; süre dolunca yeniden denenir.
_INDEKS_OMRU_SN = 3600


class OturumHatasi(ValueError):
    """Adım sırası veya onay geçersiz; mesaj CV ya da ilan içeriği taşımaz."""


class KullanimSiniriHatasi(LLMHatasi):
    """Kullanım sınırı doldu; istek sağlayıcıya gönderilmedi."""

    def __init__(self, mesaj: str) -> None:
        super().__init__(mesaj, tur="sinir")


@dataclass(frozen=True, eq=False, repr=False)
class AktarimIzni:
    """Kullanıcının, onayladığı maskeli metnin gösterilen sağlayıcılara gönderilmesine verdiği açık izin.

    İzin tek bir CV onayına bağlıdır ve nesne kimliğiyle karşılaştırılır: aynı bilgilerle verilen
    yeni izin ayrı sayılır. CV içeriği taşımaz; yalnızca metnin özeti ve sağlayıcı adları tutulur.
    """

    onay: GozdenGecirmeOnayi
    onizleme_ozeti: str
    metin_surumu: str
    saglayicilar: tuple[str, ...]


# --- Oturum verisi ---


@dataclass(repr=False)  # repr CV içeriğini loglara taşıyabilir.
class Oturum:
    """Tek kullanıcının akışı. Alanlar yalnızca aşağıdaki metotlarla değiştirilmelidir.

    Bir adım değişince ona dayanan bütün sonuçlar ve onaylar silinir:
    CV önizlemesi → CV onayı → aktarım izni → CV çıkarımı ┐
                                      ilan → gereksinimler ┴→ uyum → öneriler → onaylı paket

    Streamlit yeni etkileşimde eski betiğin bitmesini beklemez; aynı oturumda iki iş parçacığı
    çalışabilir. Bu yüzden sonuçlar üretildikleri girdiyle birlikte kaydedilir ve girdi artık
    güncel değilse reddedilir. Çağıran, girdiyi işlem başlamadan önce değişkene almalıdır.
    """

    onizleme: CVOnizleme | None = None
    cv_onayi: GozdenGecirmeOnayi | None = None
    aktarim_izni: AktarimIzni | None = None
    cikarim: CVCikarimSonucu | None = None
    ilan: Ilan | None = None
    gereksinimler: IlanGereksinimleri | None = None
    uyum: UyumSonucu | None = None
    referans_tarihi: date | None = None
    oneriler: OneriSonucu | None = None
    paket: BasvuruPaketi | None = None
    kullanilan_istek: int = 0
    yukleme_sayisi: int = 0
    # Her analizin HTTP isteklerine ait, içerik taşımayan kayıtlar.
    kullanim_kayitlari: list[tuple[KullanimKaydi, ...]] = field(default_factory=list)
    # Denetim ile yazmayı birleştirir. Kilit altında model çağrısı veya uzun hesaplama yapılmaz.
    _kilit: Any = field(default_factory=RLock, init=False, compare=False)

    def cv_ayarla(self, onizleme: CVOnizleme | None) -> None:
        """Yeni CV'de eski onay ve sonuçları siler; aynı CV yeniden verilirse hiçbir şey değişmez."""
        with self._kilit:
            if onizleme == self.onizleme:
                return
            self.cv_onayini_geri_al()
            self.onizleme = onizleme

    def cv_yukle(self, onizleme: CVOnizleme) -> None:
        """Yeni yüklenen CV'yi yazar; metin öncekiyle aynı olsa bile eski onay ve sonuçlar silinir."""
        with self._kilit:
            self.cv_onayini_geri_al()
            self.onizleme = onizleme
            self.yukleme_sayisi += 1

    def cv_degistir(self, gosterilen_ozet: str, yeni: CVOnizleme | None) -> None:
        """Ekranda gösterilen CV hâlâ güncelse yerine `yeni`yi koyar; None ise CV'yi siler.

        Eski ekrandan gelen gecikmiş işlem, sonradan yüklenen CV'yi silemez veya ezemez.
        """
        with self._kilit:
            if self.onizleme is None or gosterilen_ozet != self.onizleme.ozet:
                raise OturumHatasi("Ekrandaki metin güncel CV'ye ait değil. Lütfen yeniden inceleyin.")
            self.cv_ayarla(yeni)

    def cv_onayla(self, gosterilen_ozet: str) -> None:
        """Onayı, kullanıcının ekranda gördüğü maskeli metnin özetine bağlar."""
        with self._kilit:
            if self.onizleme is None or gosterilen_ozet != self.onizleme.ozet:
                raise OturumHatasi("Onaylanan metin güncel CV'ye ait değil. Lütfen yeniden inceleyin.")
            if self.cv_onayi is not None and self.cv_onayi.onizleme_ozeti == gosterilen_ozet:
                return  # Çift tıklama onay nesnesini değiştirip süren analizi iptal etmemelidir.
            self.cv_onayi = GozdenGecirmeOnayi(onizleme_ozeti=gosterilen_ozet, onaylandi=True)

    def cv_onayini_geri_al(self) -> None:
        """Onayı, ona bağlı aktarım iznini ve bütün sonuçları siler."""
        with self._kilit:
            self.cv_onayi = self.aktarim_izni = self.cikarim = None
            self._uyumu_sil()

    def aktarim_izni_ver(self, gosterilen_ozet: str, metin_surumu: str, saglayicilar: tuple[str, ...]) -> AktarimIzni:
        """Güncel onaya bağlı izin kaydeder; `saglayicilar` kullanıcıya gösterilen listedir.

        Aynı onay için aynı bilgilerle verilen izin yenilenmez: çift tıklama süren analizi iptal etmemelidir.
        """
        saglayicilar = tuple(saglayicilar)
        if not saglayicilar or not set(saglayicilar) <= set(_SAGLAYICI_ADLARI.values()):
            raise OturumHatasi("Sağlayıcı bilgisi geçersiz. Lütfen sayfayı yenileyip yeniden deneyin.")
        with self._kilit:
            onay = self.cv_onayi
            if self.onizleme is None or onay is None:
                raise OturumHatasi("Aktarım izni için önce maskeli CV metnini onaylayın.")
            if gosterilen_ozet != self.onizleme.ozet or gosterilen_ozet != onay.onizleme_ozeti:
                raise OturumHatasi("İzin verilen metin güncel CV'ye ait değil. Lütfen yeniden inceleyin.")
            izin = self.aktarim_izni
            if (
                izin is not None and izin.onay is onay and izin.onizleme_ozeti == gosterilen_ozet
                and izin.metin_surumu == metin_surumu and izin.saglayicilar == saglayicilar
            ):  # fmt: skip
                return izin
            # Yeni izin, öncekiyle yapılmış çıkarımı geçersiz kılar.
            self.cikarim = None
            self._uyumu_sil()
            self.aktarim_izni = AktarimIzni(onay, gosterilen_ozet, metin_surumu, saglayicilar)
            return self.aktarim_izni

    def aktarim_iznini_geri_cek(self, izin: AktarimIzni | None = None) -> None:
        """İzni ve onunla yapılmış analiz sonuçlarını siler; süren analiz bir sonraki denetimde durur.

        `izin` verilirse yalnızca o izin hâlâ güncelse silinir; geç kalan işlem yeni izni silemez.
        """
        with self._kilit:
            if izin is not None and izin is not self.aktarim_izni:
                return
            self.aktarim_izni = self.cikarim = None
            self._uyumu_sil()

    def analiz_girdisi(self) -> tuple[CVOnizleme | None, GozdenGecirmeOnayi | None, int]:
        """Birbirine ait önizleme, onay ve yükleme sırasını tek adımda okur."""
        with self._kilit:
            return self.onizleme, self.cv_onayi, self.yukleme_sayisi

    def aktarim_girdisi(
        self,
    ) -> tuple[CVOnizleme | None, GozdenGecirmeOnayi | None, AktarimIzni | None, int]:
        """Birbirine ait önizleme, onay, aktarım izni ve yükleme sırasını tek adımda okur."""
        with self._kilit:
            return self.onizleme, self.cv_onayi, self.aktarim_izni, self.yukleme_sayisi

    def onay_gecerli(self, onay: GozdenGecirmeOnayi | None, yukleme: int) -> bool:
        """Analizin başladığı onay ve yükleme hâlâ güncel mi? Aynı metnin yeni onayı ayrı sayılır."""
        with self._kilit:
            return onay is not None and onay is self.cv_onayi and yukleme == self.yukleme_sayisi

    def izin_gecerli(self, izin: AktarimIzni | None, onay: GozdenGecirmeOnayi | None, yukleme: int) -> bool:
        """Analizin başladığı izin, onay ve yükleme hâlâ güncel mi? Her HTTP isteğinden önce sorulur."""
        with self._kilit:
            return (
                izin is not None and izin is self.aktarim_izni and izin.onay is onay
                and self.onay_gecerli(onay, yukleme)
            )  # fmt: skip

    def cikarim_kaydet(
        self,
        cikarim: CVCikarimSonucu,
        onizleme_ozeti: str,
        *,
        onay: GozdenGecirmeOnayi | None = None,
        izin: AktarimIzni | None,
    ) -> None:
        """`onizleme_ozeti`, çıkarımın yapıldığı maskeli metnin özetidir.

        `onay` ve `izin`, analizin başladığı nesnelerdir. Aynı metin yeniden onaylanınca özet değişmez;
        eski analizin sonucu nesne kimliğiyle ayırt edilir. `izin` zorunludur: sonuç yalnızca güncel
        onaya ve metne ait, geri çekilmemiş aktarım iznine kaydedilir; çağıranın denetimine güvenilmez.
        """
        with self._kilit:
            if self.cv_onayi is None:
                raise OturumHatasi("Önce maskeli CV metnini onaylayın.")
            if onizleme_ozeti != self.cv_onayi.onizleme_ozeti or (onay is not None and onay is not self.cv_onayi):
                raise OturumHatasi("Analiz önceki CV'ye ait olduğu için kaydedilmedi.")
            if (
                izin is None or izin is not self.aktarim_izni or izin.onay is not self.cv_onayi
                or self.onizleme is None or izin.onizleme_ozeti != self.onizleme.ozet
                or izin.onizleme_ozeti != onizleme_ozeti
            ):  # fmt: skip
                raise OturumHatasi("Aktarım izni değiştiği için analiz kaydedilmedi.")
            self._uyumu_sil()
            self.cikarim = cikarim

    def ilan_ayarla(self, ilan: Ilan | None) -> None:
        """Yeni ilanda gereksinimleri ve sonuçları siler; CV, onayı ve çıkarımı korunur."""
        with self._kilit:
            if ilan == self.ilan:
                return
            self._uyumu_sil()
            self.gereksinimler = None
            self.ilan = ilan

    def gereksinimleri_kaydet(self, gereksinimler: IlanGereksinimleri) -> None:
        with self._kilit:
            self._ilan_denetle(gereksinimler.ilan_id)
            self._uyumu_sil()
            self.gereksinimler = gereksinimler

    def uyum_kaydet(
        self,
        uyum: UyumSonucu,
        referans_tarihi: date,
        *,
        onizleme_ozeti: str,
        cikarim: CVCikarimSonucu,
        gereksinimler: IlanGereksinimleri,
    ) -> None:
        """Skoru, hesaplandığı CV metni ve nesneler hâlâ güncelse kaydeder.

        `onizleme_ozeti`, skor hesabına verilen maskeli metnin özetidir.
        Sonraki adımlar aynı sonucu doğrulayabilsin diye hesaplama tarihi de saklanır.
        """
        with self._kilit:
            if self.cikarim is None or self.gereksinimler is None:
                raise OturumHatasi("Önce CV ve ilan analizini tamamlayın.")
            self._ilan_denetle(uyum.ilan_id)
            if self.cv_onayi is None or onizleme_ozeti != self.cv_onayi.onizleme_ozeti:
                raise OturumHatasi("Skor önceki CV metnine ait olduğu için kaydedilmedi.")
            if cikarim is not self.cikarim or gereksinimler is not self.gereksinimler:
                raise OturumHatasi("Skor önceki CV veya ilan analizine ait olduğu için kaydedilmedi.")
            self._uyumu_sil()
            self.uyum, self.referans_tarihi = uyum, referans_tarihi

    def onerileri_kaydet(self, oneriler: OneriSonucu, *, uyum: UyumSonucu) -> None:
        """Önerileri, üretildikleri `uyum` nesnesi hâlâ oturumdaysa kaydeder.

        Öneriler veya kararları değişince eski paket onayı geçersiz olur.
        """
        with self._kilit:
            if self.uyum is None:
                raise OturumHatasi("Önce uyum skorunu hesaplayın.")
            self._ilan_denetle(oneriler.ilan_id)
            # Eşit görünen iki skor farklı CV'lerden gelebilir; bu yüzden nesne kimliği aranır.
            if uyum is not self.uyum:
                raise OturumHatasi("Öneriler önceki skora ait olduğu için kaydedilmedi.")
            if oneriler != self.oneriler:
                self.paket = None
                self.oneriler = oneriler

    def oneri_karari_kaydet(self, yeni: OneriSonucu, *, onceki: OneriSonucu) -> bool:
        """Kararı yalnızca `onceki` hâlâ oturumdaki öneri sonucuysa yazar; değilse False döner.

        Aynı anda çalışan iki betikten biri diğerinin kararını ezemez. Karar değişince eski paket silinir.
        """
        with self._kilit:
            if self.uyum is None or onceki is not self.oneriler:
                return False
            self.onerileri_kaydet(yeni, uyum=self.uyum)
            return True

    def paket_kaydet(self, paket: BasvuruPaketi, *, ayarlar: PaketAyarlari | None = None) -> None:
        """Paketi güncel girdilerden yeniden doğrular; `ayarlar` paketi oluşturanla aynı olmalıdır."""
        girdiler = self._paket_girdileri()
        if any(girdi is None for girdi in girdiler):
            raise OturumHatasi("Önce önerileri inceleyin.")
        cikarim, *digerleri, referans_tarihi = girdiler
        try:
            # Yeniden hesaplama kilit dışında yapılır; diğer işlemler beklemez.
            basvuru_paketi_dogrula(
                paket, cikarim.cv, *digerleri, referans_tarihi=referans_tarihi, ayarlar=ayarlar
            )
            gecerli = True
        except ValueError:
            gecerli = False
        with self._kilit:
            # Doğrulama sürerken girdilerden biri değiştiyse sonuç artık geçerli değildir.
            guncel = all(a is b for a, b in zip(girdiler, self._paket_girdileri(), strict=True))
            if not gecerli or not guncel:
                raise OturumHatasi("Paket güncel CV, ilan ve kararlarla uyuşmuyor. Lütfen yeniden oluşturun.")
            self.paket = paket

    def istek_hakki_al(self, sinirlar: "KullanimSinirlari", sayac: "GunlukSayac") -> None:
        """Oturum ve günlük hakkı tek adımda denetleyip düşer; hak yoksa KullanimSiniriHatasi verir.

        Kilit sırası her zaman oturum → sayaçtır; sayaç oturum kilidini hiç almaz.
        """
        with self._kilit:
            if self.kullanilan_istek >= sinirlar.oturum:
                raise KullanimSiniriHatasi("Bu oturumdaki yapay zekâ kullanım sınırına ulaştınız.")
            if not sayac.hak_al(sinirlar.gunluk):
                raise KullanimSiniriHatasi(_GUNLUK_SINIR_MESAJI)
            self.kullanilan_istek += 1

    def verileri_temizle(self) -> None:
        """Bütün kullanıcı verisini siler; kullanım sayacı sınır aşılamasın diye korunur."""
        with self._kilit:
            self.cv_ayarla(None)
            self.ilan_ayarla(None)
            # Liste boşaltılmaz, değiştirilir: geç biten işlem yalnızca bırakılmış eski listeye yazar.
            self.kullanim_kayitlari = []

    def _paket_girdileri(self) -> tuple[Any, ...]:
        with self._kilit:
            return (
                self.cikarim, self.onizleme, self.ilan, self.gereksinimler,
                self.uyum, self.oneriler, self.referans_tarihi,
            )  # fmt: skip

    def _uyumu_sil(self) -> None:
        self.uyum = self.referans_tarihi = self.oneriler = self.paket = None

    def _ilan_denetle(self, ilan_id: str) -> None:
        if self.ilan is None or ilan_id != self.ilan.id:
            raise OturumHatasi("Sonuç seçili ilana ait değil.")


def oturum_al() -> Oturum:
    """Bu tarayıcı oturumuna ait veriyi döndürür; yoksa boş oluşturur."""
    if _OTURUM_ANAHTARI not in st.session_state:
        st.session_state[_OTURUM_ANAHTARI] = Oturum()
    return st.session_state[_OTURUM_ANAHTARI]


# --- Kullanım sınırları ---


@dataclass(frozen=True)
class KullanimSinirlari:
    oturum: int = VARSAYILAN_OTURUM_SINIRI
    gunluk: int = VARSAYILAN_GUNLUK_SINIR


def sinirlari_yukle(ortam: Mapping[str, str] | None = None) -> KullanimSinirlari:
    """`OTURUM_ISTEK_SINIRI` ve `GUNLUK_ISTEK_SINIRI` değişkenlerini okur."""
    if ortam is None:
        from dotenv import load_dotenv

        load_dotenv(override=False)
        ortam = os.environ

    def oku(ad: str, varsayilan: int) -> int:
        deger = (ortam.get(ad) or "").strip()
        if not deger:
            return varsayilan
        if not re.fullmatch(r"[1-9][0-9]{0,5}", deger):
            raise LLMYapilandirmaHatasi(f"{ad} 1 ile 999999 arasında bir tam sayı olmalıdır.")
        return int(deger)

    return KullanimSinirlari(
        oturum=oku("OTURUM_ISTEK_SINIRI", VARSAYILAN_OTURUM_SINIRI),
        gunluk=oku("GUNLUK_ISTEK_SINIRI", VARSAYILAN_GUNLUK_SINIR),
    )


class GunlukSayac:
    """Bütün oturumların günlük istek sayısı; kullanıcıya ait hiçbir bilgi tutmaz."""

    def __init__(self, bugun: Callable[[], date] = lambda: datetime.now(UTC).date()) -> None:
        self._bugun = bugun
        self._kilit = Lock()
        self._gun = bugun()
        self._adet = 0

    def hak_al(self, sinir: int) -> bool:
        with self._kilit:
            gun = self._bugun()
            if gun != self._gun:
                self._gun, self._adet = gun, 0
            if self._adet >= sinir:
                return False
            self._adet += 1
            return True


# Önbellekte tutulmaz: Streamlit'in önbellek temizleme isteğini her ziyaretçi gönderebilir.
_LLM_SAYACI = GunlukSayac()
_EMBEDDING_SAYACI = GunlukSayac()


class _Islem:
    """Tek model işleminin izni, HTTP sınırları ve kayıtları.

    İstemci iş parçacıkları arasında paylaşılabilir; bu durum o yüzden istemcide değil burada tutulur.
    """

    def __init__(
        self,
        oturum: Oturum,
        sinirlar: KullanimSinirlari,
        sayac: GunlukSayac,
        izin: Callable[[], bool] | None,
    ) -> None:
        self._sinirlar, self._sayac, self._izin = sinirlar, sayac, izin
        self._kilit = Lock()
        self._toplam = self._saglayicida = 0
        self._kayitlar: list[KullanimKaydi] = []
        self._hedef = oturum.kullanim_kayitlari
        self.denetim = IstekDenetimi(once=self.istekten_once, gecerli=self.izinli, kaydet=self._kayitlar.append)

    def izinli(self) -> bool:
        return self._izin is None or self._izin()

    def izni_denetle(self) -> None:
        if not self.izinli():
            raise IslemIptalHatasi

    def istekten_once(self) -> None:
        """Her HTTP isteğinden hemen önce çalışır; hata verirse istek gönderilmez."""
        self.izni_denetle()
        with self._kilit:
            if self._toplam >= AZAMI_ANALIZ_ISTEGI or self._saglayicida >= AZAMI_SAGLAYICI_ISTEGI:
                raise KullanimSiniriHatasi("Bu analiz için izin verilen istek sayısına ulaşıldı.")
            # İlk isteğin günlük hakkı, oturum hakkıyla birlikte işlem başında alınmıştır.
            if self._toplam and not self._sayac.hak_al(self._sinirlar.gunluk):
                raise KullanimSiniriHatasi(_GUNLUK_SINIR_MESAJI)
            self._toplam += 1
            self._saglayicida += 1

    def yedege_gec(self) -> None:
        self.izni_denetle()
        with self._kilit:
            self._saglayicida = 0  # Toplam sınır korunur.

    def yeniden_denenebilir(self) -> bool:
        with self._kilit:
            return self._toplam < AZAMI_ANALIZ_ISTEGI

    def bekle_ve_yeniden_dene(self, sure: float) -> None:
        """Beklerken izni denetler; toplam istek sınırı korunur."""
        son = time.monotonic() + sure
        while (kalan := son - time.monotonic()) > 0:
            self.izni_denetle()
            time.sleep(min(kalan, 0.2))
        self.izni_denetle()
        with self._kilit:
            self._saglayicida = 0

    def bitir(self) -> None:
        for kayit in self._kayitlar:
            _kullanim_logu.info("%s", kayit.log_satiri())
        if self._kayitlar:
            self._hedef.append(tuple(self._kayitlar))


class SinirliIstemci(LLMIstemcisi):
    """Kullanım sınırlarını uygular ve geçici erişim hatasında yedek sağlayıcıya bir kez geçer.

    Yedek tanımlı değilse sunucu hatasında (5xx) aynı sağlayıcıyı kısa beklemelerle yeniden dener.

    Devralınan `embed` bu sınıfta denetlenmez; ilan aramasının embedding istekleri `ilan_indeksi`
    içinde ayrı günlük sayaçla sınırlanır. Başarısız işlem de sağlayıcı kotasını harcayabildiğinden
    hak geri verilmez.
    """

    def __init__(
        self,
        ayarlar: LLMAyarlari,
        oturum: Oturum,
        sinirlar: KullanimSinirlari,
        sayac: GunlukSayac,
        sdk_istemcisi: Any = None,
        yedek: LLMAyarlari | None = None,
    ) -> None:
        super().__init__(ayarlar, sdk_istemcisi)
        self._oturum, self._sinirlar, self._sayac = oturum, sinirlar, sayac
        self._izin: Callable[[], bool] | None = None
        self.yedek = LLMIstemcisi(yedek) if yedek is not None else None

    @property
    def saglayici_adlari(self) -> tuple[str, ...]:
        """Verinin gidebileceği sağlayıcılar; analiz başlamadan önce kullanıcıya gösterilmelidir."""
        istemciler = (self, self.yedek) if self.yedek is not None else (self,)
        return tuple(_SAGLAYICI_ADLARI[i.ayarlar.saglayici] for i in istemciler)

    def izinle(self, izin: Callable[[], bool]) -> "SinirliIstemci":
        """Yalnızca `izin()` True kaldıkça istek gönderen kopya. CV verisi gönderen her işlem kullanmalıdır."""
        kopya = copy.copy(self)
        kopya._izin = izin
        return kopya

    def yapilandirilmis_yanit(self, *args: Any, **kwargs: Any) -> Any:
        islem = _Islem(self._oturum, self._sinirlar, self._sayac, self._izin)
        islem.izni_denetle()
        self._oturum.istek_hakki_al(self._sinirlar, self._sayac)
        kwargs["denetim"] = islem.denetim
        try:
            try:
                return self._birincile_gonder(islem, args, kwargs)
            except LLMHatasi as hata:
                birincil_hata = hata
            if self.yedek is None or birincil_hata.tur not in GECICI_HATALAR:
                raise birincil_hata
            islem.yedege_gec()
            return self.yedek.yapilandirilmis_yanit(*args, **kwargs)
        finally:
            islem.bitir()

    def _birincile_gonder(self, islem: _Islem, args: tuple, kwargs: dict[str, Any]) -> Any:
        bitis = time.monotonic() + self.ayarlar.toplam_sure
        istemci = self
        for bekleme in (*SUNUCU_HATASI_BEKLEMELERI, None):
            try:
                return LLMIstemcisi.yapilandirilmis_yanit(istemci, *args, **kwargs)
            except LLMHatasi as hata:
                if self.yedek is not None or hata.tur != "sunucu" or bekleme is None:
                    raise
                if not islem.yeniden_denenebilir() or time.monotonic() + bekleme >= bitis:
                    raise
            islem.bekle_ve_yeniden_dene(bekleme)
            # Bütün denemeler aynı toplam süreyi paylaşır.
            kalan = max(bitis - time.monotonic(), 0.1)
            istemci = copy.copy(self)
            istemci.ayarlar = self.ayarlar.model_copy(
                update={"toplam_sure": kalan, "zaman_asimi": min(self.ayarlar.zaman_asimi, kalan)}
            )
        raise AssertionError("Buraya ulaşılmaz.")


def _sinirla(ayarlar: LLMAyarlari, sure_siniri: float) -> LLMAyarlari:
    # Tanımlanmayan süre için modül varsayılanı değil, uygulamanın sınırı geçerlidir.
    toplam = min(ayarlar.toplam_sure, sure_siniri) if "toplam_sure" in ayarlar.model_fields_set else sure_siniri
    # Yanıt tek parça geldiği için ağ beklemesi ayrıca ayarlanmadıysa bütün süre kullanılabilir.
    adim = ayarlar.zaman_asimi if "zaman_asimi" in ayarlar.model_fields_set else toplam
    return ayarlar.model_copy(
        update={
            "toplam_sure": toplam,
            "zaman_asimi": min(adim, toplam),
            "max_tokens": min(ayarlar.max_tokens or CIKTI_TOKEN_SINIRI, CIKTI_TOKEN_SINIRI),
        }
    )


def saglayici_adlarini_oku(ortam: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """Verinin gidebileceği sağlayıcıların adları; `istemci_olustur` ile aynı ayarlardan okunur.

    İstemci oluşturmaz ve ağ bağlantısı açmaz. Ayar eksik veya geçersizse LLMYapilandirmaHatasi verir;
    ad, doğrulanmamış bir ayardan tahmin edilmez.
    """
    birincil = ayarlari_yukle("LLM", ortam)
    yedek = yedek_ayarlari_yukle(birincil, ortam)
    return tuple(_SAGLAYICI_ADLARI[a.saglayici] for a in (birincil, yedek) if a is not None)


def istemci_olustur(oturum: Oturum) -> SinirliIstemci:
    """Ekranların kullanacağı tek LLM istemcisi. Eksik ayarda LLMYapilandirmaHatasi verir."""
    birincil = ayarlari_yukle("LLM")
    yedek = yedek_ayarlari_yukle(birincil)
    return SinirliIstemci(
        _sinirla(birincil, BIRINCIL_SURE_SINIRI),
        oturum,
        sinirlari_yukle(),
        _LLM_SAYACI,
        yedek=_sinirla(yedek, YEDEK_SURE_SINIRI) if yedek is not None else None,
    )


# --- Paylaşılan sentetik ilan verisi ---


@st.cache_resource(show_spinner=False)
def sentetik_ilanlar() -> tuple[Ilan, ...]:
    return tuple(ilanlari_yukle())


@st.cache_resource(ttl=_INDEKS_OMRU_SN, show_spinner=False)
def ilan_indeksi() -> IlanIndeksi:
    """Yalnızca sentetik ilanların indeksi; manuel ilanlar kullanıcıya aittir ve buraya girmez.

    Embedding ayarı yoksa, servis hata verirse veya günlük sınır dolarsa yerel arama kullanılır.
    """
    try:
        istemci = LLMIstemcisi(ayarlari_yukle("EMBEDDING"))
        sinir = sinirlari_yukle().gunluk
    except LLMYapilandirmaHatasi:
        return IlanIndeksi(list(sentetik_ilanlar()))

    def embed(metinler: list[str]) -> list[list[float]]:
        if not _EMBEDDING_SAYACI.hak_al(sinir):
            raise KullanimSiniriHatasi("Günlük embedding sınırı doldu.")
        return istemci.embed(metinler)

    return IlanIndeksi(list(sentetik_ilanlar()), embedder=embed)
