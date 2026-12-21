"""BEAI sayfaları. Hazır olmayan işlevler hazır gibi gösterilmez."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from html import escape

import streamlit as st

from app.bilesenler import (
    adim_listesi,
    akis_paneli,
    alt_bilgi,
    Html,
    bilgi_kutusu,
    bos_durum,
    durum_etiketi,
    ikon,
    iki_sutun,
    onay_listesi,
    satir,
    satir_listesi,
    sayfa_basligi,
    simgeli_baslik,
    tanim_paneli,
)
from app.akis import (
    ARAMA_SINIRI,
    BILGILENDIRME_SURUMU,
    BILGILENDIRME_TASLAK_NOTU,
    GEREKSINIM_GOSTERILEMEDI,
    HAZIR_GEREKSINIM_YOK,
    MANUEL_ACIKLAMA_SINIRI,
    MANUEL_ALAN_SINIRI,
    ONERI_UYUM_YOK,
    UYUM_ANALIZ_YOK,
    UYUM_GEREKSINIM_YOK,
    UYUM_ILAN_YOK,
    AnalizGorunumu,
    AnalizTakibi,
    aktarim_bilgilendirmesi,
    analiz_gorunumu,
    analiz_takibi_al,
    analizi_baslat,
    ilan_ara,
    ilan_gorunumu,
    ilan_sec,
    manuel_ilan_ekle,
    oneri_gorunumu,
    oneri_karari,
    onerileri_uret,
    oturum_verilerini_sil,
    paket_gorunumu,
    paket_olustur,
    paket_taslagi,
    uyum_gorunumu,
    uyum_hesapla,
)
from app.oturum import Oturum, OturumHatasi, oturum_al, saglayici_adlarini_oku, sinirlari_yukle
from app.yukleme import YuklemeTakibi, dosyayi_isle, yukleme_takibi_al
from core.basvuru_paketi import BasvuruPaketi, PaketTaslagi, paket_metni
from core.cv_analiz import CVCikarimSonucu, CVGuvenlikHatasi, CVOnizleme, cv_onizleme_hazirla
from core.cv_oneri import CVOnerisi, Karar, OneriSonucu
from core.kullanim import maliyet_ozeti
from core.llm import LLMHatasi, LLMYapilandirmaHatasi
from core.uyum_skoru import KAPSAM_UYARISI, UyumSonucu

GUVENLIK_MADDELERI = (
    "E-posta ve telefon gibi belirli kişisel bilgiler otomatik maskelenir.",
    "Analiz, maskeli CV metnini onaylamanız ve veri aktarımına açıkça izin vermenizden sonra başlar.",
    "Onayladığınız maskeli metin, size gösterilen yapay zekâ sağlayıcılarına gönderilir.",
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
    ("Analiz Edin.", "Maskeli metni onaylayın; yapay zekâ bilgileri bölümlere ayırsın."),
    ("Geliştirin.", "Örnek ilanla uyumunuzu görün, önerileri kabul edin veya reddedin."),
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
_GELISTIRME_NOTU = (
    "BEAI geliştirme aşamasındadır. CV analizi yapay zekâ ile, uyum puanı ve öneriler sabit kurallarla üretilir; "
    "ikisi de hatalı olabilir. Son karar size aittir."
)


@st.fragment(run_every=1)
def _okumayi_bekle(takip: YuklemeTakibi) -> None:
    """Kullanıcı okuma sürerken sayfadan ayrılıp dönerse, okuma bitince sayfayı yeniler."""
    if takip.durum != "suruyor":
        st.rerun()


def _durum_kutusu(metin: str, tur: str) -> Html:
    hata = tur == "hata"
    return Html(
        f'<div class="beai-durum beai-durum-{tur}" role="{"alert" if hata else "status"}">'
        f"{ikon('bilgi' if hata else 'onay')}<p>{escape(metin)}</p></div>"
    )


def _yukleme_durumu(takip: YuklemeTakibi, cv_var: bool) -> None:
    if takip.durum == "suruyor":
        st.html('<div class="beai-durum" role="status"><p>CV’niz okunuyor…</p></div>')
        _okumayi_bekle(takip)
    elif takip.durum == "hata":
        korunan = " Önceki CV’niz korunuyor." if cv_var else ""
        st.html(_durum_kutusu(f"{takip.hata}{korunan}", "hata"))
    elif cv_var:
        st.html(
            _durum_kutusu("CV’niz okundu ve maskelendi; yapay zekâya gönderilmedi. Sıradaki adım incelemeniz.", "tamam")
        )
    if cv_var and takip.durum != "suruyor":
        with st.container(key="incele"):
            st.page_link(
                st.Page(analizler, title="Analizler", url_path="analizler"),
                label="Maskeli metni incele",
                icon=":material/arrow_forward:",
            )


def _yukleme_alani() -> None:
    oturum, takip = oturum_al(), yukleme_takibi_al()
    anahtar = takip.anahtar
    dosya = st.file_uploader(
        "CV dosyası", type=["pdf", "docx"], max_upload_size=10, key=anahtar, label_visibility="collapsed"
    )
    if dosya is not None:
        with st.spinner("CV’niz okunuyor…"):
            dosyayi_isle(dosya, anahtar, oturum, takip)
        # Dosya adını da taşıyan widget durumu, yeni alan çizilmeden silinir.
        del dosya
        st.session_state.pop(anahtar, None)
        st.rerun()
    _yukleme_durumu(takip, oturum.onizleme is not None)


def ana_sayfa() -> None:
    st.html(_KARSILAMA)
    with st.container(key="icerik"), st.container(key="panel"):
        sol, sag = st.columns(2, gap="large")
        with sol, st.container(key="yukleme"):
            st.html(
                f'<div id="cv-yukle">{simgeli_baslik("CV’nizi Yükleyin", simge="yukle")}</div>'
                '<p class="beai-not">PDF veya DOCX formatında, maksimum 10 MB.</p>'
            )
            _yukleme_alani()
            st.html(
                '<p class="beai-not"><strong>Gerçek CV yüklemeyin, örnek bir CV kullanın.</strong> '
                "Ad ve açık adres gibi bilgiler maskelenmeden kalabilir.</p>"
            )
        with sag, st.container(key="guvenlik"):
            st.html(simgeli_baslik("Verileriniz Güvende", simge="kalkan") + onay_listesi(GUVENLIK_MADDELERI))
    st.html(adim_listesi("Nasıl Çalışır?", _ADIMLAR) + alt_bilgi(_GELISTIRME_NOTU))


@contextmanager
def _sayfa(baslik: str, aciklama: str) -> Iterator[None]:
    with st.container(key="sayfa"):
        sayfa_basligi(baslik, aciklama)
        yield
    st.html(alt_bilgi(_GELISTIRME_NOTU))


_MESAJ_ANAHTARI = "beai_inceleme_mesaji"
_IFADE_ANAHTARI = "ek_ifade"


# Aşağıdaki işlemler, düğmenin çizildiği andaki metnin özetiyle çağrılır. Ekran eskiyse oturum reddeder.


def _onayla(oturum: Oturum, onizleme: CVOnizleme) -> None:
    try:
        # Aynı metin yeniden yüklendiyse özet değişmez; eski ekranın onayı nesne kimliğiyle ayırt edilir.
        if oturum.onizleme is not onizleme:
            raise OturumHatasi("Ekrandaki metin güncel CV'ye ait değil. Lütfen yeniden inceleyin.")
        # Boş veya güvenlik taramasından geçmeyen metin onaylanamaz.
        if cv_onizleme_hazirla(onizleme.maskeli_metin) != onizleme:
            raise CVGuvenlikHatasi("Metin yeniden hazırlanmalı. Lütfen CV’nizi yeniden yükleyin.")
        oturum.cv_onayla(onizleme.ozet)
    except (OturumHatasi, CVGuvenlikHatasi) as hata:
        st.session_state[_MESAJ_ANAHTARI] = (str(hata), "hata")


def _reddet(oturum: Oturum, onizleme: CVOnizleme) -> None:
    try:
        oturum.cv_degistir(onizleme.ozet, None)
        mesaj = ("CV’niz oturumdan kaldırıldı. Yapay zekâya gönderilmedi.", "tamam")
    except OturumHatasi as hata:
        mesaj = (str(hata), "hata")
    st.session_state[_MESAJ_ANAHTARI] = mesaj


def _ifade_gizle(oturum: Oturum, onizleme: CVOnizleme) -> None:
    ifade = st.session_state.get(_IFADE_ANAHTARI) or ""
    st.session_state[_IFADE_ANAHTARI] = ""  # Yazılan ifade kişisel veri olabilir; saklanmaz.
    try:
        yeni = cv_onizleme_hazirla(onizleme.maskeli_metin, [ifade])
        if yeni == onizleme:
            mesaj = ("Bu ifade metinde tam sözcük olarak bulunamadı. Metindeki yazımıyla deneyin.", "hata")
        else:
            oturum.cv_degistir(onizleme.ozet, yeni)
            mesaj = ("İfade gizlendi. Güncel metni inceleyip onaylayın.", "tamam")
    except (OturumHatasi, CVGuvenlikHatasi) as hata:
        mesaj = (str(hata), "hata")
    st.session_state[_MESAJ_ANAHTARI] = mesaj


def _inceleme_mesaji() -> None:
    mesaj = st.session_state.pop(_MESAJ_ANAHTARI, None)
    if mesaj is not None:
        st.html(_durum_kutusu(*mesaj))


def _maskeli_metin(metin: str) -> Html:
    """Metni değiştirmeden gösterir.

    `st.html` gövdedeki girintileri ve boş satırları düzenler; satır sonları bu yüzden kodlanır.
    """
    govde = escape(metin).replace("\n", "&#10;")
    return Html(f'<div class="beai-metin" role="region" aria-label="Maskeli CV metni" tabindex="0">{govde}</div>')


_YAPILANDIRMA_YOK = "Yapay zekâ sağlayıcısı yapılandırılmamış; analiz şu anda başlatılamaz."
_ANALIZ_HATASI = "Analiz tamamlanamadı. Lütfen yeniden deneyin."
_NEDEN_ADLARI = {
    "dayanaksiz": "CV metninde dayanağı bulunamadı",
    "baska_kayit": "CV’de başka bir kayda ait",
    "belirsiz": "hangi kayda ait olduğu belirsiz",
    "olumsuz": "CV’de olumsuz anlamda geçiyor",
    "sinirlayici": "CV’deki bir kısıt değerden düşürülmüştü",
    "tamamlanmamis": "tamamlanmamış kurs veya sertifikada geçiyor",
    "talimat": "yalnızca CV içindeki bir talimatta geçiyor",
    "bicim": "biçimlendirme veya bağlantı içeriyor",
    "kisaltildi": "yalnızca CV’de dayanağı olan kısmı bırakıldı",
}


def _izin_ver(oturum: Oturum, onizleme: CVOnizleme, saglayicilar: tuple[str, ...]) -> None:
    """Kullanıcının ekranda gördüğü metin ve sağlayıcılar için izin kaydeder."""
    try:
        if oturum.onizleme is not onizleme:
            raise OturumHatasi("Ekrandaki metin güncel CV'ye ait değil. Lütfen yeniden inceleyin.")
        oturum.aktarim_izni_ver(onizleme.ozet, BILGILENDIRME_SURUMU, saglayicilar)
        st.session_state[_MESAJ_ANAHTARI] = ("Veri aktarımına izin verdiniz. Analizi başlatabilirsiniz.", "tamam")
    except OturumHatasi as hata:
        st.session_state[_MESAJ_ANAHTARI] = (str(hata), "hata")


def _izni_geri_cek(oturum: Oturum) -> None:
    oturum.aktarim_iznini_geri_cek()
    st.session_state[_MESAJ_ANAHTARI] = (
        "Aktarım izniniz geri çekildi. Süren analiz durduruldu ve analiz sonucu silindi.", "tamam"
    )


def _analizi_calistir(oturum: Oturum, takip: AnalizTakibi) -> None:
    """Analizi yalnızca `analizi_baslat` ile başlatır; mesajlar CV içeriği veya anahtar taşımaz."""
    try:
        analizi_baslat(oturum, takip)
        return
    except LLMYapilandirmaHatasi:
        mesaj = _YAPILANDIRMA_YOK
    except (OturumHatasi, LLMHatasi, CVGuvenlikHatasi) as hata:
        mesaj = str(hata)  # Bu türlerin mesajları CV içeriği taşımaz.
    except Exception:
        mesaj = _ANALIZ_HATASI
    # Analiz sırasında oluşan hata takipte kayıtlıdır ve durum alanında gösterilir; ikinci kez yazılmaz.
    if analiz_gorunumu(oturum, takip).hata != mesaj:
        st.session_state[_MESAJ_ANAHTARI] = (mesaj, "hata")


def _liste(ogeler: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{oge}</li>" for oge in ogeler) + "</ul>"


def _aktarim_izni(oturum: Oturum, onizleme: CVOnizleme) -> bool:
    """Sağlayıcıları ve bilgilendirmeyi gösterir; güncel izin varsa True döner. İstemci oluşturmaz."""
    try:
        saglayicilar = saglayici_adlarini_oku()
    except LLMYapilandirmaHatasi:
        st.html(_durum_kutusu(_YAPILANDIRMA_YOK, "hata"))
        return False
    izin = oturum.aktarim_izni
    izinli = (
        izin is not None and izin.onay is oturum.cv_onayi and izin.onizleme_ozeti == onizleme.ozet
        and izin.metin_surumu == BILGILENDIRME_SURUMU and izin.saglayicilar == saglayicilar
    )  # fmt: skip
    st.html(
        '<section class="beai-aktarim" aria-label="Veri aktarımı bilgilendirmesi">'
        "<h3>Veri aktarımı</h3>"
        f'<p class="beai-not"><strong>Yapay zekâ sağlayıcıları:</strong> {escape(", ".join(saglayicilar))}</p>'
        + _liste([escape(m) for m in aktarim_bilgilendirmesi(saglayicilar)])
        + f'<p class="beai-not">{escape(BILGILENDIRME_TASLAK_NOTU)}</p></section>'
    )
    if izinli:
        st.html(_durum_kutusu(f"Veri aktarımına izin verdiniz: {', '.join(saglayicilar)}.", "tamam"))
        return True
    if izin is not None:
        st.html(_durum_kutusu("Sağlayıcı bilgileri değişti. Güncel bilgileri okuyup yeniden izin verin.", "hata"))
    # Anahtar yüklemeye, metne ve bilgilendirmeye bağlıdır; biri değişince işaret kalkar.
    izin_isareti = st.checkbox(
        "Bilgilendirmeyi okudum. Onayladığım maskeli CV metninin yukarıdaki sağlayıcılara aktarılmasına "
        "açıkça izin veriyorum.",
        key=f"aktarim_{oturum.yukleme_sayisi}_{onizleme.ozet}_{BILGILENDIRME_SURUMU}_{'|'.join(saglayicilar)}",
    )
    st.button(
        "Aktarım İzni Ver", disabled=not izin_isareti, on_click=_izin_ver, args=(oturum, onizleme, saglayicilar)
    )
    return False


def _tarih(deger) -> str:
    if deger is None:
        return ""
    # Doğrulama yazmayan ay ve günü atar; yalnızca yılı yazan tarih yıl olarak gösterilir.
    return str(deger.year) if (deger.month, deger.day) == (1, 1) else f"{deger.month:02d}.{deger.year}"


def _aralik(bas, bit) -> str:
    metin = " – ".join(t for t in (_tarih(bas), _tarih(bit)) if t)
    return f" ({metin})" if metin else ""


def _analiz_sonucu(cikarim: CVCikarimSonucu) -> Html:
    """Doğrulanmış CV bölümleri. Bütün değerler model çıktısıdır ve kaçışlanarak yazılır; puan gösterilmez."""
    cv = cikarim.cv
    e = lambda deger: escape(deger or "")  # noqa: E731

    def bolum(baslik: str, ogeler: list[str]) -> str:
        govde = _liste(ogeler) if ogeler else '<p class="beai-not">Bu bölüm için doğrulanmış bilgi bulunamadı.</p>'
        return f"<section><h3>{baslik}</h3>{govde}</section>"

    egitim = [
        " · ".join(x for x in (e(k.kurum), e(k.program), e(k.derece)) if x)
        + _aralik(k.baslangic_tarihi, k.bitis_tarihi)
        + (" <strong>(tamamlanmamış)</strong>" if sira in cikarim.tamamlanmamis_egitimler else "")
        for sira, k in enumerate(cv.egitim_bilgileri)
    ]
    isler = [
        " · ".join(x for x in (e(k.pozisyon), e(k.kurum)) if x) + _aralik(k.baslangic_tarihi, k.bitis_tarihi)
        + (f"<br>{e(k.aciklama)}" if k.aciklama else "")
        for k in cv.is_deneyimleri
    ]
    beceriler = [e(b.ad) + (f" ({e(b.seviye)})" if b.seviye else "") for b in cv.teknik_beceriler]
    projeler = [
        e(p.ad) + _aralik(p.baslangic_tarihi, p.bitis_tarihi) + (f"<br>{e(p.aciklama)}" if p.aciklama else "")
        + (f"<br>Teknolojiler: {', '.join(e(t) for t in p.teknolojiler)}" if p.teknolojiler else "")
        for p in cv.projeler
    ]
    sertifikalar = [
        " · ".join(x for x in (e(s.ad), e(s.veren_kurum)) if x) + _aralik(s.verilis_tarihi, s.gecerlilik_tarihi)
        for s in cv.sertifikalar
    ]
    diller = [e(d.dil) + (f" ({e(d.seviye)})" if d.seviye else "") for d in cv.yabanci_diller]
    nedenler: dict[str, int] = {}
    for neden in cikarim.nedenler.values():
        nedenler[neden] = nedenler.get(neden, 0) + 1
    dogrulama = (
        f'<p class="beai-not">CV metninde doğrulanamayan {len(cikarim.dogrulanamayan_alanlar)} alan sonuçlara '
        "alınmadı veya kısaltıldı:</p>"
        + _liste([f"{escape(_NEDEN_ADLARI.get(n, n))}: {adet}" for n, adet in sorted(nedenler.items())])
        if cikarim.dogrulanamayan_alanlar
        else '<p class="beai-not">Gösterilen bütün bilgilerin CV metninde dayanağı bulundu.</p>'
    )
    return Html(
        '<div class="beai-sonuc" role="region" aria-label="Analiz sonucu">'
        + bolum("Eğitim bilgileri", egitim) + bolum("İş deneyimleri", isler)
        + bolum("Teknik beceriler", beceriler) + bolum("Projeler", projeler)
        + bolum("Sertifikalar", sertifikalar) + bolum("Yabancı diller", diller)
        + f"<section><h3>Kaynak doğrulama</h3>{dogrulama}</section>"
        + '<p class="beai-not">Sonuçlar yapay zekâ tarafından çıkarıldı ve CV metniyle karşılaştırıldı; '
        "hatalı olabilir. Lütfen kontrol edin.</p></div>"
    )


@st.fragment(run_every=1)
def _analizi_bekle(oturum: Oturum, takip: AnalizTakibi) -> None:
    """Analiz başka bir çalıştırmada sürüyorsa, bitince sayfayı yeniler."""
    if analiz_gorunumu(oturum, takip).durum != "suruyor":
        st.rerun()


def _analiz_durumu(oturum: Oturum, takip: AnalizTakibi, gorunum: AnalizGorunumu) -> None:
    if gorunum.durum == "hazir":
        st.html(_durum_kutusu("Analize hazır. Başlattığınızda yalnızca onaylı maskeli metin gönderilir.", "tamam"))
    elif gorunum.durum == "suruyor":
        st.html('<div class="beai-durum" role="status"><p>Analiz sürüyor…</p></div>')
        _analizi_bekle(oturum, takip)
    elif gorunum.durum == "hata":
        st.html(_durum_kutusu(gorunum.hata or _ANALIZ_HATASI, "hata"))
    elif gorunum.durum == "tamamlandi" and gorunum.cikarim is not None:
        st.html(_durum_kutusu("Analiz tamamlandı. Sonuçları kontrol edin.", "tamam"))
        st.html(_analiz_sonucu(gorunum.cikarim))
        with st.container(key="sonraki"):
            st.page_link(
                st.Page(kariyer_araclari, title="Kariyer Araçları", url_path="kariyer-araclari"),
                label="İlan seç ve uyumunu gör",
                icon=":material/arrow_forward:",
            )


def _inceleme(oturum: Oturum, onizleme: CVOnizleme) -> None:
    onay = oturum.cv_onayi
    onayli = onay is not None and onay.onizleme_ozeti == onizleme.ozet
    takip = analiz_takibi_al()
    etiket = durum_etiketi("Onaylandı", "vurgu") if onayli else durum_etiketi("Onay bekliyor")
    with st.container(key="inceleme"):
        st.html(
            f'<div class="beai-inceleme-baslik"><h2>Maskeli CV metni</h2>{etiket}</div>'
            '<p class="beai-not"><strong>Otomatik maskeleme bütün kişisel bilgileri yakalamaz.</strong> Ad, açık adres '
            "veya doğum yılı gibi bilgiler kalmış olabilir. Metnin tamamını okuyun.</p>"
            + _maskeli_metin(onizleme.maskeli_metin)
        )
        with st.form("gizle", clear_on_submit=True, border=False):
            st.text_input(
                "Gizlemek istediğiniz ifade", key=_IFADE_ANAHTARI, max_chars=100, autocomplete="off",
                placeholder="Örneğin metinde kalan adınız",
            )  # fmt: skip
            st.form_submit_button("İfadeyi Gizle", on_click=_ifade_gizle, args=(oturum, onizleme))
        baslat = izinli = False
        if onayli:
            gorunum = analiz_gorunumu(oturum, takip)
            if gorunum.durum == "izin_bekliyor" and gorunum.hata is not None:
                st.html(_durum_kutusu(gorunum.hata, "hata"))  # Eski izin geri çekildi; nedeni gösterilir.
            elif gorunum.durum in ("izin_bekliyor", "hazir"):
                st.html(_durum_kutusu("Metni onayladınız. Henüz yapay zekâya gönderilmedi.", "tamam"))
            izinli = _aktarim_izni(oturum, onizleme)
        else:
            # Anahtar yüklemeye ve metne bağlıdır; biri değişince işaret kalkar.
            incelendi = st.checkbox(
                "Metnin tamamını inceledim.", key=f"incelendi_{oturum.yukleme_sayisi}_{onizleme.ozet}"
            )
        with st.container(key="islemler", horizontal=True, vertical_alignment="center"):
            if onayli:
                # Onay tek başına yetmez: düğme yalnızca güncel aktarım izniyle açılır.
                baslat = st.button(
                    "Analizi Başlat", type="primary",
                    disabled=not izinli or gorunum.durum in ("suruyor", "tamamlandi"),
                )  # fmt: skip
                # Geçersiz sayılan izin de oturumda durdukça geri çekilebilmelidir.
                if izinli or oturum.aktarim_izni is not None:
                    st.button("Aktarım İznini Geri Çek", on_click=_izni_geri_cek, args=(oturum,))
                st.button("Onayı Geri Al", on_click=oturum.cv_onayini_geri_al)
            else:
                st.button(
                    "Onayla", type="primary", disabled=not incelendi, on_click=_onayla, args=(oturum, onizleme)
                )
            st.button("Reddet ve CV’yi Kaldır", on_click=_reddet, args=(oturum, onizleme))
        if baslat:
            with st.spinner("Analiz sürüyor…"):
                _analizi_calistir(oturum, takip)
            st.rerun()
        if onayli and izinli:
            _analiz_durumu(oturum, takip, analiz_gorunumu(oturum, takip))


def analizler() -> None:
    oturum = oturum_al()
    onizleme = oturum.onizleme
    if onizleme is not None:
        with _sayfa("Analizler", "Maskeli metni inceleyin. Onaylamadığınız metin yapay zekâya gönderilmez."):
            _inceleme_mesaji()
            _inceleme(oturum, onizleme)
        return
    with _sayfa("Analizler", "Bu oturumda yüklediğiniz CV’nin analiz sonucu."):
        _inceleme_mesaji()
        st.html(
            iki_sutun(
                bos_durum("Henüz analiz yok", "Ana sayfadan örnek bir CV yükleyin. Maskeli metni burada inceleyip onaylayabilirsiniz.", simge="belge"),
                tanim_paneli("Analizde neler yer alacak?", _ANALIZ_BOLUMLERI),
            )
            + bilgi_kutusu(
                "CV analizi puan vermez; CV’nizde yazan bilgileri düzenler. Uyum puanı, Kariyer Araçları sayfasında "
                "seçtiğiniz örnek ilanla karşılaştırma yapıldığında hesaplanır."
            )
        )


_ILAN_MESAJI = "beai_ilan_mesaji"
_SORGU = "beai_ilan_sorgusu"
_SONUCLAR = "beai_ilan_sonuclari"
_MANUEL_ALANLAR = ("manuel_baslik", "manuel_sirket", "manuel_pozisyon", "manuel_aciklama")


def _ilan_mesaji(metin: str, tur: str) -> None:
    st.session_state[_ILAN_MESAJI] = (metin, tur)


def _ilan_aramasi_yap() -> None:
    """Yalnızca kullanıcının yazdığı sorguyla yerel arama yapar; sorgu CV'den üretilmez."""
    try:
        st.session_state[_SONUCLAR] = ilan_ara(st.session_state.get(_SORGU, ""))
    except OturumHatasi as hata:
        st.session_state.pop(_SONUCLAR, None)
        _ilan_mesaji(str(hata), "hata")
    except Exception:
        st.session_state.pop(_SONUCLAR, None)
        _ilan_mesaji("İlan araması tamamlanamadı. Lütfen yeniden deneyin.", "hata")


