"""BEAI görsel kimliği: renkler, CSS ve üst navigasyon.

CSS, Streamlit'in iç HTML yapısına (`data-testid`) dayanır; bu yüzden Streamlit sürümü sabittir.
Sürüm yükseltilirken navigasyon ve yükleme alanı tarayıcıda yeniden kontrol edilmelidir.
"""

from collections.abc import Sequence
from typing import Any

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

_DEGISKENLER = f""":root {{
  --lacivert: {LACIVERT}; --acik-lacivert: {ACIK_LACIVERT}; --zemin: {ZEMIN}; --beyaz: {BEYAZ};
  --mor: {MOR}; --koyu-mor: {KOYU_MOR}; --acik-mor: {ACIK_MOR};
  --camgobegi: {CAMGOBEGI}; --koyu-camgobegi: {KOYU_CAMGOBEGI}; --gri: {GRI_LACIVERT};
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
.beai-karsilama { display: grid; grid-template-columns: 2fr 3fr; min-height: 520px; background: var(--lacivert); }
.beai-karsilama-metin { align-self: center; padding: 56px 40px 56px var(--kenar); color: var(--zemin); }
.beai-ust-baslik { margin: 0; color: var(--acik-mor); font-size: 13px; font-weight: 600; letter-spacing: .14em; }
.beai-karsilama h1 {
  margin: 20px 0; padding: 0; color: var(--beyaz);
  font-size: clamp(32px, 2.85vw, 48px); font-weight: 600; line-height: 1.12; letter-spacing: -.01em;
}
.beai-karsilama h1 span { display: block; }
.beai-aciklama { margin: 0; max-width: 46ch; font-size: 17px; line-height: 1.6; }
.beai-ozellikler { margin: 28px 0 0; padding-top: 20px; border-top: 1px solid rgba(167, 156, 245, .4); font-size: 14px; }
.beai-gorsel { background: var(--acik-lacivert); }

/* İçerik */
.st-key-icerik { padding: 48px var(--kenar) 24px; }
.st-key-sayfa { padding: 40px var(--kenar) 64px; }
.st-key-sayfa h1 { padding: 0; font-size: clamp(28px, 2.6vw, 36px); font-weight: 600; color: var(--lacivert); }
.st-key-sayfa [data-testid="stMarkdownContainer"] { max-width: 72ch; }
.beai-sayfa-aciklama { margin: 0 0 12px; color: var(--gri); font-size: 16px; }
.st-key-icerik h2, .beai-adimlar h2 { margin: 0; padding: 0; font-size: 26px; font-weight: 600; color: var(--lacivert); }
.st-key-yukleme, .beai-kart, .beai-bos {
  background: var(--beyaz); border: 1px solid var(--cizgi); border-radius: var(--kose); box-shadow: var(--golge); padding: 28px;
}
.beai-not { margin: 0; color: var(--lacivert); font-size: 15px; }
.beai-guvenlik { padding: 28px 0; }
.beai-guvenlik ul { list-style: none; margin: 16px 0 0; padding: 0; }
.beai-guvenlik li { margin: 0; padding: 14px 0; border-top: 1px solid var(--cizgi); font-size: 16px; line-height: 1.5; }

/* Yükleme alanı: Streamlit'in İngilizce iç metinleri Türkçe gösterilir. */
.st-key-yukleme [data-testid="stFileUploaderDropzone"] { background: var(--zemin); border: 1px dashed var(--mor); }
.st-key-yukleme [data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button p { font-size: 0; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button p::after { content: "Dosya Seç"; font-size: 15px; }

/* Nasıl çalışır */
.beai-adimlar { padding: 24px var(--kenar) 48px; }
.beai-adimlar ol { display: grid; grid-template-columns: repeat(3, 1fr); gap: 32px; list-style: none; margin: 20px 0 0; padding: 0; }
.beai-adimlar li { display: grid; grid-template-columns: 20px 1fr; gap: 0 16px; margin: 0; padding-top: 20px; border-top: 1px solid var(--cizgi); }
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
.beai-kart .beai-etiket { margin-top: auto; }
.beai-bos { display: grid; justify-items: center; gap: 10px; padding: 56px 24px; text-align: center; }
.beai-bos p { max-width: 52ch; }
.beai-etiket { display: inline-block; border-radius: 999px; padding: 4px 12px; font-size: 13px; font-weight: 500; }
.beai-etiket-notr { background: var(--zemin); color: var(--gri); box-shadow: inset 0 0 0 1px var(--cizgi); }
.beai-etiket-vurgu { background: rgba(118, 103, 232, .12); color: var(--koyu-mor); }
.beai-bilgi {
  display: grid; grid-template-columns: auto 1fr; gap: 14px; max-width: 76ch; padding: 18px 20px;
  background: var(--beyaz); border: 1px solid var(--cizgi); border-radius: var(--kose);
}
.beai-bilgi .beai-ikon { color: var(--koyu-camgobegi); }
.beai-bilgi p { margin: 0; font-size: 15px; line-height: 1.55; }

@media (max-width: 1100px) {
  .beai-marka span { display: none; }
  .beai-izgara { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 768px) {
  .st-key-nav { justify-content: space-between; }
  .st-key-nav > :has(> .st-key-menu) { order: 3; flex: 1 0 100%; }
  .st-key-menu { justify-content: space-between; gap: 4px; }
  .st-key-menu a { padding: 8px 6px; }
  .st-key-menu a p { font-size: 14px; }
  .st-key-nav .st-key-menu .st-key-aktif a::after { right: 6px; left: 6px; }
  .beai-karsilama { grid-template-columns: 1fr; min-height: 0; }
  .beai-karsilama-metin { padding: 40px var(--kenar); }
  .beai-gorsel { min-height: 240px; }
  .st-key-icerik { padding-top: 32px; }
  .st-key-sayfa { padding-top: 28px; }
  .st-key-yukleme, .beai-kart { padding: 20px; }
  .beai-guvenlik { padding: 8px 0; }
  .beai-adimlar ol { grid-template-columns: 1fr; gap: 20px; }
}
@media (max-width: 600px) {
  .beai-izgara { grid-template-columns: 1fr; gap: 14px; }
}
"""


def temayi_uygula() -> None:
    st.html(f"<style>{_DEGISKENLER}{_KURALLAR}</style>")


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
