"""Ekranlardan bağımsız CV analiz akışı.

Streamlit yeni bir etkileşimde eski betiğin bitmesini beklemez; model yanıtı beklenirken kullanıcı
CV'yi değiştirebilir veya düğmeye yeniden basabilir. Bu yüzden:

- Ekranlar analizi yalnızca `analizi_baslat` ile başlatır. Bu işlev CV onayını, açık aktarım iznini
  ve sağlayıcı yapılandırmasını denetler; ancak hepsi geçerliyse istemciyi kurup `cv_analiz_et`'i çağırır.
- `cv_analiz_et` girdileri baştan alır, sonucu aynı girdinin özetiyle kaydeder ve sonuç döndürmez.
- Ekranlar sonucu yalnızca `analiz_gorunumu` ile, oturumdaki güncel CV için okur.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from threading import Lock
from typing import Any, Literal

import streamlit as st

from app.oturum import (
    AktarimIzni,
    Oturum,
    OturumHatasi,
    SinirliIstemci,
    istemci_olustur,
    oturum_al,
    saglayici_adlarini_oku,
    sentetik_ilanlar,
)
from app.yukleme import yukleme_takibi_al
from core.basvuru_paketi import (
    BasvuruPaketi,
    PaketHatasi,
    PaketOnayi,
    PaketTaslagi,
    basvuru_paketi_olustur,
    paket_taslagi_hazirla,
)
from core.cv_analiz import CVCikarimSonucu, CVGuvenlikHatasi, GozdenGecirmeOnayi, cv_bilgilerini_cikar
from core.cv_oneri import Karar, OneriSonucu, cv_onerileri_uret, oneri_karari_ver
from core.llm import IslemIptalHatasi, LLMHatasi
from core.rag import (
    MAX_ILAN_ALANI,
    MAX_ILAN_METNI,
    Ilan,
    IlanGereksinimleri,
    IlanIndeksi,
    KaynakAtfi,
    manuel_ilan_olustur,
    statik_gereksinimleri_yukle,
)
from core.uyum_skoru import UyumSonucu, uyum_skoru_hesapla

_TAKIP_ANAHTARI = "beai_analiz_takibi"
_GENEL_HATA = "Analiz tamamlanamadı. Lütfen yeniden deneyin."
_IZIN_YOK = "Analiz için maskeli CV metnini onaylayıp veri aktarımına açıkça izin verin."
_SAGLAYICI_DEGISTI = (
    "Yapay zekâ sağlayıcı yapılandırması, izin verdiğiniz andan farklı. İzniniz geçersiz sayıldı; "
    "güncel sağlayıcıları inceleyip yeniden izin verin."
)
_IZIN_ESKIDI = (
    "Yapay zekâ sağlayıcıları veya bilgilendirme metni, izin verdiğiniz andan farklı. İzniniz geri çekildi ve "
    "analiz sonucu silindi; güncel bilgileri okuyup yeniden izin verin."
)

# Bilgilendirme değişirse sürüm de değişmelidir; eski sürüme verilmiş izinle analiz başlatılmaz.
BILGILENDIRME_SURUMU = "2026-12-taslak-1"
BILGILENDIRME_TASLAK_NOTU = "Bu metin taslaktır; hukuki incelemesi henüz yapılmamıştır."


def aktarim_bilgilendirmesi(saglayicilar: tuple[str, ...]) -> tuple[str, ...]:
    """Analizden önce gösterilen KVKK ve yapay zekâ bilgilendirmesi (taslak)."""
    return (
        "Aktarılacak veri: yalnızca incelediğiniz ve onayladığınız maskeli CV metni. Yüklediğiniz dosyanın "
        "kendisi ve dosya adı gönderilmez.",
        "Amaç: CV’nizdeki bilgilerin yapay zekâ ile yapılandırılması ve analiz edilmesi.",
        f"Kullanılacak yapay zekâ sağlayıcıları: {', '.join(saglayicilar)}. İlk sağlayıcıya geçici olarak "
        "ulaşılamazsa aynı metin listedeki sonraki sağlayıcıya gönderilebilir.",
        "Veriler Türkiye dışındaki sistemlerde işlenebilir. Sağlayıcıların veri işleme ve saklama koşulları "
        "birbirinden farklı olabilir.",
        "Otomatik maskeleme bütün kişisel verileri kesin olarak kaldırmayabilir; metinde kalan bilgiler de aktarılır.",
        "Yapay zekâ çıktıları hatalı olabilir. Sonuçları kontrol etmek ve son kararı vermek size aittir.",
        "İzninizi istediğiniz zaman geri çekebilirsiniz. Geri çektiğinizde süren analiz durdurulur ve analiz "
        "sonucu bu oturumdan silinir.",
    )


AnalizDurumu = Literal["cv_yok", "onay_bekliyor", "izin_bekliyor", "hazir", "suruyor", "tamamlandi", "hata"]


class AnalizSuruyorHatasi(OturumHatasi):
    """Aynı CV'nin analizi zaten sürüyor; modele ikinci istek gönderilmedi."""


