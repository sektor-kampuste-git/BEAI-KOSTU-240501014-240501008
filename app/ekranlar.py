"""BEAI sayfaları. Hazır olmayan işlevler hazır gibi gösterilmez."""

import streamlit as st

from app.oturum import oturum_al

GUVENLIK_MADDELERI = (
    "E-posta ve telefon gibi belirli kişisel bilgiler otomatik maskelenir.",
    "Analiz, maskeli CV metnini onaylamanızdan sonra başlar.",
    "Onayladığınız maskeli metin yapay zekâ sağlayıcısına gönderilir.",
)

_KARSILAMA = """
<section class="beai-karsilama">
  <div class="beai-karsilama-metin">
    <p class="beai-ust-baslik">KARİYERİNİZE VERİYLE YÖN VERİN</p>
    <h1><span>CV’nizi Analiz Edin,</span> <span>Potansiyelinizi Keşfedin.</span></h1>
    <p class="beai-aciklama">Yapay zekâ destekli analiz ile CV’nizin güçlü yönlerini görün, gelişim
    alanlarınızı belirleyin ve kariyer hedeflerinize daha emin adımlarla ilerleyin.</p>
    <p class="beai-ozellikler">Yetkinlik Analizi &nbsp;·&nbsp; Rol Uyum Skoru &nbsp;·&nbsp; Kişiselleştirilmiş Öneriler</p>
  </div>
  <div class="beai-gorsel"></div>
</section>
"""

_ADIMLAR = """
<section class="beai-adimlar">
  <h2>Nasıl Çalışır?</h2>
  <ol>
    <li><b>1</b><strong>CV’nizi Yükleyin.</strong><p>Dosyanızı güvenle aktarın.</p></li>
    <li><b>2</b><strong>Analiz Edin.</strong><p>Yapay zekâ ile detaylı bir değerlendirme alın.</p></li>
    <li><b>3</b><strong>Geliştirin.</strong><p>Kişiselleştirilmiş önerilerle CV’nizi güçlendirin.</p></li>
  </ol>
</section>
<footer class="beai-alt">BEAI geliştirme aşamasındadır. Sonuçlar yapay zekâ tarafından üretilir; son karar size aittir.</footer>
"""


def ana_sayfa() -> None:
    st.html(_KARSILAMA)
    with st.container(key="icerik"):
        sol, sag = st.columns([3, 2], gap="large")
        with sol, st.container(key="yukleme"):
            st.html(
                '<h2>CV’nizi Yükleyin</h2><p class="beai-not">PDF veya DOCX formatında, maksimum 10 MB.</p>'
            )
            st.file_uploader(
                "CV dosyası", type=["pdf", "docx"], max_upload_size=10, key="cv_dosyasi",
                disabled=True, label_visibility="collapsed",
            )  # fmt: skip
            st.html('<p class="beai-not">Dosya yükleme henüz açık değil.</p>')
        with sag:
            maddeler = "".join(f"<li>{madde}</li>" for madde in GUVENLIK_MADDELERI)
            st.html(f'<div class="beai-guvenlik"><h2>Verileriniz Güvende</h2><ul>{maddeler}</ul></div>')
    st.html(_ADIMLAR)


def analizler() -> None:
    with st.container(key="sayfa"):
        st.title("Analizler")
        st.write("Henüz analiz yok. CV yükleme açıldığında sonuçlarınız burada görünecek.")


def kariyer_araclari() -> None:
    with st.container(key="sayfa"):
        st.title("Kariyer Araçları")
        st.write("İlan eşleştirme, uyum skoru ve CV önerileri hazırlanıyor. Bu araçlar henüz kullanılamaz.")


def hakkimizda() -> None:
    with st.container(key="sayfa"):
        st.title("Hakkımızda")
        st.write(
            "BEAI, adayların Türkçe CV’lerini iş ilanlarıyla karşılaştırmasına yardımcı olmayı hedefleyen "
            "bir öğrenci projesidir. İşe alım kararı vermez ve sizin adınıza başvuru yapmaz."
        )
        st.subheader("Yapay zekâ ve verileriniz")
        st.markdown("\n".join(f"- {madde}" for madde in GUVENLIK_MADDELERI))
        st.write(
            "Otomatik maskeleme bütün kişisel bilgileri yakalamaz; ad ve açık adres gibi bilgiler metinde "
            "kalabilir. Yapay zekâ hata yapabilir; son karar size aittir."
        )


def oturumum() -> None:
    with st.container(key="sayfa"):
        st.title("Oturumum")
        st.write("BEAI’de kullanıcı hesabı yoktur. Bu sayfa yalnızca açık olan tarayıcı oturumunuza aittir.")
        yuklu = oturum_al().onizleme is not None
        st.write("Bu oturumda yüklü bir CV var." if yuklu else "Bu oturumda yüklü CV yok.")
