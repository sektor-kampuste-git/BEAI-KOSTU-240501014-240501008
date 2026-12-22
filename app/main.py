"""Streamlit giriş noktası: `streamlit run app/main.py`."""

import sys
from pathlib import Path

import streamlit as st

# `streamlit run` yalnızca bu dosyanın klasörünü (app/) import yoluna ekler; `core` ve `app`
# paketlerinin her çalışma dizininde bulunması için proje kökü de eklenir.
_KOK = str(Path(__file__).resolve().parent.parent)
if _KOK not in sys.path:
    sys.path.insert(0, _KOK)

from app import ekranlar  # noqa: E402
from app.oturum import oturum_al  # noqa: E402
from app.tema import navigasyon, temayi_uygula  # noqa: E402

oturum_al()

menu = [
    st.Page(ekranlar.ana_sayfa, title="Ana Sayfa", default=True),
    st.Page(ekranlar.analizler, title="Analizler", url_path="analizler"),
    st.Page(ekranlar.kariyer_araclari, title="Kariyer Araçları", url_path="kariyer-araclari"),
    st.Page(ekranlar.hakkimizda, title="Hakkımızda", url_path="hakkimizda"),
]
profil = st.Page(ekranlar.oturumum, title="Oturumum", url_path="oturumum")
sayfa = st.navigation([*menu, profil], position="hidden")
st.set_page_config(page_title=f"{sayfa.title} | BEAI", layout="wide")

temayi_uygula()
navigasyon(menu, profil, sayfa)
sayfa.run()
