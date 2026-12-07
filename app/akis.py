"""Ekranlardan bağımsız CV analiz akışı.

Streamlit yeni bir etkileşimde eski betiğin bitmesini beklemez; model yanıtı beklenirken kullanıcı
CV'yi değiştirebilir veya düğmeye yeniden basabilir. Bu yüzden:

- `cv_analiz_et` girdileri baştan alır, sonucu aynı girdinin özetiyle kaydeder ve sonuç döndürmez.
- Ekranlar sonucu yalnızca `analiz_gorunumu` ile, oturumdaki güncel CV için okur.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Literal

import streamlit as st

from app.oturum import Oturum, OturumHatasi, SinirliIstemci, oturum_al
from app.yukleme import yukleme_takibi_al
from core.cv_analiz import CVCikarimSonucu, CVGuvenlikHatasi, GozdenGecirmeOnayi, cv_bilgilerini_cikar
from core.llm import IslemIptalHatasi, LLMHatasi

_TAKIP_ANAHTARI = "beai_analiz_takibi"
_GENEL_HATA = "Analiz tamamlanamadı. Lütfen yeniden deneyin."

AnalizDurumu = Literal["cv_yok", "onay_bekliyor", "hazir", "suruyor", "tamamlandi", "hata"]


class AnalizSuruyorHatasi(OturumHatasi):
    """Aynı CV'nin analizi zaten sürüyor; modele ikinci istek gönderilmedi."""


@dataclass(repr=False)
class AnalizTakibi:
    """Tek oturumun süren analizleri ve hataları; CV içeriği değil yalnızca özeti tutulur."""

    _surenler: set[str] = field(default_factory=set)
    # önizleme özeti → (analizin başladığı onay, güvenli mesaj)
    _hatalar: dict[str, tuple[GozdenGecirmeOnayi | None, str]] = field(default_factory=dict)
    _kilit: Any = field(default_factory=Lock)

    def oku(self, ozet: str, onay: GozdenGecirmeOnayi | None) -> tuple[bool, str | None]:
        """Bu CV'nin analizi sürüyor mu ve bu onayla yapılan son deneme hangi mesajla başarısız oldu?"""
        with self._kilit:
            hata_onayi, mesaj = self._hatalar.get(ozet, (None, None))
            return ozet in self._surenler, mesaj if hata_onayi is onay else None

    @contextmanager
    def calistir(self, ozet: str, onay: GozdenGecirmeOnayi | None = None) -> Iterator[None]:
        """Aynı CV için tek analize izin verir. Kilit, analiz boyunca tutulmaz."""
        with self._kilit:
            if ozet in self._surenler:
                raise AnalizSuruyorHatasi("Bu CV'nin analizi sürüyor. Lütfen bekleyin.")
            self._surenler.add(ozet)
            self._hatalar.pop(ozet, None)
        mesaj = None
        try:
            yield
        except OturumHatasi:
            raise  # Sonuç eski girdiye aittir; güncel CV için hata sayılmaz.
        except (LLMHatasi, CVGuvenlikHatasi) as hata:
            mesaj = str(hata)  # Bu türlerin mesajları CV içeriği taşımaz.
            raise
        except Exception:
            mesaj = _GENEL_HATA
            raise
        finally:
            with self._kilit:
                self._surenler.discard(ozet)
                if mesaj is not None:
                    self._hatalar[ozet] = (onay, mesaj)


@dataclass(frozen=True, repr=False)  # repr CV içeriğini loglara taşıyabilir.
class AnalizGorunumu:
    """Güncel CV için ekranda gösterilebilecek durum."""

    durum: AnalizDurumu
    cikarim: CVCikarimSonucu | None = None
    hata: str | None = None


def analiz_takibi_al() -> AnalizTakibi:
    """Bu tarayıcı oturumunun takibini döndürür; analiz başlamadan önce alınmalıdır."""
    if _TAKIP_ANAHTARI not in st.session_state:
        st.session_state[_TAKIP_ANAHTARI] = AnalizTakibi()
    return st.session_state[_TAKIP_ANAHTARI]


def oturum_verilerini_sil() -> None:
    """Bu tarayıcı oturumundaki bütün kullanıcı verisini siler; yalnızca kullanım sayacı kalır.

    Süren işlemler `Oturum` ve yükleme takibine başvurur. Bu ikisi korunup içleri boşaltılır; böylece
    geç biten işlem silinmiş durumu görür ve veri yazamaz. Diğer bütün anahtarlar kaldırılır: analiz
    takibi ve inceleme kutusunun anahtarı CV özetini, giriş alanı yazılan ifadeyi taşır.
    """
    oturum, yukleme = oturum_al(), yukleme_takibi_al()
    yukleme.iptal_et()
    oturum.verileri_temizle()
    for anahtar in list(st.session_state):
        if st.session_state[anahtar] is not oturum and st.session_state[anahtar] is not yukleme:
            del st.session_state[anahtar]


def cv_analiz_et(oturum: Oturum, istemci: SinirliIstemci, takip: AnalizTakibi) -> None:
    """Onaylı CV'yi analiz edip sonucu oturuma kaydeder; CV zaten analiz edildiyse istek göndermez.

    Analiz sürerken CV veya onayı değişirse süren bağlantı kapatılır, düzeltme ve yedek dahil yeni
    istek gönderilmez, sonuç kaydedilmez ve OturumHatasi verir.
    İçeride Streamlit çağrısı yapılmaz: yarıda kalan betik ilk Streamlit çağrısında durdurulur ve
    tamamlanan analizin sonucu kaybolurdu.
    """
    onizleme, onay, yukleme = oturum.analiz_girdisi()
    if onizleme is None or onay is None or onay.onizleme_ozeti != onizleme.ozet:
        raise OturumHatasi("Önce maskeli CV metnini onaylayın.")
    with takip.calistir(onizleme.ozet, onay):
        # Denetim burada yapılır: önceki analiz, sonucunu kaydetmeden takipten çıkmaz.
        if oturum.cikarim is not None:
            return
        try:
            cikarim = cv_bilgilerini_cikar(
                onizleme, istemci.izinle(lambda: oturum.onay_gecerli(onay, yukleme)), onay
            )
        except IslemIptalHatasi:
            cikarim = None
        if cikarim is None:
            raise OturumHatasi("CV veya onayı değiştiği için analiz durduruldu.")
        oturum.cikarim_kaydet(cikarim, onizleme.ozet, onay=onay)


def analiz_gorunumu(oturum: Oturum, takip: AnalizTakibi) -> AnalizGorunumu:
    """Güncel CV'nin analiz durumunu verir; başka CV'nin sonucu veya hatası gösterilmez."""
    while True:
        onizleme, onay = oturum.onizleme, oturum.cv_onayi
        # Takip sonuçtan önce okunur; arada biten analiz "hazir" gibi görünmez.
        suruyor, hata = takip.oku(onizleme.ozet, onay) if onizleme is not None else (False, None)
        cikarim = oturum.cikarim
        if onizleme is oturum.onizleme and onay is oturum.cv_onayi:
            break  # Okuma sırasında CV ve onayı değişmedi; değerler birbirine aittir.

    if onizleme is None:
        return AnalizGorunumu("cv_yok")
    if onay is None:
        return AnalizGorunumu("onay_bekliyor")
    if cikarim is not None:
        return AnalizGorunumu("tamamlandi", cikarim=cikarim)
    if suruyor:
        return AnalizGorunumu("suruyor")
    if hata is not None:
        return AnalizGorunumu("hata", hata=hata)
    return AnalizGorunumu("hazir")
