"""BEAI sayfaları. Hazır olmayan işlevler hazır gibi gösterilmez."""

from collections.abc import Iterator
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
    kart,
    kart_izgarasi,
    onay_listesi,
    satir,
    satir_listesi,
    sayfa_basligi,
    simgeli_baslik,
    tanim_paneli,
)
from app.akis import (
    BILGILENDIRME_SURUMU,
    BILGILENDIRME_TASLAK_NOTU,
    AnalizGorunumu,
    AnalizTakibi,
    aktarim_bilgilendirmesi,
    analiz_gorunumu,
    analiz_takibi_al,
    analizi_baslat,
)
from app.oturum import Oturum, OturumHatasi, oturum_al, saglayici_adlarini_oku, sinirlari_yukle
from app.yukleme import YuklemeTakibi, dosyayi_isle, yukleme_takibi_al
from core.cv_analiz import CVCikarimSonucu, CVGuvenlikHatasi, CVOnizleme, cv_onizleme_hazirla
from core.llm import LLMHatasi, LLMYapilandirmaHatasi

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