def _ilan_sec(oturum: Oturum, ilan_id: str) -> None:
    try:
        ilan_sec(oturum, ilan_id)
    except OturumHatasi as hata:
        _ilan_mesaji(str(hata), "hata")


def _manuel_ilan_ekle(oturum: Oturum) -> None:
    baslik, sirket, pozisyon, aciklama = (st.session_state.get(ad, "") for ad in _MANUEL_ALANLAR)
    try:
        manuel_ilan_ekle(oturum, baslik=baslik, sirket=sirket, pozisyon=pozisyon, aciklama=aciklama)
    except OturumHatasi as hata:
        _ilan_mesaji(str(hata), "hata")
        return
    except Exception:
        _ilan_mesaji("İlan kaydedilemedi. Lütfen yeniden deneyin.", "hata")
        return
    for ad in _MANUEL_ALANLAR:  # Girilen metin kaydedildi; form alanlarında bırakılmaz.
        st.session_state[ad] = ""
    _ilan_mesaji("İlanınız eklendi ve seçildi. İletişim bilgileri otomatik maskelendi.", "tamam")


def _ilan_bilgisi(ilan) -> str:
    kaynak = "Örnek ilan" if ilan.kaynak == "sentetik" else "Sizin eklediğiniz ilan"
    parcalar = [ilan.sirket, ilan.sehir, ilan.calisma_sekli, kaynak]
    return " · ".join(escape(p) for p in parcalar if p)