@dataclass(repr=False)
class AnalizTakibi:
    """Tek oturumun süren analizleri ve hataları; CV içeriği değil yalnızca özeti tutulur."""

    _surenler: set[str] = field(default_factory=set)
    # önizleme özeti → (analizin başladığı aktarım izni, güvenli mesaj)
    _hatalar: dict[str, tuple[object | None, str]] = field(default_factory=dict)
    _kilit: Any = field(default_factory=Lock)

    def oku(self, ozet: str, onay: object | None) -> tuple[bool, str | None]:
        """Bu CV'nin analizi sürüyor mu ve bu izinle yapılan son deneme hangi mesajla başarısız oldu?

        `onay`, analizin bağlı olduğu nesnedir (aktarım izni); hata yalnızca aynı nesne için gösterilir.
        """
        with self._kilit:
            hata_onayi, mesaj = self._hatalar.get(ozet, (None, None))
            return ozet in self._surenler, mesaj if hata_onayi is onay else None

    @contextmanager
    def calistir(self, ozet: str, onay: object | None = None) -> Iterator[None]:
        """Aynı CV için tek analize izin verir. Kilit, analiz boyunca tutulmaz."""
        with self._kilit:
            if ozet in self._surenler:
                raise AnalizSuruyorHatasi("Bu CV'nin analizi sürüyor. Lütfen bekleyin.")
            self._surenler.add(ozet)
            self._hatalar.pop(ozet, None)
        mesaj = None
        try:
            yield
        except OturumHatasi:
            raise  # Sonuç eski girdiye aittir; güncel CV için hata sayılmaz.
        except (LLMHatasi, CVGuvenlikHatasi) as hata:
            mesaj = str(hata)  # Bu türlerin mesajları CV içeriği taşımaz.
            raise
        except Exception:
            mesaj = _GENEL_HATA
            raise
        finally:
            with self._kilit:
                self._surenler.discard(ozet)
                if mesaj is not None:
                    self._hatalar[ozet] = (onay, mesaj)


@dataclass(frozen=True, repr=False)  # repr CV içeriğini loglara taşıyabilir.
class AnalizGorunumu:
    """Güncel CV için ekranda gösterilebilecek durum."""

    durum: AnalizDurumu
    cikarim: CVCikarimSonucu | None = None
    hata: str | None = None


def analiz_takibi_al() -> AnalizTakibi:
    """Bu tarayıcı oturumunun takibini döndürür; analiz başlamadan önce alınmalıdır."""
    if _TAKIP_ANAHTARI not in st.session_state:
        st.session_state[_TAKIP_ANAHTARI] = AnalizTakibi()
    return st.session_state[_TAKIP_ANAHTARI]


def oturum_verilerini_sil() -> None:
    """Bu tarayıcı oturumundaki bütün kullanıcı verisini siler; yalnızca kullanım sayacı kalır.

    Süren işlemler `Oturum` ve yükleme takibine başvurur. Bu ikisi korunup içleri boşaltılır; böylece
    geç biten işlem silinmiş durumu görür ve veri yazamaz. Diğer bütün anahtarlar kaldırılır: analiz
    takibi ve inceleme kutusunun anahtarı CV özetini, giriş alanı yazılan ifadeyi taşır.
    """
    oturum, yukleme = oturum_al(), yukleme_takibi_al()
    yukleme.iptal_et()
    oturum.verileri_temizle()
    for anahtar in list(st.session_state):
        if st.session_state[anahtar] is not oturum and st.session_state[anahtar] is not yukleme:
            del st.session_state[anahtar]


def _izinli_girdi(oturum: Oturum) -> tuple[Any, GozdenGecirmeOnayi, AktarimIzni, int]:
    """Onaylı ve izinli girdiyi okur; izin güncel onaya, metne ve bilgilendirme sürümüne ait olmalıdır."""
    onizleme, onay, izin, yukleme = oturum.aktarim_girdisi()
    if onizleme is None or onay is None or onay.onizleme_ozeti != onizleme.ozet:
        raise OturumHatasi("Önce maskeli CV metnini onaylayın.")
    if (
        izin is None or izin.onay is not onay or izin.onizleme_ozeti != onizleme.ozet
        or izin.metin_surumu != BILGILENDIRME_SURUMU
    ):  # fmt: skip
        raise OturumHatasi(_IZIN_YOK)
    return onizleme, onay, izin, yukleme


