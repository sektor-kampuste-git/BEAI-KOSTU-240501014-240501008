"""Eval sonucundaki token sayılarından analiz başına ve aylık maliyet tahmini.

    python maliyet_hesapla.py [sonuc_dosyasi]

Ağ kullanmaz. Fiyatlar 1 milyon token için USD'dir ve elle güncellenir.
"""

import json
import sys
from pathlib import Path

VARSAYILAN = Path(__file__).parent / "evals/model_eval/sonuclar/gemini-23aralik-v3.json"
# Liste fiyatı (girdi, çıktı); 23.12.2026. https://ai.google.dev/gemini-api/docs/pricing
FIYATLAR = {"gemini-3.5-flash-lite": (0.30, 2.50), "gemini-3.5-flash": (1.50, 9.00)}
CIKTI_SINIRI = 16_000


def istek_maliyeti(girdi: float, cikti: float, model: str) -> float:
    girdi_fiyati, cikti_fiyati = FIYATLAR[model]
    return (girdi * girdi_fiyati + cikti * cikti_fiyati) / 1_000_000


def ortalama_token(rapor: dict) -> tuple[float, float]:
    """Tamamlanan vaka başına ortalama; düzeltme istekleri dahildir, yanıt gelmeyen istekler 0 sayılır."""
    vakalar = [s for s in rapor["sonuclar"] if s["durum"] != "hata"]
    if not vakalar:
        raise SystemExit("Tamamlanan vaka yok.")
    return tuple(
        sum(i[alan] or 0 for s in vakalar for i in s["istekler"]) / len(vakalar) for alan in ("girdi_token", "cikti_token")
    )


def main() -> int:
    dosya = Path(sys.argv[1]) if len(sys.argv) > 1 else VARSAYILAN
    girdi, cikti = ortalama_token(json.loads(dosya.read_text(encoding="utf-8")))
    print(f"{dosya.name}: analiz başına ortalama {girdi:.0f} girdi, {cikti:.0f} çıktı tokenı")
    for model in FIYATLAR:
        analiz = istek_maliyeti(girdi, cikti, model)
        print(f"  {model}: {analiz:.4f} $ / analiz, 1.000 kullanıcı/ay (1'er analiz): {analiz * 1000:.2f} $")
    print("Aynı token sayısı varsayılmıştır; ücretsiz katmanda ödenen tutar 0 $'dır.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
