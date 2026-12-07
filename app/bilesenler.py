"""Sayfaların ortak görsel parçaları.

`st.html` verilen metni HTML olarak işler. Bu yüzden her işlev aldığı metni kaçışlar; CV veya
ilandan gelen metin de güvenle gösterilebilir. Dönen değer `Html` türündedir ve yeniden kaçışlanmaz.
"""

from collections.abc import Iterable
from html import escape
from typing import Literal, NewType

import streamlit as st

Html = NewType("Html", str)

Ikon = Literal["belge", "bilgi", "canta", "grafik", "hedef", "islem", "kalkan", "onay", "yukle"]

# Streamlit ile yerel gelen Material Symbols adları. `st.html` satır içi SVG'yi siler.
IKONLAR: dict[Ikon, str] = {
    "belge": "description",
    "bilgi": "info",
    "canta": "work",
    "grafik": "bar_chart",
    "hedef": "target",
    "islem": "data_usage",
    "kalkan": "verified_user",
    "onay": "check",
    "yukle": "upload_file",
}


def ikon(ad: Ikon) -> Html:
    """Süs amaçlıdır; ekran okuyucu atlar. Anlam her zaman yanındaki metinde olmalıdır."""
    return Html(f'<span class="beai-ikon" aria-hidden="true">{IKONLAR[ad]}</span>')


def durum_etiketi(metin: str, tur: Literal["notr", "vurgu"] = "notr") -> Html:
    return Html(f'<span class="beai-etiket beai-etiket-{tur}">{escape(metin)}</span>')


def kart(
    baslik: str, metin: str, *, simge: Ikon, maddeler: Iterable[str] = (), etiket: Html | None = None
) -> Html:
    ogeler = "".join(f"<li>{escape(madde)}</li>" for madde in maddeler)
    return Html(
        f'<article class="beai-kart">{ikon(simge)}<h2>{escape(baslik)}</h2><p>{escape(metin)}</p>'
        f"{f'<ul>{ogeler}</ul>' if ogeler else ''}{etiket or ''}</article>"
    )


def kart_izgarasi(kartlar: Iterable[Html]) -> Html:
    return Html(f'<div class="beai-izgara">{"".join(kartlar)}</div>')


def bos_durum(baslik: str, metin: str, *, simge: Ikon) -> Html:
    """Gösterilecek gerçek veri yokken kullanılır; örnek veri gösterilmez."""
    return Html(f'<div class="beai-bos">{ikon(simge)}<h2>{escape(baslik)}</h2><p>{escape(metin)}</p></div>')


def bilgi_kutusu(metin: str) -> Html:
    return Html(f'<div class="beai-bilgi">{ikon("bilgi")}<p>{escape(metin)}</p></div>')


def tanim_paneli(baslik: str, tanimlar: Iterable[tuple[str, str]]) -> Html:
    ogeler = "".join(f"<div><dt>{escape(ad)}</dt><dd>{escape(aciklama)}</dd></div>" for ad, aciklama in tanimlar)
    return Html(f'<section class="beai-tanim"><h2>{escape(baslik)}</h2><dl>{ogeler}</dl></section>')


def akis_paneli(baslik: str, adimlar: Iterable[str]) -> Html:
    """Sırası önemli olan adımları lacivert panelde gösterir."""
    ogeler = "".join(f"<li><b>{sira}</b><span>{escape(adim)}</span></li>" for sira, adim in enumerate(adimlar, start=1))
    return Html(f'<section class="beai-akis"><h2>{escape(baslik)}</h2><ol>{ogeler}</ol></section>')


def satir(baslik: str, metin: str, *, simge: Ikon, etiket: Html | None = None) -> Html:
    return Html(
        f'<li>{ikon(simge)}<div><h2>{escape(baslik)}</h2><p>{escape(metin)}</p></div>{etiket or ""}</li>'
    )


def satir_listesi(satirlar: Iterable[Html]) -> Html:
    return Html(f'<ul class="beai-satirlar">{"".join(satirlar)}</ul>')


def iki_sutun(sol: Html, sag: Html) -> Html:
    return Html(f'<div class="beai-iki"><div>{sol}</div><div>{sag}</div></div>')


def simgeli_baslik(baslik: str, *, simge: Ikon) -> Html:
    return Html(f'<div class="beai-simgeli">{ikon(simge)}<h2>{escape(baslik)}</h2></div>')


def onay_listesi(maddeler: Iterable[str]) -> Html:
    ogeler = "".join(f"<li>{ikon('onay')}<span>{escape(madde)}</span></li>" for madde in maddeler)
    return Html(f'<ul class="beai-onay">{ogeler}</ul>')


def adim_listesi(baslik: str, adimlar: Iterable[tuple[str, str]]) -> Html:
    ogeler = "".join(
        f"<li><b>{sira}</b><strong>{escape(ad)}</strong><p>{escape(aciklama)}</p></li>"
        for sira, (ad, aciklama) in enumerate(adimlar, start=1)
    )
    return Html(f'<section class="beai-adimlar"><h2>{escape(baslik)}</h2><ol>{ogeler}</ol></section>')


def alt_bilgi(metin: str) -> Html:
    return Html(f'<footer class="beai-alt">{escape(metin)}</footer>')


def sayfa_basligi(baslik: str, aciklama: str) -> None:
    st.title(baslik, anchor=False)
    st.html(f'<p class="beai-sayfa-aciklama">{escape(aciklama)}</p>')
