"""Çevrimdışı ölçümü çalıştırır ve sonucu `sonuclar/` altına yazar.

    python -m evals.cv_cikarim.calistir gelistirme duzeltme_sonrasi

Model, ağ ve API anahtarı kullanılmaz. Sonuç dosyası CV metni içermez.
"""

import argparse
import hashlib
import json
import platform
import subprocess
import time
from importlib.metadata import version
from pathlib import Path

from core.cv_analiz import CV_CIKARIM_SISTEM_ISTEMI
from evals.cv_cikarim import olcum

KOK = Path(__file__).resolve().parents[2]


def _ozet(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()[:16]


def _commit() -> str | None:
    try:
        sonuc = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=KOK, capture_output=True, text=True)
    except OSError:
        return None
    return sonuc.stdout.strip() or None


def main() -> None:
    ayristirici = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ayristirici.add_argument("set", choices=("gelistirme", "ayrilmis"))
    ayristirici.add_argument("ad", help="sonuç dosyasının adı")
    secim = ayristirici.parse_args()

    vakalar = olcum.yukle(secim.set)
    if hatalar := olcum.etiket_hatalari(vakalar):
        raise SystemExit("\n".join(hatalar))
    bas = time.monotonic()
    sonuc = olcum.olc(vakalar)
    kaynaklar = sorted((KOK / "core").glob("*.py"))
    rapor = {
        "set": secim.set,
        "kosul": {
            "commit": _commit(),  # Commit edilmemiş değişiklikler `kod_ozeti` ile ayırt edilir.
            "kod_ozeti": _ozet(b"".join(d.read_bytes() for d in kaynaklar)),
            "veri_ozeti": _ozet(olcum.yol(secim.set).read_bytes()),
            "istem_ozeti": _ozet(CV_CIKARIM_SISTEM_ISTEMI.encode()),
            "python": platform.python_version(),
            "pydantic": version("pydantic"),
            "sure_sn": round(time.monotonic() - bas, 1),
            "model": None,
        },
        **sonuc,
    }
    hedef = Path(__file__).parent / "sonuclar" / f"{secim.set}_{secim.ad}.json"
    hedef.parent.mkdir(exist_ok=True)
    hedef.write_text(json.dumps(rapor, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for ad in ("yanlis_kabul", "dogru_kayip", "hatali_ciktida_dogru_kayip"):
        print(ad, sonuc[ad])


if __name__ == "__main__":
    main()
