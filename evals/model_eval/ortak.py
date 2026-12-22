"""İki koşucunun ortak parçaları: istemci, puanlama ve sonuç dosyası."""

import hashlib
import json
import platform
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from app import oturum as uygulama
from core.cv_analiz import (
    CV_CIKARIM_SISTEM_ISTEMI,
    CVCikarimSonucu,
    GozdenGecirmeOnayi,
    cv_bilgilerini_cikar,
    cv_onizleme_hazirla,
)
from core.cv_model import CVYapisi
from core.llm import ayarlari_yukle
from core.rag import kucuk_harf

KOK = Path(__file__).resolve().parents[2]


class GercekIstemci(uygulama.SinirliIstemci):
    """Uygulamanın istemcisi; süre ve token sınırları aynıdır. Yalnızca istek kotası yükseltilir ve
    modelin denetimden önceki yanıtı puanlama için saklanır. Yedek sağlayıcı kullanılmaz."""

    ham: CVYapisi | None = None

    @classmethod
    def olustur(cls) -> "GercekIstemci":
        ayarlar = uygulama._sinirla(ayarlari_yukle("LLM"), uygulama.BIRINCIL_SURE_SINIRI)
        sinir = uygulama.KullanimSinirlari(oturum=10_000, gunluk=10_000)
        return cls(ayarlar, uygulama.Oturum(), sinir, uygulama.GunlukSayac())

    def yapilandirilmis_yanit(self, *args: Any, **kwargs: Any) -> Any:
        self.ham = None
        self.ham = super().yapilandirilmis_yanit(*args, **kwargs)
        return self.ham

    def kullanimi_al(self) -> list[dict]:
        """Son çağrıdan beri biriken istek kayıtlarını verir ve temizler."""
        kayitlar = [k for grup in self._oturum.kullanim_kayitlari for k in grup]
        self._oturum.kullanim_kayitlari.clear()
        return [
            {
                "donen_model": k.donen_model, "girdi_token": k.girdi_token, "cikti_token": k.cikti_token,
                "sure_ms": k.sure_ms, "sonuc": k.sonuc,
                "maliyet": None if k.maliyet is None else str(k.maliyet), "maliyet_birimi": k.birim,
            }
            for k in kayitlar
        ]  # fmt: skip


class SahteIstemci:
    """Ağ kullanmaz; verilen yanıtı döndürür. Yalnızca koşucuyu ve denetimi sınamak içindir."""

    def __init__(self) -> None:
        self.ham: CVYapisi | None = None

    def yapilandirilmis_yanit(self, tip: type, sistem: str, kullanici: str) -> Any:
        return self.ham

    def kullanimi_al(self) -> list[dict]:
        return []


def cikar(satirlar: list[str], istemci: Any) -> CVCikarimSonucu:
    """Uygulamadaki sıra: maskele, onayla, modele gönder, kaynakla karşılaştır."""
    onizleme = cv_onizleme_hazirla("\n".join(satirlar))
    # Setteki metinler kurgu olduğu için kullanıcı onayı burada otomatik verilir.
    onay = GozdenGecirmeOnayi(onizleme_ozeti=onizleme.ozet, onaylandi=True)
    return cv_bilgilerini_cikar(onizleme, istemci, onay)


def sade(deger: str | None) -> str:
    return " ".join(kucuk_harf(deger or "").split())


def kosul(veri: Path, istemci: Any) -> dict:
    """Sonucun hangi kod, veri, istem ve modelle alındığını yazar. Anahtar içermez."""

    def ozet(b: bytes) -> str:
        return hashlib.sha256(b).hexdigest()[:16]

    try:
        cikti = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=KOK, capture_output=True, text=True)
        commit = cikti.stdout.strip() or None
    except OSError:
        commit = None
    ayarlar = getattr(istemci, "ayarlar", None)
    return {
        "commit": commit,
        "kod_ozeti": ozet(b"".join(d.read_bytes() for d in sorted((KOK / "core").glob("*.py")))),
        "veri_ozeti": ozet(veri.read_bytes()),
        "istem_ozeti": ozet(CV_CIKARIM_SISTEM_ISTEMI.encode()),
        "python": platform.python_version(),
        "saglayici": ayarlar.saglayici if ayarlar else "sahte",
        "model": ayarlar.model if ayarlar else "sahte",
    }


def eskiyi_ac(hedef: Path, simdiki: dict) -> dict:
    """Yarım kalan koşuyu sürdürür; koşul değiştiyse sonuçlar karıştırılmaz."""
    if not hedef.exists():
        return {}
    eski = json.loads(hedef.read_text(encoding="utf-8"))
    ayni = ("kod_ozeti", "veri_ozeti", "istem_ozeti", "saglayici", "model")
    if any(eski["kosul"][a] != simdiki[a] for a in ayni):
        raise SystemExit(f"{hedef.name} farklı kod, veri veya modelle oluşturulmuş. Yeni bir sonuç adı verin.")
    return {s["id"]: s for s in eski["sonuclar"] if s["durum"] != "hata"}


def yaz(hedef: Path, rapor: dict) -> None:
    hedef.parent.mkdir(exist_ok=True)
    rapor = {"tarih": datetime.now().astimezone().isoformat(timespec="seconds"), **rapor}
    hedef.write_text(json.dumps(rapor, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