def _izin_guncel(izin: AktarimIzni) -> bool:
    """İzin güncel bilgilendirme sürümüne ve sağlayıcı ayarına mı ait? Ayar okunamazsa güvenli tarafta kalır."""
    if izin.metin_surumu != BILGILENDIRME_SURUMU:
        return False
    try:
        return saglayici_adlarini_oku() == izin.saglayicilar
    except Exception:  # Ayar doğrulanamıyorsa verinin nereye gideceği de doğrulanamaz.
        return False


def _izin_suruyor(oturum: Oturum, izin: AktarimIzni, onay: GozdenGecirmeOnayi, yukleme: int) -> bool:
    """Analizin başladığı izin hâlâ geçerli mi? Her HTTP isteğinden önce, yanıt beklenirken ve kayıttan
    hemen önce sorulur. Sürüm veya sağlayıcı ayarı değiştiyse ya da okunamıyorsa izin geri çekilir.
    """
    if not oturum.izin_gecerli(izin, onay, yukleme):
        return False
    if _izin_guncel(izin):
        return True
    oturum.aktarim_iznini_geri_cek(izin)
    return False


def cv_analiz_et(oturum: Oturum, istemci: SinirliIstemci, takip: AnalizTakibi) -> None:
    """Onaylı ve izinli CV'yi analiz edip sonucu oturuma kaydeder; CV zaten analiz edildiyse istek göndermez.

    Analiz sürerken CV, onayı veya aktarım izni değişirse ya da sağlayıcı ayarı veya bilgilendirme sürümü
    izinden farklılaşırsa süren bağlantı kapatılır, düzeltme ve yedek dahil yeni istek gönderilmez, sonuç
    kaydedilmez ve OturumHatasi verir. Son iki durumda izin de geri çekilir.
    İçeride Streamlit çağrısı yapılmaz: yarıda kalan betik ilk Streamlit çağrısında durdurulur ve
    tamamlanan analizin sonucu kaybolurdu. Ekranlar bu işlevi değil `analizi_baslat`'ı kullanır.
    """
    onizleme, onay, izin, yukleme = _izinli_girdi(oturum)
    with takip.calistir(onizleme.ozet, izin):
        # Denetim burada yapılır: önceki analiz, sonucunu kaydetmeden takipten çıkmaz.
        if oturum.cikarim is not None:
            return
        try:
            cikarim = cv_bilgilerini_cikar(
                onizleme, istemci.izinle(lambda: _izin_suruyor(oturum, izin, onay, yukleme)), onay
            )
        except IslemIptalHatasi:
            cikarim = None
        # Yanıt geldikten sonra da yeniden sorulur: ayar, son denetimle kayıt arasında değişmiş olabilir.
        if cikarim is None or not _izin_suruyor(oturum, izin, onay, yukleme):
            raise OturumHatasi("CV, onayı veya aktarım izni değiştiği için analiz durduruldu.")
        oturum.cikarim_kaydet(cikarim, onizleme.ozet, onay=onay, izin=izin)


def analizi_baslat(oturum: Oturum, takip: AnalizTakibi) -> None:
    """Ekranların kullandığı tek analiz giriş noktası.

    Sırasıyla CV onayını, aktarım iznini ve iznin güncel metne ait olduğunu denetler; sağlayıcı
    yapılandırmasını yeniden okur ve kullanıcıya gösterilen listeyle karşılaştırır. İstemci kurulduktan
    sonra istemcinin gerçek sağlayıcıları da karşılaştırılır. Uyuşmazlıkta izin geçersiz sayılır ve
    hiçbir istek gönderilmez. Hata mesajları CV içeriği veya API anahtarı taşımaz.
    """
    _, _, izin, _ = _izinli_girdi(oturum)
    if saglayici_adlarini_oku() != izin.saglayicilar:
        oturum.aktarim_iznini_geri_cek(izin)
        raise OturumHatasi(_SAGLAYICI_DEGISTI)
    istemci = istemci_olustur(oturum)
    if istemci.saglayici_adlari != izin.saglayicilar:
        oturum.aktarim_iznini_geri_cek(izin)
        raise OturumHatasi(_SAGLAYICI_DEGISTI)
    cv_analiz_et(oturum, istemci, takip)