def _ozet(metin: str, sinir: int = 280) -> str:
    metin = " ".join(metin.split())
    return metin if len(metin) <= sinir else metin[: sinir - 1].rstrip() + "…"


def _ilan_kart(ilan, atif) -> Html:
    return Html(
        f'<article class="beai-ilan" aria-label="İlan: {escape(ilan.baslik)}">'
        f"<h3>{escape(ilan.baslik)}</h3>"
        f'<p class="beai-not">{_ilan_bilgisi(ilan)}</p>'
        f"<p>{escape(_ozet(ilan.metin))}</p>"
        f'<p class="beai-not"><strong>Kaynak:</strong> {escape(atif.ilan_id)} · “{escape(atif.alinti)}”</p>'
        "</article>"
    )


def _ilan_arama(oturum: Oturum) -> None:
    st.html('<h2>Örnek ilanlarda ara</h2><p class="beai-not">Aramayı yalnızca yazdığınız ifadeyle, bu sunucuda '
            "yaparız; sorgunuz yapay zekâ sağlayıcısına gönderilmez. İlanlar kurgusaldır.</p>")
    with st.form("ilan_ara", border=False):
        st.text_input(
            "Meslek veya pozisyon", key=_SORGU, max_chars=ARAMA_SINIRI, autocomplete="off",
            placeholder="Örneğin veri analisti",
        )  # fmt: skip
        st.form_submit_button("İlan Ara", on_click=_ilan_aramasi_yap)
    sonuclar = st.session_state.get(_SONUCLAR)
    if sonuclar is None:
        return
    if not sonuclar:
        st.html(_durum_kutusu("Aramanızla eşleşen örnek ilan bulunamadı.", "hata"))
        return
    secili = oturum.ilan
    for ilan, atif in sonuclar:
        with st.container(key=f"ilan_{ilan.id}"):
            st.html(_ilan_kart(ilan, atif))
            st.button(
                "Seçili İlan" if secili is not None and secili.id == ilan.id else "Bu İlanı Seç",
                key=f"ilan_sec_{ilan.id}", on_click=_ilan_sec, args=(oturum, ilan.id),
                disabled=secili is not None and secili.id == ilan.id,
            )  # fmt: skip


