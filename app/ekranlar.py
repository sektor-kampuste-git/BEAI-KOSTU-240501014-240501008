"""BEAI sayfaları. Hazır olmayan işlevler hazır gibi gösterilmez."""

import streamlit as st

from app.bilesenler import (
    adim_listesi,
    alt_bilgi,
    bilgi_kutusu,
    bos_durum,
    durum_etiketi,
    kart,
    kart_izgarasi,
    onay_listesi,
    sayfa_basligi,
    simgeli_baslik,
)
from app.oturum import oturum_al

GUVENLIK_MADDELERI = (
    "E-posta ve telefon gibi belirli kişisel bilgiler otomatik maskelenir.",
    "Analiz, maskeli CV metnini onaylamanızdan sonra başlar.",
    "Onayladığınız maskeli metin yapay zekâ sağlayıcısına gönderilir.",
)

# Sağdaki çizim süstür: metin, puan veya kullanıcı verisi içermez ve ekran okuyucu tarafından atlanır.
_KARSILAMA = """
<section class="beai-karsilama">
  <div class="beai-karsilama-metin">
    <p class="beai-ust-baslik">KARİYERİNİZE VERİYLE YÖN VERİN</p>
    <h1><span>CV’nizi Analiz Edin,</span> <span>Potansiyelinizi Keşfedin.</span></h1>
    <p class="beai-aciklama">Yapay zekâ destekli analiz ile CV’nizin güçlü yönlerini görün, gelişim
    alanlarınızı belirleyin ve kariyer hedeflerinize daha emin adımlarla ilerleyin.</p>
    <a class="beai-buton" href="#cv-yukle">CV’mi Yükle</a>
  </div>
  <div class="beai-cizim" aria-hidden="true">
    <div class="beai-cizim-cv"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
    <div class="beai-cizim-analiz"><i></i><i></i><i></i><i></i></div>
  </div>
</section>
"""

_ADIMLAR = (
    ("CV’nizi Yükleyin.", "Dosyanızı güvenle aktarın."),
    ("Analiz Edin.", "Yapay zekâ ile detaylı bir değerlendirme alın."),
    ("Geliştirin.", "Kişiselleştirilmiş önerilerle CV’nizi güçlendirin."),
)
_ARACLAR = (
    ("İş Eşleştirme", "CV’nizi ilanlarla karşılaştırıp size uygun olanları bulun.", "canta"),
    ("Rol Uyum Skoru", "Seçtiğiniz ilanın gereksinimlerini CV’nizle karşılaştırın.", "hedef"),
    ("CV Önerileri", "CV’niz için önerileri tek tek kabul edin, düzeltin veya reddedin.", "grafik"),
)
_GELISTIRME_NOTU = (
    "BEAI geliştirme aşamasındadır. Sonuçlar yapay zekâ tarafından üretilir; son karar size aittir."
)


def ana_sayfa() -> None:
    st.html(_KARSILAMA)
    with st.container(key="icerik"), st.container(key="panel"):
        sol, sag = st.columns(2, gap="large")
        with sol, st.container(key="yukleme"):
            st.html(
                f'<div id="cv-yukle">{simgeli_baslik("CV’nizi Yükleyin", simge="yukle")}</div>'
                '<p class="beai-not">PDF veya DOCX formatında, maksimum 10 MB.</p>'
            )
            st.file_uploader(
                "CV dosyası", type=["pdf", "docx"], max_upload_size=10, key="cv_dosyasi",
                disabled=True, label_visibility="collapsed",
            )  # fmt: skip
            st.html('<p class="beai-not">Dosya yükleme henüz açık değil.</p>')
        with sag, st.container(key="guvenlik"):
            st.html(simgeli_baslik("Verileriniz Güvende", simge="kalkan") + onay_listesi(GUVENLIK_MADDELERI))
    st.html(adim_listesi("Nasıl Çalışır?", _ADIMLAR) + alt_bilgi(_GELISTIRME_NOTU))


def analizler() -> None:
    with st.container(key="sayfa"):
        sayfa_basligi("Analizler", "Bu oturumda yüklediğiniz CV’nin analiz sonucu.")
        st.html(
            bos_durum("Henüz analiz yok", "CV yükleme açıldığında sonuçlarınız burada görünecek.", simge="belge")
        )


def kariyer_araclari() -> None:
    with st.container(key="sayfa"):
        sayfa_basligi("Kariyer Araçları", "Bu araçlar hazırlanıyor ve henüz kullanılamaz.")
        etiket = durum_etiketi("Hazırlanıyor", "vurgu")
        st.html(kart_izgarasi(kart(ad, metin, simge=simge, etiket=etiket) for ad, metin, simge in _ARACLAR))


def hakkimizda() -> None:
    with st.container(key="sayfa"):
        sayfa_basligi("Hakkımızda", "BEAI’nin amacı, yapay zekâ kullanımı ve verileriniz.")
        st.write(
            "BEAI, adayların Türkçe CV’lerini iş ilanlarıyla karşılaştırmasına yardımcı olmayı hedefleyen "
            "bir öğrenci projesidir. İşe alım kararı vermez ve sizin adınıza başvuru yapmaz."
        )
        st.subheader("Yapay zekâ ve verileriniz")
        st.markdown("\n".join(f"- {madde}" for madde in GUVENLIK_MADDELERI))
        st.html(
            bilgi_kutusu(
                "Otomatik maskeleme bütün kişisel bilgileri yakalamaz; ad ve açık adres gibi bilgiler metinde "
                "kalabilir. Yapay zekâ hata yapabilir; son karar size aittir."
            )
        )


def oturumum() -> None:
    with st.container(key="sayfa"):
        sayfa_basligi(
            "Oturumum", "BEAI’de kullanıcı hesabı yoktur. Bu sayfa yalnızca açık olan tarayıcı oturumunuza aittir."
        )
        yuklu = oturum_al().onizleme is not None
        metin = "Bu oturumda yüklü bir CV var." if yuklu else "Bu oturumda yüklü CV yok."
        etiket = durum_etiketi("CV yüklü", "vurgu") if yuklu else durum_etiketi("CV yok")
        st.html(kart_izgarasi([kart("CV Durumu", metin, simge="belge", etiket=etiket)]))