def analiz_gorunumu(oturum: Oturum, takip: AnalizTakibi) -> AnalizGorunumu:
    """Güncel CV'nin analiz durumunu verir; başka CV'nin sonucu veya hatası gösterilmez."""
    while True:
        onizleme, onay, izin = oturum.onizleme, oturum.cv_onayi, oturum.aktarim_izni
        # Takip sonuçtan önce okunur; arada biten analiz "hazir" gibi görünmez.
        suruyor, hata = takip.oku(onizleme.ozet, izin) if onizleme is not None else (False, None)
        cikarim = oturum.cikarim
        if onizleme is oturum.onizleme and onay is oturum.cv_onayi and izin is oturum.aktarim_izni:
            break  # Okuma sırasında CV, onay ve izin değişmedi; değerler birbirine aittir.

    if onizleme is None:
        return AnalizGorunumu("cv_yok")
    if onay is None:
        return AnalizGorunumu("onay_bekliyor")
    if izin is None or izin.onay is not onay:
        return AnalizGorunumu("izin_bekliyor")
    if not _izin_guncel(izin):
        # Eski izinle alınmış sonuç gösterilmez, oturumda da bırakılmaz.
        oturum.aktarim_iznini_geri_cek(izin)
        return AnalizGorunumu("izin_bekliyor", hata=_IZIN_ESKIDI)
    if cikarim is not None:
        return AnalizGorunumu("tamamlandi", cikarim=cikarim)
    if suruyor:
        return AnalizGorunumu("suruyor")
    if hata is not None:
        return AnalizGorunumu("hata", hata=hata)
    return AnalizGorunumu("hazir")


# --- İlan seçimi ---
#
# Arama yalnızca yereldir: sorguyu kullanıcı yazar, embedding kullanılmaz ve sorgu dışarı gönderilmez.
# Sentetik ilanların gereksinimleri `data/ilan_gereksinimleri.json` dosyasından okunur; model çağrısı yoktur.
# Manuel ilanın gereksinimlerini çıkarmak ilan metnini yapay zekâ sağlayıcısına göndermeyi gerektirir. CV
# analizi için verilen aktarım izni bu amacı kapsamadığından manuel ilanlar için gereksinim üretilmez.

ARAMA_SINIRI = 200  # karakter
MANUEL_ACIKLAMA_SINIRI = MAX_ILAN_METNI - MAX_ILAN_ALANI - 20  # "Pozisyon: …" satırına yer kalır.
MANUEL_ALAN_SINIRI = MAX_ILAN_ALANI
_SONUC_SAYISI = 5
HAZIR_GEREKSINIM_YOK = (
    "Bu ilan için hazır gereksinim bilgisi yok. Kendi eklediğiniz ilanların gereksinimleri henüz "
    "çıkarılamıyor; bu işlem ilan metninin yapay zekâ sağlayıcısına gönderilmesini gerektirir."
)
GEREKSINIM_GOSTERILEMEDI = "Bu ilanın gereksinim bilgisi şu anda gösterilemiyor. Lütfen ilanı yeniden seçin."


@st.cache_resource(show_spinner=False)
def _yerel_ilan_indeksi() -> IlanIndeksi:
    """Yalnızca sentetik ilanların seyrek (yerel) arama dizini. Embedder verilmez; ağ kullanılmaz.

    `oturum.ilan_indeksi` embedding ayarı varsa sorguyu sağlayıcıya gönderebilir; bu yüzden kullanılmaz.
    Manuel ilanlar kullanıcıya aittir ve bu ortak dizine girmez.
    """
    return IlanIndeksi(list(sentetik_ilanlar()))


def ilan_ara(sorgu: str) -> list[tuple[Ilan, KaynakAtfi]]:
    """Kullanıcının yazdığı sorguyla örnek ilanlarda yerel arama yapar."""
    sorgu = " ".join(str(sorgu).split())
    if not sorgu:
        raise OturumHatasi("Aramak için bir meslek veya pozisyon yazın.")
    if len(sorgu) > ARAMA_SINIRI:
        raise OturumHatasi(f"Arama ifadesi en fazla {ARAMA_SINIRI} karakter olabilir.")
    indeks = _yerel_ilan_indeksi()
    if indeks.hibrit_aktif:  # Savunma: dizin embedder'sız kurulur.
        raise OturumHatasi("İlan araması şu anda kullanılamıyor.")
    ilanlar = {ilan.id: ilan for ilan in sentetik_ilanlar()}
    return [(ilanlar[a.ilan_id], a) for a in indeks.ara(sorgu, limit=_SONUC_SAYISI).sonuclar if a.ilan_id in ilanlar]