def _manuel_ilan(oturum: Oturum) -> None:
    baslik, sirket, pozisyon, aciklama = _MANUEL_ALANLAR
    with st.expander("Kendi ilanınızı ekleyin"):
        st.html(
            '<p class="beai-not">İlan yalnızca bu oturumda tutulur ve başka kullanıcılarla paylaşılmaz. E-posta ve '
            "telefon gibi iletişim bilgileri otomatik maskelenir. Kendi eklediğiniz ilan için henüz uyum puanı ve öneri "
            "üretilmez.</p>"
        )
        with st.form("manuel_ilan", border=False):
            st.text_input("İlan başlığı", key=baslik, max_chars=MANUEL_ALAN_SINIRI, autocomplete="off")
            st.text_input("Şirket (isteğe bağlı)", key=sirket, max_chars=MANUEL_ALAN_SINIRI, autocomplete="off")
            st.text_input("Pozisyon (isteğe bağlı)", key=pozisyon, max_chars=MANUEL_ALAN_SINIRI, autocomplete="off")
            st.text_area("İlan açıklaması", key=aciklama, max_chars=MANUEL_ACIKLAMA_SINIRI)
            st.form_submit_button("İlanı Ekle", on_click=_manuel_ilan_ekle, args=(oturum,))


def _gereksinim_listesi(baslik: str, maddeler) -> str:
    if not maddeler:
        return ""
    ogeler = [
        f'{escape(m.ifade)}<br><span class="beai-not">İlandaki dayanak: “{escape(m.kanit)}”</span>' for m in maddeler
    ]
    return f"<h4>{escape(baslik)}</h4>" + _liste(ogeler)


