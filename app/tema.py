"""BEAI görsel kimliği: renkler, CSS ve üst navigasyon.

CSS, Streamlit'in iç HTML yapısına (`data-testid`) dayanır; bu yüzden Streamlit sürümü sabittir.
Sürüm yükseltilirken navigasyon ve yükleme alanı tarayıcıda yeniden kontrol edilmelidir.
"""

import math
from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

import streamlit as st

LACIVERT = "#0b1730"
ACIK_LACIVERT = "#16264d"
MOR = "#7667e8"  # Çizgi, ikon ve yüzey tonu; küçük metin için kontrastı yetmez.
KOYU_MOR = "#5b4bd1"  # Buton zemini ve açık zeminde metin.
ACIK_MOR = "#a79cf5"  # Lacivert zeminde metin.
CAMGOBEGI = "#56b8d6"  # Yalnızca lacivert zeminde.
KOYU_CAMGOBEGI = "#1f7a96"  # Açık zeminde ikon ve küçük vurgu.
ZEMIN = "#f6f7fb"
BEYAZ = "#ffffff"
GRI_LACIVERT = "#5b6478"
HATA = "#b3261e"  # Yalnızca hata simgesi, çizgisi ve metni.


def _dalga(cizgi: int = 18, adim: int = 36) -> str:
    """Karşılama alanındaki ışık dalgalarını, dış dosya gerektirmeyen CSS görseli olarak üretir."""
    yollar = []
    for sira in range(cizgi):
        oran = sira / (cizgi - 1)
        noktalar = []
        for i in range(adim + 1):
            x = i / adim
            genlik = 96 * math.sin(math.pi * (0.15 + 0.85 * x)) * (1 - 1.5 * oran)
            y = 170 + genlik * math.sin(2 * math.pi * (1.15 * x + 0.16 * oran)) + 34 * (oran - 0.5)
            noktalar.append(f"{1000 * x:.0f},{y:.0f}")
        yollar.append(f"<polyline points='{' '.join(noktalar)}' opacity='{0.75 - 0.5 * oran:.2f}'/>")
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1000 340' preserveAspectRatio='none'>"
        "<linearGradient id='g' gradientUnits='userSpaceOnUse' x1='0' x2='1000'>"
        f"<stop stop-color='{MOR}'/><stop offset='1' stop-color='{CAMGOBEGI}'/></linearGradient>"
        f"<g fill='none' stroke='url(#g)' stroke-width='1.2' stroke-linejoin='round'>{''.join(yollar)}</g></svg>"
    )
    # `<` kodlanmazsa `st.html` bütün stil etiketini siler.
    return f'url("data:image/svg+xml,{quote(svg)}")'


_DEGISKENLER = f""":root {{
  --dalga: {_dalga()};
  --lacivert: {LACIVERT}; --acik-lacivert: {ACIK_LACIVERT}; --zemin: {ZEMIN}; --beyaz: {BEYAZ};
  --mor: {MOR}; --koyu-mor: {KOYU_MOR}; --acik-mor: {ACIK_MOR};
  --camgobegi: {CAMGOBEGI}; --koyu-camgobegi: {KOYU_CAMGOBEGI}; --gri: {GRI_LACIVERT}; --hata: {HATA};
  --kenar: clamp(16px, 4.5vw, 72px); --cizgi: rgba(11, 23, 48, .12); --kose: 14px;
  --golge: 0 1px 2px rgba(11, 23, 48, .05), 0 6px 20px rgba(11, 23, 48, .06);
}}"""