@st.cache_resource(show_spinner=False)
def _statik_gereksinimler() -> dict[str, IlanGereksinimleri]:
    """Sentetik ilanların doğrulanmış hazır gereksinimleri. Ortak önbellekte yalnızca sentetik veri vardır."""
    return statik_gereksinimleri_yukle(sentetik_ilanlar())


def ilan_sec(oturum: Oturum, ilan_id: str) -> Ilan:
    """Örnek ilanı kimliğiyle seçer ve hazır gereksinimlerinin bağımsız kopyasını oturuma kaydeder.

    İlan değişirse önceki ilana ait gereksinim ve sonuçlar `ilan_ayarla` ile silinir. Aynı ilan yeniden
    seçilirse kayıtlı gereksinimler korunur. Hazır veri yüklenemezse ilan gereksinimsiz kalır.
    """
    ilan = next((i for i in sentetik_ilanlar() if i.id == ilan_id), None)
    if ilan is None:
        raise OturumHatasi("Seçilen ilan bulunamadı. Lütfen yeniden arayın.")
    oturum.ilan_ayarla(ilan)
    mevcut = oturum.gereksinimler
    if mevcut is not None and mevcut.ilan_id == ilan.id:
        return ilan
    try:
        # Kopya: oturumdaki nesne ortak önbellekteki nesneyle paylaşılmaz.
        oturum.gereksinimleri_kaydet(_statik_gereksinimler()[ilan.id].model_copy(deep=True))
    except ValueError:
        # Bozuk veri ya da kayıt sırasında başka ilanın seçilmesi: eski veya kısmi sonuç yazılmaz.
        raise OturumHatasi(GEREKSINIM_GOSTERILEMEDI) from None
    return ilan


def manuel_ilan_ekle(oturum: Oturum, *, baslik: str, sirket: str, pozisyon: str, aciklama: str) -> Ilan:
    """Kullanıcının ilanını maskeleyip yalnızca bu oturuma kaydeder ve seçer.

    İletişim bilgileri `manuel_ilan_olustur` ile maskelenir. Hata mesajları ilan içeriği taşımaz.
    """
    baslik, sirket, pozisyon = (" ".join(str(deger).split()) for deger in (baslik, sirket, pozisyon))
    aciklama = str(aciklama).strip()
    eksik = [ad for ad, deger in (("İlan başlığı", baslik), ("İlan açıklaması", aciklama)) if not deger]
    if eksik:
        raise OturumHatasi(f"Şu alanları doldurun: {', '.join(eksik)}.")
    if max(len(baslik), len(sirket), len(pozisyon)) > MANUEL_ALAN_SINIRI or len(aciklama) > MANUEL_ACIKLAMA_SINIRI:
        raise OturumHatasi("İlan kaydedilemedi: alanlardan biri çok uzun.")
    metin = f"Pozisyon: {pozisyon}\n{aciklama}" if pozisyon else aciklama
    try:
        ilan = manuel_ilan_olustur(metin, baslik=baslik, sirket=sirket or "Belirtilmedi")
    except ValueError:
        raise OturumHatasi("İlan kaydedilemedi: alanlar boş veya çok uzun.") from None
    oturum.ilan_ayarla(ilan)
    return ilan


@dataclass(frozen=True, repr=False)  # repr manuel ilan içeriğini loglara taşıyabilir.
class IlanGorunumu:
    """Seçili ilan ve yalnızca o ilana ait gereksinimler."""

    ilan: Ilan | None
    gereksinimler: IlanGereksinimleri | None = None


def ilan_gorunumu(oturum: Oturum) -> IlanGorunumu:
    """Seçili ilanı verir; başka ilana ait gereksinimler gösterilmez."""
    while True:
        ilan, gereksinimler = oturum.ilan, oturum.gereksinimler
        if ilan is oturum.ilan and gereksinimler is oturum.gereksinimler:
            break  # Okuma sırasında ilan değişmedi; değerler birbirine aittir.
    if ilan is None or gereksinimler is None or gereksinimler.ilan_id != ilan.id:
        return IlanGorunumu(ilan)
    return IlanGorunumu(ilan, gereksinimler)


# --- Uyum puanı ---
#
# Puan, `core.uyum_skoru` içindeki deterministik motorla yerelde hesaplanır; model çağrısı yoktur.
# Yalnızca güncel izinle tamamlanmış CV analizi ve sentetik ilanların hazır gereksinimleri kullanılır.