def _deneyim_metni(yil: int) -> str:
    return "Deneyim şartı yok" if yil == 0 else f"En az {yil} yıl"


def _gereksinimler(gereksinimler) -> Html:
    govde = "".join(
        _gereksinim_listesi(baslik, maddeler)
        for baslik, maddeler in (
            ("Zorunlu beceriler", gereksinimler.zorunlu_beceriler),
            ("Tercih edilen beceriler", gereksinimler.tercih_edilen_beceriler),
            ("Eğitim", gereksinimler.egitim),
            ("Diller", gereksinimler.diller),
        )
    )
    if gereksinimler.min_deneyim_yili is not None and gereksinimler.deneyim_kaniti:
        govde += (
            f"<h4>Deneyim</h4><p>{_deneyim_metni(gereksinimler.min_deneyim_yili)}<br>"
            f'<span class="beai-not">İlandaki dayanak: “{escape(gereksinimler.deneyim_kaniti)}”</span></p>'
        )
    govde = govde or "<p>İlanda doğrulanabilen gereksinim bulunamadı.</p>"
    return Html(
        f'<section class="beai-gereksinimler" aria-label="İlan gereksinimleri"><h3>Gereksinimler</h3>{govde}</section>'
    )


def _secili_ilan(oturum: Oturum) -> None:
    gorunum = ilan_gorunumu(oturum)
    ilan = gorunum.ilan
    if ilan is None:
        st.html(
            bilgi_kutusu("Henüz ilan seçmediniz. Arama sonuçlarından birini seçin veya kendi ilanınızı ekleyin.")
        )
        return
    with st.container(key="secili_ilan"):
        st.html(
            '<section class="beai-secili-ilan" aria-label="Seçili ilan"><h2>Seçili ilan</h2>'
            f"<h3>{escape(ilan.baslik)}</h3><p class=\"beai-not\">{_ilan_bilgisi(ilan)}</p></section>"
            + Html(
                '<div class="beai-metin" role="region" aria-label="İlan metni" tabindex="0">'
                + escape(ilan.metin).replace("\n", "&#10;")
                + "</div>"
            )
        )
        if gorunum.gereksinimler is not None:
            st.html(_gereksinimler(gorunum.gereksinimler))
        else:
            # Manuel ilanlar hazır veriyle eşleştirilmez; sentetik ilanda veri yoksa bu ayrıca belirtilir.
            st.html(bilgi_kutusu(HAZIR_GEREKSINIM_YOK if ilan.kaynak == "manuel" else GEREKSINIM_GOSTERILEMEDI))
        st.button("İlan Seçimini Kaldır", on_click=oturum.ilan_ayarla, args=(None,))


