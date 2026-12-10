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
from core.cv_analiz import CVCikarimSonucu, CVGuvenlikHatasi, GozdenGecirmeOnayi, cv_bilgilerini_cikar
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
