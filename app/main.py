"""Streamlit giriş noktası: `streamlit run app/main.py`."""

import sys
from pathlib import Path

import streamlit as st

# `streamlit run` yalnızca bu dosyanın klasörünü (app/) import yoluna ekler; `core` ve `app`
# paketlerinin her çalışma dizininde bulunması için proje kökü de eklenir.
_KOK = str(Path(__file__).resolve().parent.parent)
if _KOK not in sys.path:
    sys.path.insert(0, _KOK)

from app.oturum import oturum_al  # noqa: E402

st.set_page_config(page_title="Yapay Zeka Destekli CV Asistanı")

oturum_al()

st.title("Yapay Zeka Destekli CV Asistanı")
st.info("Geliştirme aşamasında. Bu sonuçlar yapay zeka tarafından üretilecektir; son karar size aittir.")