_KURALLAR = """
[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] { padding: 0; max-width: none; }
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 0; }

/* Navigasyon */
.st-key-nav { background: var(--lacivert); padding: 14px var(--kenar); gap: 8px 24px; }
.beai-marka { display: flex; align-items: center; gap: 16px; color: var(--beyaz); white-space: nowrap; }
.beai-marka strong { font-size: 24px; font-weight: 700; letter-spacing: .04em; }
.beai-marka span { border-left: 1px solid var(--camgobegi); padding-left: 16px; font-size: 13px; line-height: 1.3; }
.st-key-menu { gap: 4px 12px; }
.st-key-nav a { position: relative; background: transparent; border-radius: 10px; padding: 8px 14px; }
.st-key-nav a p, .st-key-nav a span { color: var(--beyaz); font-weight: 500; white-space: nowrap; }
.st-key-nav a:hover, .st-key-nav .st-key-aktif a { background: var(--acik-lacivert); }
.st-key-nav a:focus-visible { outline: 2px solid var(--camgobegi); outline-offset: 2px; box-shadow: none; }
.st-key-nav .st-key-aktif a::after {
  content: ""; position: absolute; right: 14px; bottom: 3px; left: 14px; height: 2px; border-radius: 1px; background: var(--mor);
}

/* Karşılama */
.beai-karsilama {
  position: relative; display: grid; grid-template-columns: 11fr 9fr; min-height: 560px; overflow: hidden; background: var(--lacivert);
}
.beai-karsilama::before {
  content: ""; position: absolute; inset: 0 0 0 46%;
  background:
    var(--dalga) center 62% / 100% 340px no-repeat,
    radial-gradient(38% 46% at 66% 44%, rgba(118, 103, 232, .26), transparent),
    radial-gradient(30% 36% at 88% 66%, rgba(86, 184, 214, .16), transparent);
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 30%); mask-image: linear-gradient(90deg, transparent, #000 30%);
}
.beai-karsilama-metin { position: relative; align-self: center; padding: 56px 24px 136px var(--kenar); color: var(--zemin); }
.beai-ust-baslik { margin: 0; color: var(--acik-mor); font-size: 13px; font-weight: 600; letter-spacing: .14em; }
.beai-karsilama h1 {
  margin: 18px 0; padding: 0; color: var(--beyaz);
  font-size: clamp(32px, 3.4vw, 54px); font-weight: 600; line-height: 1.12; letter-spacing: -.01em;
}
.beai-karsilama h1 span { display: block; }
.beai-aciklama { margin: 0; max-width: 48ch; font-size: 17px; line-height: 1.6; }
.stApp a.beai-buton {
  display: inline-block; margin-top: 28px; border-radius: 10px; padding: 13px 26px;
  background: var(--koyu-mor); color: var(--beyaz); font-size: 16px; font-weight: 600; text-decoration: none;
}
.stApp a.beai-buton:hover { background: color-mix(in srgb, var(--koyu-mor) 86%, #000); }
.stApp a.beai-buton:focus-visible { outline: 2px solid var(--camgobegi); outline-offset: 3px; }
.stApp h1:focus-visible { outline: 2px solid var(--mor); outline-offset: 6px; border-radius: 4px; }
.st-key-yukleme button:focus-visible { outline: 2px solid var(--koyu-mor); outline-offset: 2px; }

/* Karşılama çizimi (süs) */
.beai-cizim { position: relative; align-self: center; justify-self: center; width: 330px; height: 330px; margin-bottom: 80px; }
.beai-cizim i { display: block; border-radius: 4px; background: rgba(167, 156, 245, .55); }
.beai-cizim-cv, .beai-cizim-analiz { position: absolute; border: 1px solid rgba(167, 156, 245, .55); border-radius: 16px; }
.beai-cizim-cv {
  inset: 0 70px 20px 20px; padding: 112px 26px 0; transform: rotate(4deg);
  background: linear-gradient(155deg, rgba(40, 52, 112, .94), rgba(18, 32, 70, .94)); box-shadow: 0 24px 60px rgba(4, 9, 24, .5);
}
.beai-cizim-cv i { height: 7px; margin-bottom: 15px; }
.beai-cizim-cv i:nth-child(1) { position: absolute; top: 28px; left: 26px; width: 58px; height: 58px; border-radius: 50%; }
.beai-cizim-cv i:nth-child(2) { position: absolute; top: 40px; left: 102px; width: 104px; height: 9px; background: rgba(255, 255, 255, .8); }
.beai-cizim-cv i:nth-child(3) { position: absolute; top: 64px; left: 102px; width: 70px; }
.beai-cizim-cv i:nth-child(5) { width: 82%; }
.beai-cizim-cv i:nth-child(6) { width: 92%; }
.beai-cizim-cv i:nth-child(7) { width: 56%; }
.beai-cizim-analiz {
  right: 0; bottom: 0; display: flex; align-items: flex-end; gap: 12px; width: 148px; height: 124px; padding: 22px;
  background: linear-gradient(155deg, #24356f, #14264f); border-color: rgba(86, 184, 214, .6); box-shadow: 0 16px 40px rgba(4, 9, 24, .5);
}
.beai-cizim-analiz i { flex: 1; height: 45%; background: linear-gradient(var(--camgobegi), var(--mor)); }
.beai-cizim-analiz i:nth-child(2) { height: 72%; }
.beai-cizim-analiz i:nth-child(3) { height: 58%; }
.beai-cizim-analiz i:nth-child(4) { height: 100%; }

/* İçerik */
.st-key-icerik { position: relative; margin-top: -88px; padding: 0 var(--kenar) 32px; }
.st-key-panel { padding: 32px 36px; }
.st-key-guvenlik { border-left: 1px solid var(--cizgi); padding-left: 40px; }
.st-key-sayfa { min-height: calc(100vh - 130px); padding: 40px var(--kenar) 56px; }
.st-key-sayfa h1 { padding: 0; font-size: clamp(28px, 2.6vw, 36px); font-weight: 600; color: var(--lacivert); }
.beai-sayfa-aciklama { margin: 0 0 12px; color: var(--gri); font-size: 16px; }
.beai-simgeli h2, .beai-adimlar h2 { margin: 0; padding: 0; font-size: 24px; font-weight: 600; color: var(--lacivert); }
.st-key-panel, .st-key-inceleme, .beai-kart, .beai-bos, .beai-tanim, .beai-satirlar {
  background: var(--beyaz); border: 1px solid var(--cizgi); border-radius: var(--kose); box-shadow: var(--golge);
}
.beai-kart { padding: 28px; }
.beai-not { margin: 0; color: var(--lacivert); font-size: 15px; }
#cv-yukle { scroll-margin-top: 32px; }
.beai-simgeli { display: flex; align-items: center; gap: 12px; }
.stApp ul.beai-onay { list-style: none; margin: 18px 0 0; padding: 0; }
.stApp ul.beai-onay li { display: grid; grid-template-columns: 22px 1fr; gap: 12px; margin: 0; padding: 9px 0; font-size: 16px; line-height: 1.5; }
.beai-onay .beai-ikon { width: 22px; height: 22px; margin-top: 1px; font-size: 22px; color: var(--koyu-camgobegi); }

/* Yükleme alanı: Streamlit'in İngilizce iç metinleri Türkçe gösterilir. */
.st-key-yukleme [data-testid="stFileUploaderDropzone"] { background: var(--zemin); border: 1px dashed var(--mor); align-items: center; justify-content: center; padding: 20px; }
.st-key-yukleme [data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button p { font-size: 0; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button p::after { content: "Dosya Seç"; font-size: 15px; }
/* Tarayıcının geri çevirdiği dosyada Streamlit yalnızca simge ve İngilizce ipucu gösterir. */
.st-key-yukleme [data-testid="stFileUploader"]:has([data-testid="stFileChipIconError"])::after {
  content: "Bu dosya yüklenemedi. En fazla 10 MB boyutunda bir PDF veya DOCX seçin."; display: block; margin-top: 10px; color: var(--hata); font-size: 15px;
}
.beai-durum { display: grid; grid-template-columns: auto 1fr; gap: 10px; padding: 12px 14px; border-radius: 10px; background: var(--zemin); }
.beai-durum p { margin: 0; font-size: 15px; line-height: 1.5; overflow-wrap: anywhere; }
.beai-durum .beai-ikon { width: 22px; height: 22px; font-size: 22px; }
.beai-durum-tamam { box-shadow: inset 3px 0 var(--koyu-camgobegi); }
.beai-durum-tamam .beai-ikon { color: var(--koyu-camgobegi); }
.beai-durum-hata { box-shadow: inset 3px 0 var(--hata); }
.beai-durum-hata .beai-ikon { color: var(--hata); }
.st-key-incele a { width: fit-content; border: 1px solid var(--koyu-mor); border-radius: 10px; padding: 8px 14px; }
.st-key-incele a p, .st-key-incele a span { color: var(--koyu-mor); font-weight: 600; }

/* Maskeli metnin incelenmesi */
.st-key-inceleme { padding: 28px 32px; }
.beai-inceleme-baslik { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; margin-bottom: 8px; }
.beai-inceleme-baslik h2 { margin: 0; padding: 0; font-size: 20px; font-weight: 600; }
.beai-metin {
  max-height: 60vh; margin-top: 16px; padding: 20px; overflow-y: auto; border: 1px solid var(--cizgi); border-radius: 10px; background: var(--zemin);
  font-size: 16px; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere;
}
.st-key-inceleme button { min-height: 44px; }
.st-key-inceleme [data-testid="InputInstructions"] { display: none; } /* Streamlit'in İngilizce ipucu */
.st-key-inceleme label:has(input[type="checkbox"]:focus-visible) { outline: 2px solid var(--koyu-mor); outline-offset: 4px; border-radius: 4px; }
.beai-metin:focus-visible, .st-key-inceleme button:focus-visible, .st-key-incele a:focus-visible { outline: 2px solid var(--koyu-mor); outline-offset: 2px; }

/* Kariyer araçları: ilanlar, uyum puanı, öneriler ve hazırlık notları */
.st-key-sayfa h2 { font-size: 24px; font-weight: 600; color: var(--lacivert); }
[class*="st-key-ilan_ILN"], .st-key-secili_ilan, .st-key-uyum_bolumu, .st-key-oneri_bolumu, .st-key-paket_bolumu {
  padding: 24px 28px; background: var(--beyaz); border: 1px solid var(--cizgi); border-radius: var(--kose); box-shadow: var(--golge);
}
.st-key-secili_ilan .beai-metin { max-height: 40vh; }
.beai-kisayol { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 0; font-size: 15px; }
.stApp .beai-kisayol a { color: var(--koyu-mor); font-weight: 600; }
.beai-uyum h2, .st-key-oneri_bolumu h2, .st-key-paket_bolumu h2, .beai-secili-ilan h2 { margin: 0 0 8px; padding: 0; }
.beai-ilan h3, .beai-secili-ilan h3 { margin: 0 0 4px; padding: 0; font-size: 18px; font-weight: 600; }
.beai-ilan p, .beai-gereksinimler p { margin: 4px 0; font-size: 15px; line-height: 1.55; overflow-wrap: anywhere; }
.beai-uyum-puan { margin: 0 0 12px; font-size: 18px; }
.beai-uyum-puan strong { color: var(--koyu-mor); font-size: 30px; font-weight: 700; }
.beai-uyum-sonuc { overflow-x: auto; }
.stApp table.beai-uyum-tablo { width: 100%; border-collapse: collapse; font-size: 15px; }
.beai-uyum-tablo caption { padding: 8px 0; color: var(--gri); text-align: left; }
.stApp .beai-uyum-tablo th, .stApp .beai-uyum-tablo td { padding: 10px 12px; border: 0; border-bottom: 1px solid var(--cizgi); text-align: left; }
.stApp .beai-uyum-tablo thead th { background: var(--zemin); font-weight: 600; }
.beai-uyum-uyarilar h3, .beai-uyum-grup > h3, .beai-taslak h3 { margin: 20px 0 8px; padding: 0; font-size: 18px; font-weight: 600; }
.beai-degerlendirme, .beai-oneri { margin-top: 10px; padding: 16px 18px; border: 1px solid var(--cizgi); border-radius: 10px; background: var(--zemin); }
.beai-degerlendirme h4, .beai-oneri h3 { margin: 0 0 4px; padding: 0; font-size: 16px; font-weight: 600; }
.beai-degerlendirme p, .beai-oneri p, .stApp .beai-oneri li, .stApp .beai-taslak li { margin: 4px 0; font-size: 15px; line-height: 1.55; overflow-wrap: anywhere; }
.beai-oneri-ust { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px; }
.beai-oneri-ust .beai-etiket-notr { background: var(--beyaz); }
.beai-oneri-karar { margin-left: auto; color: var(--gri); font-size: 14px; }
.beai-oneri-kabul { box-shadow: inset 3px 0 var(--koyu-camgobegi); }
.beai-oneri-red { box-shadow: inset 3px 0 var(--gri); }
.beai-oneri details { margin-top: 8px; }
.beai-oneri summary { color: var(--koyu-mor); font-size: 15px; font-weight: 500; cursor: pointer; }
.beai-oneri summary:focus-visible { outline: 2px solid var(--koyu-mor); outline-offset: 2px; }
.st-key-sayfa button { min-height: 44px; }
.st-key-sayfa [data-testid="InputInstructions"] { display: none; }
.st-key-sonraki a { width: fit-content; margin-top: 12px; border: 1px solid var(--koyu-mor); border-radius: 10px; padding: 8px 14px; }
.st-key-sonraki a p, .st-key-sonraki a span { color: var(--koyu-mor); font-weight: 600; }

/* Nasıl çalışır */
.beai-adimlar { padding: 24px var(--kenar) 48px; }
.beai-adimlar ol { display: grid; grid-template-columns: repeat(3, 1fr); gap: 32px; list-style: none; margin: 20px 0 0; padding: 0; }
.beai-adimlar li { display: grid; grid-template: auto 1fr / 20px 1fr; gap: 0 16px; margin: 0; padding-top: 20px; border-top: 1px solid var(--cizgi); }
.beai-adimlar b { grid-row: span 2; color: var(--koyu-mor); font-size: 30px; font-weight: 500; line-height: 1; }
.beai-adimlar strong { font-size: 17px; font-weight: 600; }
.beai-adimlar p { margin: 4px 0 0; color: var(--gri); font-size: 15px; }
.beai-alt { padding: 20px var(--kenar); border-top: 1px solid var(--cizgi); background: var(--beyaz); color: var(--lacivert); font-size: 14px; }

/* Ortak bileşenler */
.beai-ikon {
  font-family: "Material Symbols Rounded"; font-size: 28px; font-weight: 400; line-height: 1; letter-spacing: normal;
  display: block; width: 28px; height: 28px; overflow: hidden; white-space: nowrap; user-select: none; color: var(--koyu-mor);
}
.beai-izgara { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; }
.beai-kart { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; }
.beai-kart h2, .beai-bos h2 { margin: 0; padding: 0; color: var(--lacivert); font-size: 19px; font-weight: 600; }
.beai-kart p, .beai-bos p { margin: 0; color: var(--gri); font-size: 15px; line-height: 1.55; overflow-wrap: anywhere; }
.stApp .beai-kart ul { list-style: none; width: 100%; margin: 6px 0 10px; padding: 0; }
.stApp .beai-kart li { margin: 0; padding: 10px 0; border-top: 1px solid var(--cizgi); font-size: 15px; line-height: 1.45; }
.beai-kart .beai-etiket { margin-top: auto; }
.beai-bos { display: grid; align-content: center; justify-items: center; gap: 10px; padding: 56px 24px; text-align: center; }
.beai-bos p { max-width: 52ch; }
.beai-etiket { display: inline-block; border-radius: 999px; padding: 4px 12px; font-size: 13px; font-weight: 500; }
.beai-etiket-notr { background: var(--zemin); color: var(--gri); box-shadow: inset 0 0 0 1px var(--cizgi); }
.beai-etiket-vurgu { background: rgba(118, 103, 232, .12); color: var(--koyu-mor); }
.beai-bilgi {
  display: grid; grid-template-columns: auto 1fr; align-items: center; gap: 14px; margin-top: 20px; padding: 18px 20px;
  background: var(--beyaz); border: 1px solid var(--cizgi); border-radius: var(--kose);
}
.beai-bilgi .beai-ikon { color: var(--koyu-camgobegi); }
.beai-bilgi p { margin: 0; max-width: 90ch; font-size: 15px; line-height: 1.55; }
.beai-iki { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.beai-iki > div { display: grid; }
.beai-tanim, .beai-akis { padding: 28px 32px; }
.beai-tanim h2, .beai-akis h2 { margin: 0 0 12px; padding: 0; font-size: 20px; font-weight: 600; }
.stApp .beai-tanim dl { margin: 0; padding: 0; }
.beai-tanim dl > div { padding: 12px 0; border-top: 1px solid var(--cizgi); }
.beai-tanim dt { margin: 0; font-size: 16px; font-weight: 600; }
.stApp .beai-tanim dd { margin: 2px 0 0; padding: 0; color: var(--gri); font-size: 15px; line-height: 1.55; }
.beai-akis { border-radius: var(--kose); background: var(--lacivert); color: var(--beyaz); }
.beai-akis h2 { color: var(--beyaz); }
.stApp .beai-akis ol { list-style: none; margin: 20px 0 0; padding: 0; }
.stApp .beai-akis li { position: relative; display: grid; grid-template-columns: 36px 1fr; gap: 16px; margin: 0; padding: 0 0 28px; font-size: 16px; line-height: 1.5; }
.stApp .beai-akis li:last-child { padding-bottom: 0; }
.beai-akis li:not(:last-child)::before { content: ""; position: absolute; top: 36px; bottom: 0; left: 17px; width: 2px; background: var(--mor); }
.beai-akis b { display: grid; place-items: center; width: 36px; height: 36px; border: 2px solid var(--mor); border-radius: 50%; font-size: 16px; font-weight: 600; }
.beai-akis span { padding-top: 6px; }
.stApp ul.beai-satirlar { list-style: none; margin: 0; padding: 0 28px; }
.stApp ul.beai-satirlar li { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 20px; margin: 0; padding: 24px 0; }
.stApp ul.beai-satirlar li + li { border-top: 1px solid var(--cizgi); }
.beai-satirlar h2 { margin: 0; padding: 0; font-size: 18px; font-weight: 600; }
.beai-satirlar p { margin: 4px 0 0; max-width: 75ch; color: var(--gri); font-size: 15px; line-height: 1.55; }

@media (max-width: 1100px) {
  .beai-marka span { display: none; }
}
@media (min-width: 601px) and (max-width: 900px) {
  .beai-izgara { grid-template-columns: 1fr; gap: 16px; }
  .beai-kart { display: grid; grid-template: auto auto auto 1fr / 1fr 1fr; justify-items: start; gap: 8px 32px; }
  .beai-kart > * { grid-column: 1; }
  .stApp .beai-kart ul { grid-area: 1 / 2 / -1; align-self: center; margin: 0; }
  .stApp .beai-kart li:first-child { border-top: 0; }
  .beai-kart .beai-etiket { align-self: end; margin-top: 4px; }
}
@media (max-width: 768px) {
  .st-key-nav { justify-content: space-between; }
  .st-key-nav > :has(> .st-key-menu) { order: 3; flex: 1 0 100%; }
  .st-key-menu { justify-content: space-between; gap: 4px; }
  .st-key-menu a { padding: 8px 6px; }
  .st-key-menu a p { font-size: 14px; }
  .st-key-nav .st-key-menu .st-key-aktif a::after { right: 6px; left: 6px; }
  .beai-karsilama { grid-template-columns: 1fr; min-height: 0; }
  .beai-karsilama-metin { padding: 40px var(--kenar) 148px; }
  .beai-cizim { display: none; }
  .beai-karsilama::before { inset: auto 0 0; height: 190px; background: var(--dalga) center / 160% 170px no-repeat; opacity: .4; }
  .st-key-icerik { margin-top: -72px; }
  .st-key-sayfa { min-height: calc(100vh - 172px); padding-top: 28px; }
  .st-key-panel, .st-key-inceleme { padding: 24px 20px; }
  [class*="st-key-ilan_ILN"], .st-key-secili_ilan, .st-key-uyum_bolumu, .st-key-oneri_bolumu, .st-key-paket_bolumu { padding: 20px 16px; }
  .beai-oneri-karar { flex-basis: 100%; margin-left: 0; }
  .beai-kart { padding: 20px; }
  .beai-adimlar ol, .beai-iki { grid-template-columns: 1fr; gap: 20px; }
  .beai-tanim, .beai-akis { padding: 24px 20px; }
  .stApp ul.beai-satirlar { padding: 0 20px; }
}
@media (max-width: 640px) {
  .st-key-guvenlik { border-top: 1px solid var(--cizgi); border-left: 0; padding: 24px 0 0; }
}
@media (max-width: 600px) {
  .beai-izgara { grid-template-columns: 1fr; gap: 14px; }
  .stApp ul.beai-satirlar li { grid-template-columns: auto 1fr; align-items: start; gap: 12px 16px; }
  .beai-satirlar .beai-etiket { grid-column: 2; justify-self: start; }
}
/* Telefonda iki sözcüklü adlar alt alta yazılır; böylece dört bağlantı tek satıra sığar. */
@media (max-width: 480px) {
  .st-key-menu { flex-wrap: nowrap; }
  .st-key-menu a { display: flex; align-items: center; min-height: 48px; padding: 4px 6px 8px; }
  .st-key-menu a p { width: min-content; line-height: 1.2; text-align: center; white-space: normal; overflow-wrap: normal; word-break: normal; }
}
"""

