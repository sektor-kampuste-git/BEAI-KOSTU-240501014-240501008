"""BEAI sayfaları. Hazır olmayan işlevler hazır gibi gösterilmez."""

from collections.abc import Iterator
from contextlib import contextmanager

import streamlit as st

from app.bilesenler import (
    adim_listesi,
    akis_paneli,
    alt_bilgi,
    bilgi_kutusu,
    bos_durum,
    durum_etiketi,
    iki_sutun,
    kart,
    kart_izgarasi,
    onay_listesi,
    satir,
    satir_listesi,
    sayfa_basligi,
    simgeli_baslik,
    tanim_paneli,
)
from app.oturum import oturum_al, sinirlari_yukle
from core.llm import LLMYapilandirmaHatasi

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
# `CVYapisi` modelindeki bölümler; analiz yalnızca bunları çıkarır.
_ANALIZ_BOLUMLERI = (
    ("İş deneyimi", "Kurum, pozisyon, tarih ve açıklama"),
    ("Eğitim", "Kurum, program, derece ve tarih"),
    ("Teknik beceriler", "Beceri adı ve CV’de yazıyorsa seviyesi"),
    ("Projeler", "Proje adı, açıklaması ve teknolojileri"),
    ("Sertifikalar", "Sertifika adı, veren kurum ve tarih"),
    ("Yabancı diller", "Dil ve CV’de yazıyorsa seviyesi"),
)
_ARACLAR = (
    (
        "İş Eşleştirme",
        "CV’nize uygun ilanları bulmanıza yardımcı olacak.",
        "canta",
        ("Örnek ilanlar arasında arama", "Kendi bulduğunuz ilanın metnini ekleme"),
    ),
    (
        "Rol Uyum Skoru",
        "Seçtiğiniz ilanın gereksinimlerini CV’nizle karşılaştıracak.",
        "hedef",
        ("Karşılanan, eksik ve belirsiz gereksinimler", "Sonuçların CV ve ilandaki dayanağı"),
    ),
    (
        "CV Önerileri",
        "Seçtiğiniz ilana göre CV’niz için öneriler sunacak.",
        "grafik",
        ("Her öneriyi kabul etme, düzeltme veya reddetme", "Onayladığınız önerilerle başvuru paketi"),
    ),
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


@contextmanager
def _sayfa(baslik: str, aciklama: str) -> Iterator[None]:
    with st.container(key="sayfa"):
        sayfa_basligi(baslik, aciklama)
        yield
    st.html(alt_bilgi(_GELISTIRME_NOTU))


def analizler() -> None:
    with _sayfa("Analizler", "Bu oturumda yüklediğiniz CV’nin analiz sonucu."):
        st.html(
            iki_sutun(
                bos_durum("Henüz analiz yok", "CV yükleme açıldığında sonuçlarınız burada görünecek.", simge="belge"),
                tanim_paneli("Analizde neler yer alacak?", _ANALIZ_BOLUMLERI),
            )
            + bilgi_kutusu(
                "CV analizi puan vermez; CV’nizde yazan bilgileri düzenler. Uyum skoru yalnızca seçtiğiniz bir "
                "ilanla karşılaştırma yapıldığında hesaplanacak."
            )
        )


def kariyer_araclari() -> None:
    with _sayfa("Kariyer Araçları", "Bu araçlar hazırlanıyor ve henüz kullanılamaz."):
        etiket = durum_etiketi("Hazırlanıyor", "vurgu")
        st.html(
            kart_izgarasi(
                kart(ad, metin, simge=simge, maddeler=maddeler, etiket=etiket)
                for ad, metin, simge, maddeler in _ARACLAR
            )
            + bilgi_kutusu("Araçlar, CV analizinizin tamamlanmasından sonra sırayla kullanılacak.")
        )


def hakkimizda() -> None:
    with _sayfa("Hakkımızda", "BEAI’nin amacı, yapay zekâ kullanımı ve verileriniz."):
        st.html(
            iki_sutun(
                tanim_paneli(
                    "BEAI nedir?",
                    (
                        (
                            "Amacımız",
                            "BEAI, adayların Türkçe CV’lerini iş ilanlarıyla karşılaştırmasına yardımcı olmayı "
                            "hedefleyen bir öğrenci projesidir.",
                        ),
                        ("Yapmadıklarımız", "İşe alım kararı vermez ve sizin adınıza başvuru yapmaz."),
                        ("Yapay zekânın rolü", "Yapay zekâ hata yapabilir; son karar size aittir."),
                    ),
                ),
                akis_paneli("CV’nizin izlediği yol", GUVENLIK_MADDELERI),
            )
            + bilgi_kutusu(
                "Otomatik maskeleme bütün kişisel bilgileri yakalamaz; ad ve açık adres gibi bilgiler metinde "
                "kalabilir. Onaylamadan önce maskeli metni dikkatle inceleyin."
            )
        )


def _kullanim_metni(kullanilan: int) -> str:
    try:
        sinir = sinirlari_yukle().oturum
    except LLMYapilandirmaHatasi:
        return "Kullanım sınırı şu anda okunamıyor."
    return f"Bu oturumda {sinir} yapay zekâ işleminden {kullanilan} tanesi kullanıldı."


def oturumum() -> None:
    with _sayfa(
        "Oturumum", "BEAI’de kullanıcı hesabı yoktur. Bu sayfa yalnızca açık olan tarayıcı oturumunuza aittir."
    ):
        oturum = oturum_al()
        yuklu = oturum.onizleme is not None
        st.html(
            satir_listesi(
                (
                    satir(
                        "CV Durumu",
                        "Bu oturumda yüklü bir CV var." if yuklu else "Bu oturumda yüklü CV yok.",
                        simge="belge",
                        etiket=durum_etiketi("CV yüklü", "vurgu") if yuklu else durum_etiketi("CV yok"),
                    ),
                    satir("Kullanım Bilgisi", _kullanim_metni(oturum.kullanilan_istek), simge="islem"),
                    satir(
                        "Verileriniz",
                        "Bilgileriniz veritabanına yazılmaz, yalnızca bu oturumun belleğinde tutulur. Sayfayı "
                        "yenilerseniz yeni ve boş bir oturum başlar.",
                        simge="kalkan",
                    ),
                )
            )
        )