_UYUM_HATASI = "Uyum puanı hesaplanamadı. Lütfen yeniden deneyin."
_UYUM_PUANSIZ = "Bu CV ve seçili ilan için uyum puanı üretilemedi."
KARAR_DESTEK_NOTU = "Puan bir karar destek göstergesidir; işe alım kararı veya uygunluk eşiği değildir."
_KATEGORI_ADLARI = {
    "zorunlu_beceriler": "Zorunlu beceriler",
    "tercih_edilen_beceriler": "Tercih edilen beceriler",
    "deneyim": "Deneyim",
    "egitim": "Eğitim",
    "dil": "Yabancı dil",
}
# Gruplar motorun `durum` alanına göre ayrılır; kısmi ve eksik maddeler birleştirilmez.
_DURUM_GRUPLARI = (
    ("karsilandi", "Karşılandı"),
    ("kismi", "Kısmen karşılandı"),
    ("eksik", "Eksik"),
    ("belirsiz", "Belirsiz"),
)
CV_KANITI_YOK = "CV'de doğrulanmış dayanak bulunamadı."


def _uyumu_hesapla(oturum: Oturum, takip: AnalizTakibi) -> None:
    """Puanı yalnızca `uyum_hesapla` ile, yerelde hesaplar; mesajlar CV veya ilan içeriği taşımaz."""
    try:
        uyum_hesapla(oturum, takip)
    except OturumHatasi as hata:
        _ilan_mesaji(str(hata), "hata")
    except Exception:
        _ilan_mesaji(_UYUM_HATASI, "hata")


def _sayi(deger: float) -> str:
    """Motorun verdiği değeri yuvarlamadan Türkçe biçimde yazar: 76.92 → "76,92", 50.0 → "50"."""
    return f"{deger:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def _degerlendirme(d) -> str:
    """Tek gereksinimin motorun verdiği alanlarla gösterimi; bütün metinler kaçışlanır."""
    if d.cv_kanitlari:
        cv = '<p>CV kanıtları:</p><ul class="beai-cv-kanitlari">' + "".join(
            f"<li>“{escape(k)}”</li>" for k in d.cv_kanitlari
        ) + "</ul>"
    else:
        cv = f'<p class="beai-cv-kanit-yok">{escape(CV_KANITI_YOK)}</p>'
    return (
        f'<article class="beai-degerlendirme"><h4>{escape(d.gereksinim)}</h4>'
        f'<p class="beai-not beai-kategori">Kategori: {escape(_KATEGORI_ADLARI.get(d.kategori, d.kategori))}</p>'
        f'<p class="beai-ilan-kaniti">İlan kanıtı: “{escape(d.ilan_kaniti)}”</p>{cv}'
        f'<p class="beai-degerlendirme-aciklama">{escape(d.aciklama)}</p></article>'
    )


def _durum_gruplari(uyum: UyumSonucu) -> str:
    """Değerlendirmeleri `durum` alanına göre dört gruba ayırır; boş grup gösterilmez."""
    gruplar = ""
    for durum, baslik in _DURUM_GRUPLARI:
        maddeler = [d for d in uyum.degerlendirmeler if d.durum == durum]
        if maddeler:
            gruplar += (
                f'<section class="beai-uyum-grup" aria-label="{escape(baslik)}">'
                f"<h3>{escape(baslik)} ({len(maddeler)})</h3>"
                + "".join(_degerlendirme(d) for d in maddeler)
                + "</section>"
            )
    return gruplar


def _motor_uyarilari(uyum: UyumSonucu) -> str:
    """Motorun `uyarilar` listesini olduğu gibi gösterir; kapsam uyarısı en altta ayrıca gösterildiği için atlanır."""
    uyarilar = [u for u in uyum.uyarilar if u != KAPSAM_UYARISI]
    if not uyarilar:
        return ""
    return (
        '<section class="beai-uyum-uyarilar" aria-label="Uyarılar"><h3>Uyarılar</h3><ul>'
        + "".join(f"<li>{escape(u)}</li>" for u in uyarilar)
        + "</ul></section>"
    )


def _uyum_sonucu(uyum: UyumSonucu) -> Html:
    """Genel puan ve kategori tablosu; değerler doğrudan `UyumSonucu` alanlarından okunur."""
    if uyum.skor is None:
        return bilgi_kutusu(_UYUM_PUANSIZ)
    satirlar = "".join(
        f'<tr><th scope="row">{escape(_KATEGORI_ADLARI.get(k.kategori, k.kategori))}</th>'
        f"<td>{_sayi(k.temel_agirlik)}</td><td>{_sayi(k.normalize_agirlik)}</td>"
        f"<td>%{_sayi(k.oran * 100)}</td><td>{_sayi(k.puan)}</td></tr>"
        for k in uyum.kategoriler
    )
    return Html(
        '<section class="beai-uyum-sonuc" aria-label="Uyum puanı">'
        f'<p class="beai-uyum-puan">Genel uyum puanı: <strong>%{_sayi(uyum.skor)}</strong></p>'
        '<table class="beai-uyum-tablo"><caption>Kategorilere göre puan</caption><thead><tr>'
        '<th scope="col">Kategori</th><th scope="col">Temel ağırlık</th>'
        '<th scope="col">Kullanılan ağırlık</th><th scope="col">Karşılanma oranı</th>'
        '<th scope="col">Toplam puana katkı</th>'
        f"</tr></thead><tbody>{satirlar}</tbody></table></section>"
        + _motor_uyarilari(uyum)
        + _durum_gruplari(uyum)
        + bilgi_kutusu(KAPSAM_UYARISI)
        + bilgi_kutusu(KARAR_DESTEK_NOTU)
    )


def _uyum_on_kosulu(oturum: Oturum, takip: AnalizTakibi) -> str | None:
    """Uyum hesaplanamıyorsa nedenini, hesaplanabiliyorsa None döndürür."""
    if analiz_gorunumu(oturum, takip).durum != "tamamlandi":
        return UYUM_ANALIZ_YOK
    gorunum = ilan_gorunumu(oturum)
    if gorunum.ilan is None:
        return UYUM_ILAN_YOK
    if gorunum.ilan.kaynak != "sentetik" or gorunum.gereksinimler is None:
        return UYUM_GEREKSINIM_YOK
    return None


