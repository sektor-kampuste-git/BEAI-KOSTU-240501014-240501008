"""BEAI görsel kimliği: renkler, CSS ve üst navigasyon.

CSS, Streamlit'in iç HTML yapısına (`data-testid`) dayanır; bu yüzden Streamlit sürümü sabittir.
Sürüm yükseltilirken navigasyon ve yükleme alanı tarayıcıda yeniden kontrol edilmelidir.
"""

from collections.abc import Sequence
from typing import Any

import streamlit as st

LACIVERT = "#0b1730"
ACIK_LACIVERT = "#16264d"
KREM = "#fbf4e6"
KOYU_KREM = "#f3e6cf"
ALTIN = "#c9a063"  # Yalnızca lacivert zeminde; krem üstünde okunmaz.
BRONZ = "#8a6230"
GRI_LACIVERT = "#5b6478"

_DEGISKENLER = f""":root {{
  --lacivert: {LACIVERT}; --acik-lacivert: {ACIK_LACIVERT}; --krem: {KREM}; --koyu-krem: {KOYU_KREM};
  --altin: {ALTIN}; --bronz: {BRONZ}; --gri: {GRI_LACIVERT};
  --kenar: clamp(16px, 4.5vw, 72px); --cizgi: rgba(11, 23, 48, .16);
}}"""

_KURALLAR = """
[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] { padding: 0; max-width: none; }
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 0; }

/* Navigasyon */
.st-key-nav { background: var(--lacivert); padding: 14px var(--kenar); gap: 8px 24px; }
.beai-marka { display: flex; align-items: center; gap: 16px; color: var(--krem); white-space: nowrap; }
.beai-marka strong { font-size: 24px; font-weight: 700; letter-spacing: .04em; }
.beai-marka span { border-left: 1px solid var(--altin); padding-left: 16px; font-size: 13px; line-height: 1.3; }
.st-key-menu { gap: 4px 24px; }
.st-key-nav a { background: transparent; border-bottom: 2px solid transparent; border-radius: 0; padding: 6px 4px; }
.st-key-nav a p, .st-key-nav a span { color: var(--krem); font-weight: 500; white-space: nowrap; }
.st-key-nav a:hover { background: transparent; border-bottom-color: var(--krem); }
.st-key-nav a:focus-visible { outline: 2px solid var(--altin); outline-offset: 2px; box-shadow: none; }
.st-key-nav .st-key-aktif a { border-bottom-color: var(--altin); }
.st-key-nav .st-key-aktif a p, .st-key-nav .st-key-aktif a span { color: var(--altin); }

/* Karşılama */
.beai-karsilama { display: grid; grid-template-columns: 2fr 3fr; min-height: 520px; background: var(--lacivert); }
.beai-karsilama-metin { align-self: center; padding: 56px 40px 56px var(--kenar); color: var(--krem); }
.beai-ust-baslik { margin: 0; color: var(--altin); font-size: 13px; font-weight: 600; letter-spacing: .14em; }
.beai-karsilama h1 {
  margin: 20px 0; padding: 0; color: var(--krem);
  font-size: clamp(32px, 2.85vw, 48px); font-weight: 600; line-height: 1.12; letter-spacing: -.01em;
}
.beai-karsilama h1 span { display: block; }
.beai-aciklama { margin: 0; max-width: 46ch; font-size: 17px; line-height: 1.6; }
.beai-ozellikler { margin: 28px 0 0; padding-top: 20px; border-top: 1px solid rgba(201, 160, 99, .45); font-size: 14px; }
.beai-gorsel { background: var(--acik-lacivert); }

/* İçerik */
.st-key-icerik { padding: 48px var(--kenar) 24px; }
.st-key-sayfa { padding: 56px var(--kenar); max-width: calc(760px + 2 * var(--kenar)); }
.st-key-icerik h2, .beai-adimlar h2 { margin: 0; padding: 0; font-size: 26px; font-weight: 600; color: var(--lacivert); }
.st-key-yukleme { background: var(--koyu-krem); border: 1px solid var(--cizgi); border-radius: 10px; padding: 28px; }
.beai-not { margin: 0; color: var(--lacivert); font-size: 15px; }
.beai-guvenlik { padding: 28px 0; }
.beai-guvenlik ul { list-style: none; margin: 16px 0 0; padding: 0; }
.beai-guvenlik li { margin: 0; padding: 14px 0; border-top: 1px solid var(--cizgi); font-size: 16px; line-height: 1.5; }

/* Yükleme alanı: Streamlit'in İngilizce iç metinleri Türkçe gösterilir. */
.st-key-yukleme [data-testid="stFileUploaderDropzone"] { background: var(--krem); border: 1px dashed var(--gri); }
.st-key-yukleme [data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button p { font-size: 0; }
.st-key-yukleme [data-testid="stFileUploaderDropzone"] button p::after { content: "Dosya Seç"; font-size: 15px; }

/* Nasıl çalışır */
.beai-adimlar { padding: 24px var(--kenar) 48px; }
.beai-adimlar ol { display: grid; grid-template-columns: repeat(3, 1fr); gap: 32px; list-style: none; margin: 20px 0 0; padding: 0; }
.beai-adimlar li { display: grid; grid-template-columns: 20px 1fr; gap: 0 16px; margin: 0; padding-top: 20px; border-top: 1px solid var(--cizgi); }
.beai-adimlar b { grid-row: span 2; color: var(--bronz); font-size: 30px; font-weight: 500; line-height: 1; }
.beai-adimlar strong { font-size: 17px; font-weight: 600; }
.beai-adimlar p { margin: 4px 0 0; color: var(--gri); font-size: 15px; }
.beai-alt { padding: 20px var(--kenar); background: var(--koyu-krem); color: var(--lacivert); font-size: 14px; }

@media (max-width: 1100px) {
  .beai-marka span { display: none; }
}
@media (max-width: 768px) {
  .st-key-nav { justify-content: space-between; }
  .st-key-nav > :has(> .st-key-menu) { order: 3; flex: 1 0 100%; }
  .st-key-menu { justify-content: space-between; gap: 4px; }
  .st-key-menu a p { font-size: 14px; }
  .beai-karsilama { grid-template-columns: 1fr; min-height: 0; }
  .beai-karsilama-metin { padding: 40px var(--kenar); }
  .beai-gorsel { min-height: 240px; }
  .st-key-icerik { padding-top: 32px; }
  .st-key-yukleme { padding: 20px; }
  .beai-guvenlik { padding: 8px 0; }
  .beai-adimlar ol { grid-template-columns: 1fr; gap: 20px; }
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
