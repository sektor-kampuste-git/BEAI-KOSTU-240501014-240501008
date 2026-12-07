"""Tema, navigasyon ve sayfaların ağsız testleri."""

import re
import tomllib
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

import pytest
from streamlit.testing.v1 import AppTest

from app import tema
from app.ekranlar import GUVENLIK_MADDELERI
from core.cv_analiz import cv_onizleme_hazirla
from core.cv_metin import MAX_DOSYA_BOYUTU
from core.cv_model import CVYapisi

KOK = Path(__file__).resolve().parent.parent
SAYFALAR = ["Ana Sayfa", "Analizler", "Kariyer Araçları", "Hakkımızda", "Oturumum"]
AYARLAR = tomllib.loads((KOK / ".streamlit" / "config.toml").read_text(encoding="utf-8"))


@pytest.fixture
def at():
    uygulama = AppTest.from_file(str(KOK / "app" / "main.py"), default_timeout=30).run()
    assert not uygulama.exception
    return uygulama


def baglantilar(at):
    return {b.proto.label: b for b in at.get("page_link")}


def ac(at, ad):
    """Menüdeki bağlantının gösterdiği sayfayı açar."""
    at._page_hash = baglantilar(at)[ad].proto.page_script_hash
    at.run()
    assert not at.exception
    return at


def html(at):
    return "".join(h.proto.body for h in at.get("html"))


def test_navigasyon_bes_sayfayi_gosterir_bildirim_zili_yoktur(at):
    assert list(baglantilar(at)) == SAYFALAR
    assert [b.proto.icon for b in at.get("page_link") if b.proto.icon] == [":material/account_circle:"]


@pytest.mark.parametrize("ad", SAYFALAR)
def test_her_sayfa_acilir_ve_menude_yalnizca_o_aktiftir(at, ad):
    ac(at, ad)
    (aktif,) = (kutu for kutu in at.get("flex_container") if kutu.proto.id.endswith("-aktif"))
    assert [b.proto.label for b in aktif.get("page_link")] == [ad]
    if ad == "Ana Sayfa":
        assert html(at).count("<h1>") == 1 and not at.title
    else:
        assert [t.value for t in at.title] == [ad]


def test_guvenlik_metinleri_onaylanan_haliyle_gosterilir(at):
    assert GUVENLIK_MADDELERI == (
        "E-posta ve telefon gibi belirli kişisel bilgiler otomatik maskelenir.",
        "Analiz, maskeli CV metnini onaylamanızdan sonra başlar.",
        "Onayladığınız maskeli metin yapay zekâ sağlayıcısına gönderilir.",
    )
    assert all(madde in html(at) for madde in GUVENLIK_MADDELERI)
    assert "paylaşılmaz" not in html(at)


def test_yukleme_alani_aciktir_ve_gercek_cv_icin_uyarir(at):
    (alan,) = at.file_uploader
    assert not alan.disabled and list(alan.proto.type) == [".pdf", ".docx"]
    assert "Gerçek CV yüklemeyin" in html(at) and "beai-durum" not in re.sub(r"<style>.*?</style>", "", html(at), flags=re.DOTALL)


def test_karsilama_butonu_yukleme_kartina_goturur(at):
    icerik = html(at)
    assert re.findall(r'<a [^>]*href="([^"]*)"', icerik) == ["#cv-yukle"]
    assert icerik.count('id="cv-yukle"') == 1


def test_karsilama_cizimi_metin_icermez_ve_ekran_okuyucudan_gizlidir(at):
    (cizim,) = re.findall(r'<div class="beai-cizim"(.*?)</section>', html(at), flags=re.DOTALL)
    ozellikler, icerik = cizim.split(">", 1)
    assert 'aria-hidden="true"' in ozellikler and not re.sub(r"<[^>]*>", "", icerik).strip()