UYUM_ANALIZ_YOK = "Uyum puanı için önce CV analizini tamamlayın."
UYUM_ILAN_YOK = "Uyum puanı için önce bir ilan seçin."
UYUM_GEREKSINIM_YOK = (
    "Bu ilan için hazır gereksinim bilgisi olmadığından uyum puanı hesaplanamıyor. Kendi eklediğiniz "
    "ilanlar için puan üretilmez."
)
UYUM_ESKIDI = "CV, aktarım izni veya ilan değiştiği için uyum puanı kaydedilmedi. Lütfen yeniden hesaplayın."


def uyum_hesapla(oturum: Oturum, takip: AnalizTakibi) -> UyumSonucu:
    """Güncel CV analizi ile seçili sentetik ilanın uyum puanını hesaplayıp oturuma kaydeder.

    Analiz görünümü önce okunur; böylece sağlayıcı ayarı veya bilgilendirme sürümü değiştiyse izin
    geri çekilir ve eski analizle puan üretilmez. Hesaplama kilit dışında yapılır; girdiler
    değişirse `uyum_kaydet` nesne kimliğiyle sonucu reddeder. Hata mesajları içerik taşımaz.
    """
    analiz = analiz_gorunumu(oturum, takip)
    if analiz.durum != "tamamlandi" or analiz.cikarim is None:
        raise OturumHatasi(UYUM_ANALIZ_YOK)
    secili = ilan_gorunumu(oturum)
    if secili.ilan is None:
        raise OturumHatasi(UYUM_ILAN_YOK)
    if secili.ilan.kaynak != "sentetik" or secili.gereksinimler is None:
        raise OturumHatasi(UYUM_GEREKSINIM_YOK)
    # Güncel sonuç varsa yeniden hesaplanmaz: kayıt öneri ve paketi sildiği için çift tıklama
    # kullanıcının kararlarını kaybettirirdi. CV veya ilan değiştiyse oturum sonucu zaten silmiştir.
    mevcut = uyum_gorunumu(oturum, takip)
    if mevcut is not None and mevcut.ilan_id == secili.ilan.id:
        return mevcut
    onizleme, onay, izin, yukleme = oturum.aktarim_girdisi()
    # Önizleme, analiz görünümünden sonra okunduğu için çıkarımla hâlâ aynı CV'ye ait olmalıdır.
    if (
        onizleme is None or onay is None or izin is None or analiz.cikarim is not oturum.cikarim
        or onay.onizleme_ozeti != onizleme.ozet or izin.onizleme_ozeti != onizleme.ozet
    ):  # fmt: skip
        raise OturumHatasi(UYUM_ESKIDI)
    referans_tarihi = date.today()
    uyum = uyum_skoru_hesapla(
        analiz.cikarim.cv,
        onizleme.maskeli_metin,
        secili.ilan,
        secili.gereksinimler,
        referans_tarihi=referans_tarihi,
    )
    # Hesaplama sırasında izin geri çekildiyse ya da ayar değiştiyse sonuç kaydedilmez.
    if not _izin_suruyor(oturum, izin, onay, yukleme):
        raise OturumHatasi(UYUM_ESKIDI)
    oturum.uyum_kaydet(
        uyum,
        referans_tarihi,
        onizleme_ozeti=onizleme.ozet,
        cikarim=analiz.cikarim,
        gereksinimler=secili.gereksinimler,
    )
    return uyum


def uyum_gorunumu(oturum: Oturum, takip: AnalizTakibi) -> UyumSonucu | None:
    """Kayıtlı uyum sonucunu yalnızca güncel CV analizine ve seçili ilana aitse verir.

    Analiz görünümü eskimiş izni geri çeker; oturum da CV, izin, ilan veya gereksinim değişince
    uyum sonucunu kendisi siler. Burada ayrıca okunan değerlerin birbirine ait olduğu denetlenir.
    """
    analiz = analiz_gorunumu(oturum, takip)
    if analiz.durum != "tamamlandi":
        return None
    while True:
        uyum, ilan, gereksinimler, cikarim = oturum.uyum, oturum.ilan, oturum.gereksinimler, oturum.cikarim
        if (
            uyum is oturum.uyum and ilan is oturum.ilan and gereksinimler is oturum.gereksinimler
            and cikarim is oturum.cikarim
        ):  # fmt: skip
            break  # Okuma sırasında değerler değişmedi; birbirlerine aittir.
    if (
        uyum is None or ilan is None or gereksinimler is None or cikarim is not analiz.cikarim
        or uyum.ilan_id != ilan.id or gereksinimler.ilan_id != ilan.id
    ):  # fmt: skip
        return None
    return uyum


