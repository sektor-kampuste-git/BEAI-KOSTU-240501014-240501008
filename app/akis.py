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

from app.oturum import Oturum, OturumHatasi
from core.cv_analiz import CVCikarimSonucu, CVGuvenlikHatasi, cv_bilgilerini_cikar
from core.llm import LLMHatasi, LLMIstemcisi

_TAKIP_ANAHTARI = "beai_analiz_takibi"
_GENEL_HATA = "Analiz tamamlanamadı. Lütfen yeniden deneyin."

AnalizDurumu = Literal["cv_yok", "onay_bekliyor", "hazir", "suruyor", "tamamlandi", "hata"]


class AnalizSuruyorHatasi(OturumHatasi):
    """Aynı CV'nin analizi zaten sürüyor; modele ikinci istek gönderilmedi."""


@dataclass(repr=False)
class AnalizTakibi:
    """Tek oturumun süren analizleri ve hataları; CV içeriği değil yalnızca özeti tutulur."""

    _surenler: set[str] = field(default_factory=set)
    _hatalar: dict[str, str] = field(default_factory=dict)  # önizleme özeti → güvenli mesaj
    _kilit: Any = field(default_factory=Lock)

    def oku(self, ozet: str) -> tuple[bool, str | None]:
        """Bu CV'nin analizi sürüyor mu ve son denemesi hangi mesajla başarısız oldu?"""
        with self._kilit:
            return ozet in self._surenler, self._hatalar.get(ozet)

    @contextmanager
    def calistir(self, ozet: str) -> Iterator[None]:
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
                    self._hatalar[ozet] = mesaj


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


def cv_analiz_et(oturum: Oturum, istemci: LLMIstemcisi, takip: AnalizTakibi) -> None:
    """Onaylı CV'yi analiz edip sonucu oturuma kaydeder; CV zaten analiz edildiyse istek göndermez.

    Analiz sürerken CV veya onayı değişirse sonuç kaydedilmez ve OturumHatasi verir.
    İçeride Streamlit çağrısı yapılmaz: yarıda kalan betik ilk Streamlit çağrısında durdurulur ve
    tamamlanan analizin sonucu kaybolurdu.
    """
    onizleme, onay = oturum.onizleme, oturum.cv_onayi
    if onizleme is None or onay is None or onay.onizleme_ozeti != onizleme.ozet:
        raise OturumHatasi("Önce maskeli CV metnini onaylayın.")
    with takip.calistir(onizleme.ozet):
        # Denetim burada yapılır: önceki analiz, sonucunu kaydetmeden takipten çıkmaz.
        if oturum.cikarim is not None:
            return
        cikarim = cv_bilgilerini_cikar(onizleme, istemci, onay)
        oturum.cikarim_kaydet(cikarim, onizleme.ozet)


def analiz_gorunumu(oturum: Oturum, takip: AnalizTakibi) -> AnalizGorunumu:
    """Güncel CV'nin analiz durumunu verir; başka CV'nin sonucu veya hatası gösterilmez."""
    while True:
        onizleme, onay = oturum.onizleme, oturum.cv_onayi
        # Takip sonuçtan önce okunur; arada biten analiz "hazir" gibi görünmez.
        suruyor, hata = takip.oku(onizleme.ozet) if onizleme is not None else (False, None)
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