@pytest.mark.parametrize("ad", SAYFALAR)
def test_yalnizca_sabit_erisilebilirlik_betigi_calisir(at, ad):
    """JavaScript izni yalnızca veri taşımayan sabit betiğe verilir; CV metni betiğe ulaşamaz."""
    at.session_state["beai_oturum"].cv_ayarla(cv_onizleme_hazirla("Beceriler: Python"))
    ac(at, ad)
    izinli = [h.proto.body for h in at.get("html") if h.proto.unsafe_allow_javascript]
    assert izinli == [tema._ERISILEBILIRLIK]
    assert not re.search(r"fetch|XMLHttp|WebSocket|sendBeacon|innerHTML|eval|cookie|Storage", izinli[0])


def test_erisilebilirlik_betigi_turkce_adlari_ve_aktif_sayfayi_tanimlar(at):
    betik = tema._ERISILEBILIRLIK
    for ozellik in ('"lang", "tr"', '"aria-current", "page"', '"aria-label", "Ana menü"', "İçeriğe geç"):
        assert ozellik in betik
    # Erişilebilir ad, CSS ile gösterilen düğme metniyle başlar; sesle kontrol bunu gerektirir.
    (gorunen,) = re.findall(r'button p::after \{ content: "([^"]+)"', tema._KURALLAR)
    assert f'"aria-label", "{gorunen}: ' in betik
    # Betiğin aradığı kutular sayfada gerçekten vardır.
    kutular = [kutu.proto.id for kutu in at.get("flex_container")]
    for anahtar in set(re.findall(r"\.st-key-(\w+)", betik)):
        assert any(kimlik.endswith(f"-{anahtar}") for kimlik in kutular)


def test_stil_etiketi_streamlit_tarafindan_silinmez():
    """`st.html`, içinde HTML etiketi başlangıcı geçen stil etiketlerini bütünüyle siler."""
    assert "<" not in tema._DEGISKENLER + tema._KURALLAR


def test_dalga_gecerli_bir_svg_gorselidir():
    veri = unquote(tema._dalga().removeprefix('url("data:image/svg+xml,').removesuffix('")'))
    assert len(ElementTree.fromstring(veri).findall(".//{*}polyline")) == 18


def test_dosya_siniri_arayuz_ayar_ve_backendde_aynidir(at):
    assert MAX_DOSYA_BOYUTU == 10 * 1024 * 1024
    assert at.file_uploader[0].proto.max_upload_size_mb == AYARLAR["server"]["maxUploadSize"] == 10


def test_sayfa_degisince_oturum_korunur(at):
    assert "yüklü CV yok" in html(ac(at, "Oturumum"))
    oturum = at.session_state["beai_oturum"]
    oturum.cv_ayarla(cv_onizleme_hazirla("Beceriler: Python"))
    ac(at, "Ana Sayfa")
    metin = html(ac(at, "Oturumum"))
    assert at.session_state["beai_oturum"] is oturum
    assert "yüklü bir CV var" in metin and "Python" not in metin


def test_hazir_olmayan_araclar_hazirlaniyor_olarak_gosterilir(at):
    icerik = html(ac(at, "Kariyer Araçları"))
    assert icerik.count('class="beai-kart"') == icerik.count(">Hazırlanıyor<") == 3
    assert "Mülakat" not in icerik and not at.button


@pytest.mark.parametrize("ad", SAYFALAR)
def test_sayfalarda_sahte_puan_ve_calismayan_islev_yoktur(at, ad):
    ac(at, ad)
    metin = re.sub(r"<style>.*?</style>", "", html(at), flags=re.DOTALL) + "".join(m.value for m in at.markdown)
    assert not re.search(r"%\s?\d|\d\s?%", metin)
    assert not any(ifade in metin for ifade in ("Tüm Analizler", "Karşılaştırma", "Verilerimi Sil"))
    assert not at.button