# --- CV önerileri ---
#
# Öneriler `core.cv_oneri` ile yalnızca kurallarla, yerelde üretilir (`istemci=None`): veri dışarı
# gönderilmez, istek hakkı kullanılmaz. Model ile ifade düzenleme mevcut aktarım izninin amacı dışındadır.

ONERI_UYUM_YOK = "CV önerileri için önce güncel uyum puanını hesaplayın."
ONERI_URETILEMEDI = "CV önerileri hazırlanamadı. Lütfen uyum puanını yeniden hesaplayın."
ONERI_ESKIDI = "CV, ilan veya uyum puanı değiştiği için öneriler kaydedilmedi. Lütfen yeniden deneyin."


def oneri_gorunumu(oturum: Oturum, takip: AnalizTakibi) -> OneriSonucu | None:
    """Önerileri yalnızca güncel uyuma ve seçili ilana aitse verir; üretim veya kayıt yapmaz.

    Oturum; CV, izin, ilan, gereksinim veya uyum değişince önerileri kendisi siler. Burada ayrıca
    okunan değerlerin birbirine ait olduğu denetlenir.
    """
    uyum = uyum_gorunumu(oturum, takip)
    if uyum is None:
        return None
    while True:
        oneriler, guncel_uyum, ilan = oturum.oneriler, oturum.uyum, oturum.ilan
        if oneriler is oturum.oneriler and guncel_uyum is oturum.uyum and ilan is oturum.ilan:
            break  # Okuma sırasında değerler değişmedi; birbirlerine aittir.
    if (
        oneriler is None or guncel_uyum is not uyum or ilan is None
        or oneriler.ilan_id != ilan.id or uyum.ilan_id != ilan.id
    ):  # fmt: skip
        return None
    return oneriler


def _oneri_girdileri(oturum: Oturum) -> tuple[Any, ...]:
    """Öneri üretiminin girdileri: uyum, çıkarım, önizleme, ilan, gereksinimler ve referans tarihi."""
    return (
        oturum.uyum, oturum.cikarim, oturum.onizleme, oturum.ilan, oturum.gereksinimler, oturum.referans_tarihi
    )  # fmt: skip


def _ayni_nesneler(once: tuple[Any, ...], sonra: tuple[Any, ...]) -> bool:
    return all(a is b for a, b in zip(once, sonra, strict=True))


def onerileri_uret(oturum: Oturum, takip: AnalizTakibi) -> OneriSonucu:
    """Güncel uyum sonucundan kurallı CV önerileri üretip oturuma kaydeder.

    Aynı uyuma ait öneriler varsa yeniden üretilmez; kullanıcının kararları korunur. Referans tarihi
    uyumun hesaplandığı tarihtir; öneri motoru uyumu bu tarihle yeniden doğrular. Girdiler üretim
    sırasında değişirse sonuç kaydedilmez. Hata mesajları içerik taşımaz.
    """
    uyum = uyum_gorunumu(oturum, takip)
    if uyum is None:
        raise OturumHatasi(ONERI_UYUM_YOK)
    mevcut = oneri_gorunumu(oturum, takip)
    if mevcut is not None:
        return mevcut
    while not _ayni_nesneler(girdiler := _oneri_girdileri(oturum), _oneri_girdileri(oturum)):
        pass  # Okuma sırasında değer değişti; birbirine ait değerler için yeniden okunur.
    guncel_uyum, cikarim, onizleme, ilan, gereksinimler, referans_tarihi = girdiler
    if guncel_uyum is not uyum or None in (cikarim, onizleme, ilan, gereksinimler, referans_tarihi):
        raise OturumHatasi(ONERI_ESKIDI)
    try:
        oneriler = cv_onerileri_uret(
            cikarim.cv, onizleme, ilan, gereksinimler, uyum, referans_tarihi=referans_tarihi, istemci=None
        )
    except ValueError:
        # Doğrulama mesajları içerik taşıyabilir; kullanıcıya sabit mesaj gösterilir.
        raise OturumHatasi(ONERI_URETILEMEDI) from None
    # Üretim kilit dışında yapıldı; bu sürede CV, ilan veya uyum değiştiyse sonuç eskidir.
    if not _ayni_nesneler(girdiler, _oneri_girdileri(oturum)):
        raise OturumHatasi(ONERI_ESKIDI)
    # Bu sürede başka bir çalıştırma öneri kaydettiyse onun kararları ezilmez.
    mevcut = oneri_gorunumu(oturum, takip)
    if mevcut is not None:
        return mevcut
    oturum.onerileri_kaydet(oneriler, uyum=uyum)
    return oneriler