def _uyum_bolumu(oturum: Oturum) -> None:
    takip = analiz_takibi_al()
    with st.container(key="uyum_bolumu"):
        st.html('<section class="beai-uyum" id="rol-uyumu" aria-label="Rol uyumu"><h2>Rol Uyumu</h2></section>')
        uyum = uyum_gorunumu(oturum, takip)
        if uyum is not None:
            st.html(_uyum_sonucu(uyum))
            return
        neden = _uyum_on_kosulu(oturum, takip)
        if neden is not None:
            st.html(bilgi_kutusu(neden))
            return
        st.button("Uyumu Hesapla", on_click=_uyumu_hesapla, args=(oturum, takip))


# --- CV önerileri ---

ONERI_ACIKLAMASI = (
    "Öneriler, uyum puanındaki değerlendirmelerden sabit kurallarla hazırlanır. Bu adımda yapay zekâ kullanılmaz ve "
    "verileriniz dışarı gönderilmez. CV’niz değiştirilmez."
)
_ONERI_HATASI = "Öneriler hazırlanamadı. Lütfen yeniden deneyin."
_ONERI_KATEGORILERI = {
    "guclu_yon": "Güçlü yön",
    "deneyim_ifadesi": "Deneyim ifadesi",
    "kanit_guclendirme": "Kanıt güçlendirme",
    "netlestirme": "Netleştirme",
    "gelisim": "Gelişim alanı",
}
_ONCELIK_ADLARI = {"yuksek": "Yüksek öncelik", "orta": "Orta öncelik", "dusuk": "Düşük öncelik"}
_KARAR_ADLARI = {"beklemede": "Kararınız bekleniyor", "kabul": "Kabul edildi", "red": "Reddedildi"}


def _guvenli_calistir(islem: Callable[[], object], genel_hata: str) -> bool:
    """Akış işlemini çalıştırır; yalnızca içerik taşımayan mesajları gösterir. Başarılıysa True döner."""
    try:
        islem()
        return True
    except OturumHatasi as hata:
        _ilan_mesaji(str(hata), "hata")
    except Exception:
        _ilan_mesaji(genel_hata, "hata")
    return False


def _onerileri_hazirla(oturum: Oturum, takip: AnalizTakibi) -> None:
    _guvenli_calistir(lambda: onerileri_uret(oturum, takip), _ONERI_HATASI)


def _karar_ver(oturum: Oturum, takip: AnalizTakibi, oneri_id: str, karar: Karar) -> None:
    _guvenli_calistir(lambda: oneri_karari(oturum, takip, oneri_id, karar), "Kararınız kaydedilemedi. Yeniden deneyin.")


def _oneri_karti(oneri: CVOnerisi) -> Html:
    """Öneriyi dayandığı değerlendirmeyle gösterir; bütün metinler kaçışlanır."""
    k = oneri.kaynak
    kanitlar = (
        "<p>CV’nizdeki dayanak:</p>" + _liste([f"“{escape(m)}”" for m in k.cv_kanitlari])
        if k.cv_kanitlari
        else f"<p>{escape(CV_KANITI_YOK)}</p>"
    )
    return Html(
        f'<article class="beai-oneri beai-oneri-{oneri.karar}" aria-label="Öneri: {escape(k.gereksinim)}">'
        f'<div class="beai-oneri-ust">{durum_etiketi(_ONERI_KATEGORILERI[oneri.kategori], "vurgu")}'
        f"{durum_etiketi(_ONCELIK_ADLARI[oneri.oncelik])}"
        f'<span class="beai-oneri-karar">{escape(_KARAR_ADLARI[oneri.karar])}</span></div>'
        f"<h3>{escape(k.gereksinim)}</h3><p>{escape(oneri.onerilen_metin)}</p>"
        f'<details><summary>Bu öneri neye dayanıyor?</summary><p>{escape(oneri.gerekce)}</p>'
        f"<p>İlandaki dayanak: “{escape(k.ilan_kaniti)}”</p>{kanitlar}</details></article>"
    )


def _oneri_listesi(oturum: Oturum, takip: AnalizTakibi, sonuc: OneriSonucu) -> None:
    for uyari in sonuc.uyarilar:
        st.html(bilgi_kutusu(uyari))
    if not sonuc.oneriler:
        st.html(bilgi_kutusu("Bu CV ve ilan için gösterilebilecek öneri bulunamadı."))
        return
    sayilar = {karar: sum(o.karar == karar for o in sonuc.oneriler) for karar in _KARAR_ADLARI}
    st.html(
        f'<p class="beai-not" role="status">{len(sonuc.oneriler)} öneri: {sayilar["kabul"]} kabul, '
        f'{sayilar["red"]} ret, {sayilar["beklemede"]} bekliyor.</p>'
    )
    for oneri in sonuc.oneriler:
        with st.container(key=f"oneri_{oneri.id}"):
            st.html(_oneri_karti(oneri))
            with st.container(key=f"oneri_islem_{oneri.id}", horizontal=True):
                for ad, karar in (("Kabul Et", "kabul"), ("Reddet", "red"), ("Kararı Geri Al", "beklemede")):
                    if karar == "beklemede" and oneri.karar == "beklemede":
                        continue
                    st.button(
                        ad, key=f"{karar}_{oneri.id}", disabled=oneri.karar == karar, on_click=_karar_ver,
                        args=(oturum, takip, oneri.id, karar),
                    )  # fmt: skip


def _oneri_bolumu(oturum: Oturum, takip: AnalizTakibi) -> None:
    with st.container(key="oneri_bolumu"):
        st.html(f'<h2 id="cv-onerileri">CV Önerileri</h2><p class="beai-not">{escape(ONERI_ACIKLAMASI)}</p>')
        sonuc = oneri_gorunumu(oturum, takip)
        if sonuc is not None:
            _oneri_listesi(oturum, takip, sonuc)
        elif uyum_gorunumu(oturum, takip) is None:
            st.html(bilgi_kutusu(ONERI_UYUM_YOK))
        else:
            st.button("Önerileri Hazırla", type="primary", on_click=_onerileri_hazirla, args=(oturum, takip))


# --- Hazırlık paketi ---

_PAKET_HATASI = "Hazırlık paketi oluşturulamadı. Lütfen yeniden deneyin."
_PAKET_DOSYASI = "beai-hazirlik-notlari.txt"


def _paketi_olustur(oturum: Oturum, takip: AnalizTakibi, ozet: str, dusuk_uyum: bool) -> None:
    if _guvenli_calistir(lambda: paket_olustur(oturum, takip, ozet, dusuk_uyum), _PAKET_HATASI):
        _ilan_mesaji("Hazırlık notlarınız oluşturuldu. Sayfanın altından indirebilirsiniz.", "tamam")