# Streamlit'in ayarla değiştirilemeyen İngilizce metinlerini ve eksik ARIA bilgilerini tamamlar.
# Betik sabittir: kullanıcı, CV veya ilan verisi eklenmemelidir. Streamlit öğeleri sonradan çizdiği
# için değişiklikler izlenir; izleyici sekme başına bir kez kurulur.
_ERISILEBILIRLIK = """<script>
(() => {
  if (window.beaiErisilebilirlik) return;
  // Streamlit sayfa değişince menüyü yeniden kurar; klavyeyle gelen kullanıcının odağı geri verilir.
  let odakAdresi = null;
  const odagiBirak = () => { odakAdresi = null; };
  document.addEventListener("keydown", odagiBirak, true);
  document.addEventListener("pointerdown", odagiBirak, true);
  const ayarla = (oge, ad, deger) => { if (oge.getAttribute(ad) !== deger) oge.setAttribute(ad, deger); };
  const uygula = () => {
    ayarla(document.documentElement, "lang", "tr");
    document.querySelectorAll(".st-key-nav").forEach((nav) => {
      ayarla(nav, "role", "navigation");
      ayarla(nav, "aria-label", "Ana menü");
      nav.querySelectorAll("a").forEach((a) => {
        if (a.closest(".st-key-aktif")) ayarla(a, "aria-current", "page");
        else a.removeAttribute("aria-current");
        a.onclick = (olay) => { if (olay.detail === 0) odakAdresi = a.href; };
      });
    });
    const aktif = document.querySelector(".st-key-aktif a");
    if (aktif && aktif.href === odakAdresi && document.activeElement === document.body) aktif.focus();
    document.querySelectorAll('[data-testid="stSkipToContent"]').forEach((a) => {
      if (a.textContent !== "İçeriğe geç") a.textContent = "İçeriğe geç";
      a.onclick = (olay) => {
        const baslik = document.querySelector("h1");
        if (!baslik) return;
        olay.preventDefault();
        olay.stopPropagation();
        baslik.tabIndex = -1;
        baslik.focus();
      };
    });
    document.querySelectorAll('.st-key-yukleme [data-testid="stFileUploaderDropzone"]').forEach((alan) => {
      alan.querySelectorAll('input[type="file"]').forEach((girdi) => ayarla(girdi, "aria-label", "CV dosyası"));
      alan.querySelectorAll("button").forEach((dugme) => {
        const ad = dugme.getAttribute("aria-label") || "";
        if (dugme.textContent.endsWith("Upload")) ayarla(dugme, "aria-label", "Dosya Seç: CV, PDF veya DOCX");
        else if (ad.startsWith("Remove ")) ayarla(dugme, "aria-label", "Dosyayı kaldır");
        else if (ad.startsWith("Cancel upload")) ayarla(dugme, "aria-label", "Yüklemeyi iptal et");
        else if (ad === "Add files") ayarla(dugme, "aria-label", "Başka dosya seç");
      });
      alan.querySelectorAll('[role="alert"]').forEach((uyari) => {
        const metin = "Bu dosya yüklenemedi. En fazla 10 MB boyutunda bir PDF veya DOCX seçin.";
        if (uyari.textContent !== metin) uyari.textContent = metin;
      });
    });
  };
  uygula();
  window.beaiErisilebilirlik = new MutationObserver(uygula);
  window.beaiErisilebilirlik.observe(document.body, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["class"],
  });
})();
</script>"""


def temayi_uygula() -> None:
    st.html(f"<style>{_DEGISKENLER}{_KURALLAR}</style>")
    st.html(_ERISILEBILIRLIK, unsafe_allow_javascript=True)


def navigasyon(menu: Sequence[Any], profil: Any, aktif: Any) -> None:
    """Üst çubuğu çizer. Bağlantılar `st.page_link` ile kurulur; düz HTML bağlantısı sayfayı
    yeniden yükler ve oturumdaki CV'yi silerdi.
    """

    def baglanti(sayfa: Any, **secenekler: Any) -> None:
        if sayfa == aktif:
            with st.container(key="aktif", width="content"):
                st.page_link(sayfa, **secenekler)
        else:
            st.page_link(sayfa, **secenekler)

    with st.container(key="nav", horizontal=True, vertical_alignment="center"):
        st.html(
            '<div class="beai-marka"><strong>BEAI</strong><span>CV Analizi ve<br>Kariyer Asistanı</span></div>',
            width="content",
        )
        with st.container(key="menu", horizontal=True, horizontal_alignment="center"):
            for sayfa in menu:
                baglanti(sayfa)
        with st.container(key="profil", width="content"):
            baglanti(profil, icon=":material/account_circle:")