ONERI_BULUNAMADI = "Öneri güncel değil. Lütfen listeyi yeniden inceleyin."
_KARAR_DENEMESI = 5


def oneri_karari(oturum: Oturum, takip: AnalizTakibi, oneri_id: str, karar: Karar) -> OneriSonucu:
    """Tek bir önerinin kararını kaydeder; diğer kararlara dokunmaz ve CV'yi değiştirmez.

    Öneri kimliği içerikten türediği için eski ekrandan gelen karar başka bir öneriye yazılamaz.
    """
    for _ in range(_KARAR_DENEMESI):
        mevcut = oneri_gorunumu(oturum, takip)
        if mevcut is None or oneri_id not in {o.id for o in mevcut.oneriler}:
            break
        yeni = oneri_karari_ver(mevcut, oneri_id, karar)
        if oturum.oneri_karari_kaydet(yeni, onceki=mevcut):
            return yeni
    raise OturumHatasi(ONERI_BULUNAMADI)


# --- Hazırlık paketi ---
#
# Paket yalnızca kabul edilen önerilerden, yerelde hazırlanır. Uygulama başvuru göndermez; kullanıcı metni indirir.

PAKET_ONERI_YOK = "Hazırlık paketi için önce önerileri hazırlayın."
PAKET_ESKIDI = "Öneriler, CV veya ilan değiştiği için paket hazırlanmadı. Lütfen yeniden inceleyin."
PAKET_HAZIRLANAMADI = "Hazırlık paketi oluşturulamadı. Lütfen önerileri yeniden inceleyin."


def _paket_girdileri(oturum: Oturum, takip: AnalizTakibi) -> tuple[Any, ...]:
    """Birbirine ait güncel girdiler; sıra `paket_taslagi_hazirla` ile aynıdır, sonda referans tarihi vardır."""
    oneriler = oneri_gorunumu(oturum, takip)
    if oneriler is None:
        raise OturumHatasi(PAKET_ONERI_YOK)
    uyum, cikarim, onizleme, ilan, gereksinimler, tarih = _oneri_girdileri(oturum)
    if oneriler is not oturum.oneriler or None in (uyum, cikarim, onizleme, ilan, gereksinimler, tarih):
        raise OturumHatasi(PAKET_ESKIDI)
    return cikarim.cv, onizleme, ilan, gereksinimler, uyum, oneriler, tarih


def paket_taslagi(oturum: Oturum, takip: AnalizTakibi) -> PaketTaslagi:
    """Kabul edilen önerilerden onaya sunulacak taslağı hazırlar; oturuma kayıt yapmaz."""
    *girdiler, tarih = _paket_girdileri(oturum, takip)
    try:
        return paket_taslagi_hazirla(*girdiler, referans_tarihi=tarih)
    except ValueError:  # PaketHatasi dahil; ayrıntı içerik taşıyabilir.
        raise OturumHatasi(PAKET_HAZIRLANAMADI) from None


def paket_olustur(
    oturum: Oturum, takip: AnalizTakibi, gosterilen_ozet: str, dusuk_uyum_onayi: bool = False
) -> BasvuruPaketi:
    """Kullanıcının gördüğü taslağa verdiği onayla paketi oluşturup oturuma kaydeder.

    Taslak bu sırada değiştiyse özet uyuşmaz ve paket oluşmaz. Oturum paketi ayrıca yeniden doğrular.
    """
    *girdiler, tarih = _paket_girdileri(oturum, takip)
    onay = PaketOnayi(taslak_ozeti=gosterilen_ozet, onaylandi=True, dusuk_uyum_onayi=dusuk_uyum_onayi)
    try:
        paket = basvuru_paketi_olustur(*girdiler, onay, referans_tarihi=tarih)
    except PaketHatasi as hata:
        raise OturumHatasi(str(hata)) from None  # PaketHatasi mesajları CV veya ilan içeriği taşımaz.
    except ValueError:
        raise OturumHatasi(PAKET_HAZIRLANAMADI) from None
    oturum.paket_kaydet(paket)
    return paket


def paket_gorunumu(oturum: Oturum, takip: AnalizTakibi) -> BasvuruPaketi | None:
    """Onaylı paketi yalnızca güncel öneriler duruyorsa verir; karar değişince oturum paketi siler."""
    paket = oturum.paket
    oneriler = oneri_gorunumu(oturum, takip)
    if paket is None or oneriler is None or paket is not oturum.paket or paket.taslak.ilan_id != oneriler.ilan_id:
        return None
    return paket