def test_analizler_yalnizca_modelin_cikardigi_bolumleri_tanitir(at):
    icerik = html(ac(at, "Analizler"))
    assert "Henüz analiz yok" in icerik and "puan vermez" in icerik
    # Kişisel bilgiler dışındaki her model bölümü bir tanıma karşılık gelir.
    assert icerik.count("<dt>") == len(CVYapisi.model_fields) - 1 == 6


def test_hakkimizda_guvenlik_adimlarini_ve_maskeleme_sinirini_gosterir(at):
    icerik = html(ac(at, "Hakkımızda"))
    yerler = [icerik.index(madde) for madde in GUVENLIK_MADDELERI]
    assert yerler == sorted(yerler) and "bütün kişisel bilgileri yakalamaz" in icerik


def test_oturumum_gercek_kullanim_bilgisini_gosterir(at, monkeypatch):
    monkeypatch.setenv("OTURUM_ISTEK_SINIRI", "7")
    at.session_state["beai_oturum"].kullanilan_istek = 2
    assert "7 yapay zekâ işleminden 2 tanesi" in html(ac(at, "Oturumum"))
    monkeypatch.setenv("OTURUM_ISTEK_SINIRI", "gecersiz")
    assert "Kullanım sınırı şu anda okunamıyor." in html(ac(at, "Oturumum"))
    assert at.session_state["beai_oturum"].kullanilan_istek == 2


@pytest.mark.parametrize("ad", SAYFALAR)
def test_gelistirme_notu_her_sayfada_bir_kez_gorunur(at, ad):
    assert html(ac(at, ad)).count("BEAI geliştirme aşamasındadır.") == 1


def test_tema_renkleri_streamlit_ayariyla_aynidir():
    assert {k: v for k, v in AYARLAR["theme"].items() if k.endswith("Color")} == {
        "primaryColor": tema.KOYU_MOR,
        "backgroundColor": tema.ZEMIN,
        "secondaryBackgroundColor": tema.BEYAZ,
        "textColor": tema.LACIVERT,
    }


def parlaklik(renk):
    kanallar = [int(renk[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (k / 12.92 if k <= 0.04045 else ((k + 0.055) / 1.055) ** 2.4 for k in kanallar)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize(
    "metin, zemin",
    [
        (tema.BEYAZ, tema.LACIVERT),
        (tema.BEYAZ, tema.ACIK_LACIVERT),
        (tema.ACIK_MOR, tema.LACIVERT),
        (tema.CAMGOBEGI, tema.LACIVERT),
        (tema.BEYAZ, tema.KOYU_MOR),
        (tema.LACIVERT, tema.ZEMIN),
        (tema.KOYU_MOR, tema.ZEMIN),
        (tema.KOYU_MOR, "#efedfc"),  # Vurgu etiketi: beyaz üstünde %12 mor
        (tema.KOYU_CAMGOBEGI, tema.ZEMIN),
        (tema.GRI_LACIVERT, tema.ZEMIN),
        (tema.HATA, tema.ZEMIN),
    ],
)
def test_metin_kontrasti_yeterlidir(metin, zemin):
    koyu, acik = sorted((parlaklik(metin), parlaklik(zemin)))
    assert (acik + 0.05) / (koyu + 0.05) >= 4.5


def test_yazi_tipi_yereldir_ve_lisansi_yanindadir(at):
    (font,) = AYARLAR["theme"]["fontFaces"]
    assert (KOK / font["url"]).read_bytes()[:4] == b"\x00\x01\x00\x00"
    assert "SIL Open Font License, Version 1.1" in (KOK / "app/static/OFL.txt").read_text(encoding="utf-8")
    # Sayfa, ziyaretçinin tarayıcısını dış sunuculara yönlendirmez; gömülü görsel (data:) serbesttir.
    assert not re.search(r"https?://|@import|url\((?!\"data:)", html(at))


def test_yayin_ayarlari_hata_ayrintisini_ve_istatistigi_kapatir():
    assert AYARLAR["client"]["showErrorDetails"] == "none"
    assert AYARLAR["browser"]["gatherUsageStats"] is False