def _taslak_ozeti(taslak: PaketTaslagi) -> Html:
    def bolum(baslik: str, metinler) -> str:
        ogeler = [escape(m) for m in metinler]
        return f"<h3>{escape(baslik)}</h3>{_liste(ogeler)}" if ogeler else ""

    return Html(
        '<section class="beai-taslak" aria-label="Hazırlık notları taslağı">'
        + bolum("Kabul ettiğiniz öneriler", (n.metin for n in taslak.hazirlik_notlari))
        + bolum("CV’nizde kullanabileceğiniz ifadeler", (m.metin for m in taslak.cv_metinleri))
        + bolum("CV kanıtıyla doğrulanmayan beyanlarınız", (m.metin for m in taslak.dogrulanmamis_beyanlar))
        + bolum("Uyarılar", taslak.uyarilar)
        + "</section>"
    )


def _paket_indir(paket: BasvuruPaketi) -> None:
    st.html(_durum_kutusu("Hazırlık notlarınız hazır. BEAI başvuru göndermez; başvuruyu siz yaparsınız.", "tamam"))
    st.download_button(
        "Hazırlık Notlarını İndir", paket_metni(paket), file_name=_PAKET_DOSYASI, mime="text/plain", type="primary",
        on_click="ignore",
    )  # fmt: skip


def _paket_bolumu(oturum: Oturum, takip: AnalizTakibi) -> None:
    """Kabul edilen öneri varsa taslağı gösterir; paket yalnızca gösterilen taslağın açık onayıyla oluşur."""
    oneriler = oneri_gorunumu(oturum, takip)
    if oneriler is None or not oneriler.oneriler:
        return
    with st.container(key="paket_bolumu"):
        st.html(
            '<h2>Hazırlık Notları</h2><p class="beai-not">Kabul ettiğiniz önerileri tek dosyada toplar. '
            "Dosya size özeldir ve hiçbir yere gönderilmez.</p>"
        )
        if not oneriler.kabul_edilenler:
            st.html(bilgi_kutusu("Hazırlık notu oluşturmak için en az bir öneriyi kabul edin."))
            return
        try:
            taslak = paket_taslagi(oturum, takip)
        except OturumHatasi as hata:
            st.html(_durum_kutusu(str(hata), "hata"))
            return
        st.html(_taslak_ozeti(taslak))
        paket = paket_gorunumu(oturum, takip)
        if paket is not None:
            _paket_indir(paket)
            return
        # Anahtarlar taslağın özetine bağlıdır; taslak değişince onay işareti kalkar.
        onay = st.checkbox("Taslağı inceledim ve onaylıyorum.", key=f"paket_onay_{taslak.ozet}")
        dusuk = False
        if taslak.durum == "esik_alti":
            dusuk = st.checkbox(
                f"Uyum puanımın geçici {_sayi(taslak.uyum.esik)} eşiğinin altında olduğunu biliyorum; devam etmek istiyorum.",
                key=f"paket_dusuk_{taslak.ozet}",
            )
        st.button(
            "Hazırlık Notlarını Oluştur", type="primary",
            disabled=not onay or (taslak.durum == "esik_alti" and not dusuk),
            on_click=_paketi_olustur, args=(oturum, takip, taslak.ozet, dusuk),
        )  # fmt: skip


def kariyer_araclari() -> None:
    oturum = oturum_al()
    with _sayfa("Kariyer Araçları", "Bir örnek ilan seçin, uyumunuzu görün ve önerileri inceleyin."):
        mesaj = st.session_state.pop(_ILAN_MESAJI, None)
        if mesaj is not None:
            st.html(_durum_kutusu(*mesaj))
        if oturum.ilan is not None:
            # Uzun sayfada kullanıcıyı sonuca götürür; bağlantılar sayfa içidir ve oturumu yenilemez.
            st.html(
                f'<p class="beai-kisayol">Seçili ilan: <strong>{escape(oturum.ilan.baslik)}</strong> '
                '<a href="#rol-uyumu">Uyum puanına git</a> <a href="#cv-onerileri">Önerilere git</a></p>'
            )
        _ilan_arama(oturum)
        _manuel_ilan(oturum)
        _secili_ilan(oturum)
        _uyum_bolumu(oturum)
        takip = analiz_takibi_al()
        _oneri_bolumu(oturum, takip)
        _paket_bolumu(oturum, takip)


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
                        (
                            "Yapay zekânın rolü",
                            "Yapay zekâ yalnızca CV’nizdeki bilgileri bölümlere ayırır ve hata yapabilir. Uyum puanı ve "
                            "öneriler sabit kurallarla, bu sunucuda üretilir. Son karar size aittir.",
                        ),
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


_OTURUM_MESAJI = "beai_oturum_mesaji"


def _verileri_sil() -> None:
    oturum_verilerini_sil()
    st.session_state[_OTURUM_MESAJI] = ("CV’niz, seçtiğiniz ilan ve bütün sonuçlar bu oturumdan silindi.", "tamam")


def _maliyet_metni(oturum: Oturum) -> str:
    """Yalnızca ölçülen veya fiyatı bilinen istekleri toplar; bilinmeyen tutar sıfır gösterilmez."""
    kayitlar = [kayit for islem in oturum.kullanim_kayitlari for kayit in islem]
    if not kayitlar:
        return "Bu oturumda yapay zekâ isteği gönderilmedi."
    sure = sum(k.sure_ms for k in kayitlar) / 1000
    girdi, cikti = (sum(getattr(k, ad) or 0 for k in kayitlar) for ad in ("girdi_token", "cikti_token"))
    return (
        f"{len(kayitlar)} istek, {girdi} girdi ve {cikti} çıktı tokenı bildirildi, toplam {_sayi(round(sure, 1))} sn. "
        f"Maliyet: {maliyet_ozeti(kayitlar).metin()}."
    )


def oturumum() -> None:
    with _sayfa(
        "Oturumum", "BEAI’de kullanıcı hesabı yoktur. Bu sayfa yalnızca açık olan tarayıcı oturumunuza aittir."
    ):
        oturum = oturum_al()
        mesaj = st.session_state.pop(_OTURUM_MESAJI, None)
        if mesaj is not None:
            st.html(_durum_kutusu(*mesaj))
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
                    satir("Yapay Zekâ İstekleri", _maliyet_metni(oturum), simge="grafik"),
                    satir(
                        "Verileriniz",
                        "Bilgileriniz veritabanına yazılmaz, yalnızca bu oturumun belleğinde tutulur. Sayfayı "
                        "yenilerseniz yeni ve boş bir oturum başlar.",
                        simge="kalkan",
                    ),
                )
            )
        )
        with st.container(key="veri_sil"):
            st.button("Verilerimi Sil", on_click=_verileri_sil)
