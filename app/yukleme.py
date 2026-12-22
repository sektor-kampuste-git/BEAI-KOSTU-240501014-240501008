"""Yüklenen CV dosyasını alır, ayrı işlemde okutur ve maskeli önizlemeyi oturuma yazar.

Ham dosyanın izlediği yol:
1. Streamlit dosyayı sunucu belleğinde tutar; `dosyayi_isle` okur okumaz bu depodan siler.
2. Widget'ın elindeki dosya nesnesi kapatılır ve bir sonraki çizimde yeni anahtarlı boş alan gelir.
3. Baytlar `core/cv_isci.py` işlemine boruyla aktarılır; işlem bitince onun belleği sisteme döner.
4. Bu işlemdeki son Python referansı, `dosyayi_isle` bitince bırakılır.

Ham metin bu işlemde hiç oluşmaz. Referansların bırakılması erişimi kaldırır; işletim sisteminin
belleğin üzerine yazdığı garanti edilmez. Dosya adı kişisel veri olabilir: yalnızca uzantısı kullanılır.
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Any, Literal

import streamlit as st
from starlette.formparsers import MultiPartParser
from streamlit.runtime.scriptrunner import get_script_run_ctx

from app.oturum import Oturum
from core.cv_analiz import CVGuvenlikHatasi, CVOnizleme, cv_onizleme_hazirla
from core.cv_metin import MAX_DOSYA_BOYUTU

# Web sunucusu 1 MB'den büyük yüklemeleri geçici dosyaya yazar; izin verilen en büyük dosya bellekte kalsın.
MultiPartParser.spool_max_size = MAX_DOSYA_BOYUTU + 1024 * 1024

_ISCI = Path(__file__).resolve().parent.parent / "core" / "cv_isci.py"
# İşlemci sınırından uzundur: bekleyerek takılan işlemi de sonlandırır.
ISLEM_SURESI_SN = 15
# Kullanıcı verisi tutmaz; bütün oturumlarda aynı anda çalışan okuma işlemlerini sınırlar.
_ESZAMANLI = BoundedSemaphore(2)
_SIRA_BEKLEME_SN = 20

_TAKIP_ANAHTARI = "beai_yukleme_takibi"
_SINIR_HATASI = "Dosya güvenli sınırlar içinde okunamadı. Daha sade bir PDF veya DOCX deneyin."
_YOGUNLUK_HATASI = "Şu anda çok sayıda dosya okunuyor. Lütfen biraz sonra yeniden deneyin."
_GENEL_HATA = "Dosya okunamadı. Lütfen yeniden deneyin."

YuklemeDurumu = Literal["bos", "suruyor", "tamamlandi", "hata"]


class YuklemeHatasi(ValueError):
    """Dosya kabul edilmedi; mesaj dosya adı veya içeriği taşımaz."""


@dataclass(repr=False)
class YuklemeTakibi:
    """Tek oturumun yükleme sırası ve son durumu; dosya adı veya içeriği tutulmaz."""

    durum: YuklemeDurumu = "bos"
    hata: str | None = None
    _sira: int = 0
    _kilit: Any = field(default_factory=Lock)

    @property
    def anahtar(self) -> str:
        """Yükleme alanının anahtarı; her yüklemede değişir ve alan boşalır."""
        return f"cv_dosyasi_{self._sira}"

    def basla(self, anahtar: str) -> int | None:
        """Yeni yüklemeye sıra verir; aynı alandaki dosya zaten alındıysa None döner."""
        with self._kilit:
            if anahtar != self.anahtar:
                return None
            self._sira += 1
            self.durum, self.hata = "suruyor", None
            return self._sira

    def bitir(self, sira: int, oturum: Oturum, sonuc: CVOnizleme | str) -> None:
        """Yalnızca en son yüklemenin sonucunu yazar. Hata (`str`) oturumdaki CV'yi değiştirmez.

        Kilit sırası her zaman takip → oturumdur; oturum takip kilidini hiç almaz.
        """
        with self._kilit:
            if sira != self._sira:
                return
            if isinstance(sonuc, str):
                self.durum, self.hata = "hata", sonuc
            else:
                oturum.cv_yukle(sonuc)
                self.durum = "tamamlandi"

    def iptal_et(self) -> None:
        """Süren yüklemenin sonucunu geçersiz kılar; veriler silindikten sonra CV geri yazılamaz."""
        with self._kilit:
            self._sira += 1
            self.durum, self.hata = "bos", None


def yukleme_takibi_al() -> YuklemeTakibi:
    """Bu tarayıcı oturumunun yükleme takibini döndürür."""
    if _TAKIP_ANAHTARI not in st.session_state:
        st.session_state[_TAKIP_ANAHTARI] = YuklemeTakibi()
    return st.session_state[_TAKIP_ANAHTARI]


def onizleme_uret(uzanti: str, icerik: bytes) -> CVOnizleme:
    """Dosyayı süre sınırlı ayrı işlemde okutup maskeletir; kabul edilmezse YuklemeHatasi verir."""
    if not _ESZAMANLI.acquire(timeout=_SIRA_BEKLEME_SN):
        raise YuklemeHatasi(_YOGUNLUK_HATASI)
    cikti = None
    try:
        # `run`, süre dolunca işlemi SIGKILL ile öldürür ve kapanmasını bekler.
        islem = subprocess.run(
            [sys.executable, "-I", "-B", str(_ISCI), uzanti],
            input=icerik,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # Okuyucu uyarıları CV içeriği taşıyabilir.
            timeout=ISLEM_SURESI_SN,
            # API anahtarları aktarılmaz; bu ikisi bazı Linux kurulumlarında ve Windows'ta Python için gereklidir.
            env={ad: os.environ[ad] for ad in ("LD_LIBRARY_PATH", "SYSTEMROOT") if ad in os.environ},
            check=False,
        )
        if islem.returncode == 0:
            cikti = json.loads(islem.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        pass  # Özgün istisna işlem çıktısını taşıyabilir; aşağıda sabit mesaj verilir.
    finally:
        _ESZAMANLI.release()

    if cikti is None:
        raise YuklemeHatasi(_SINIR_HATASI)
    if "hata" in cikti:
        raise YuklemeHatasi(cikti["hata"])
    onizleme = None
    try:
        onizleme = cv_onizleme_hazirla(cikti["metin"])
    except CVGuvenlikHatasi:
        pass
    if onizleme is None:
        raise YuklemeHatasi(_GENEL_HATA)
    return onizleme


def _depodan_sil(dosya_kimligi: str) -> None:
    """Dosyayı Streamlit'in sunucu belleğindeki deposundan siler.

    Streamlit'in açık bir silme işlevi yoktur; iç arayüz yalnızca burada kullanılır.
    """
    baglam = get_script_run_ctx()
    if baglam is None:
        raise RuntimeError("Streamlit oturumu bulunamadı.")
    baglam.uploaded_file_mgr.remove_file(session_id=baglam.session_id, file_id=dosya_kimligi)


def dosyayi_isle(dosya: Any, anahtar: str, oturum: Oturum, takip: YuklemeTakibi) -> None:
    """Ham dosyayı depodan silip işler ve sonucu `takip` ile `oturum`a yazar; hata fırlatmaz.

    İçeride yeniden çizimi tetikleyebilecek Streamlit çağrısı yapılmaz: yarıda kalan betik durdurulur
    ve yükleme sonsuza kadar "sürüyor" görünürdü.
    """
    sira = takip.basla(anahtar)
    sonuc: CVOnizleme | str = _GENEL_HATA
    try:
        try:
            uzanti, icerik = Path(dosya.name).suffix.lower(), dosya.getvalue()
        finally:
            dosya.close()
            _depodan_sil(dosya.file_id)
        if sira is not None:
            sonuc = onizleme_uret(uzanti, icerik)
    except YuklemeHatasi as hata:
        sonuc = str(hata)
    except Exception:
        pass  # Beklenmeyen hatanın ayrıntısı dosya adı veya içerik taşıyabilir; loglanmaz.
    finally:
        if sira is not None:
            takip.bitir(sira, oturum, sonuc)
