"""CV dosyasını ayrı bir işlemde okuyup maskeleyen betik; `app/yukleme.py` tarafından başlatılır.

Dosya standart girdiden alınır. Çıktı tek bir JSON nesnesidir: `{"metin": ...}` maskeli metni,
`{"hata": ...}` dosya içeriği taşımayan sabit bir mesajı verir. Ham metin bu işlemden çıkmaz.

PDF ve DOCX okuyucuları, küçük ama kötü niyetli bir dosyada dakikalarca çalışabilir veya gigabaytlarca
bellek isteyebilir. Bu yüzden sınırlar, dosya okunmadan önce işletim sistemine bildirilir.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

ISLEMCI_SINIRI_SN = 10
# Yalnızca Linux'ta uygulanır; macOS bu sınırı desteklemez.
BELLEK_SINIRI = 768 * 1024 * 1024

_SATIR_SONU = re.compile("\r\n|[\r\v\f\x85\u2028\u2029]")
# Unicode türü "biçim" veya "denetim" olmadığı hâlde ekranda görünmeyen karakterler.
_GORUNMEZ = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0000-\U000e0fff]"
)


def sinirlari_uygula() -> None:
    if sys.platform == "win32":
        return  # Windows'ta bu sınırlar yoktur; yalnızca üst işlemin süre sınırı geçerlidir.
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (ISLEMCI_SINIRI_SN, ISLEMCI_SINIRI_SN))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))  # Diske veri yazılamaz.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # Çökme dökümü ham metin taşıyabilir.
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (BELLEK_SINIRI, BELLEK_SINIRI))


def metni_temizle(metin: str) -> str:
    """Ekranda görünmeyen karakterleri siler; kullanıcı, göremediği bir metni onaylamamalıdır.

    Maskelemeden önce uygulanır: araya giren görünmez karakter telefon veya e-postayı gizleyebilir.
    """
    metin = _GORUNMEZ.sub("", _SATIR_SONU.sub("\n", metin))
    metin = "".join(k for k in metin if k in "\n\t" or unicodedata.category(k) not in ("Cc", "Cf"))
    return unicodedata.normalize("NFC", metin).replace("＠", "@").replace("﹫", "@")


def isle(uzanti: str, icerik: bytes) -> dict[str, str]:
    from core.cv_metin import MAX_METIN_UZUNLUGU, cv_dosyasindan_metin_cikar
    from core.kisisel_veri import kisisel_veri_kalmis, kisisel_verileri_maskele

    try:
        metin = cv_dosyasindan_metin_cikar(f"cv{uzanti}", icerik)
    except ValueError as hata:
        return {"hata": str(hata)}  # Okuyucunun mesajları sabittir.
    try:
        metin.encode("utf-8")
    except UnicodeEncodeError:
        return {"hata": "Dosyadaki metin geçersiz karakterler içeriyor."}

    metin = metni_temizle(metin)
    if not metin.strip():
        return {"hata": "Dosyada okunabilir metin bulunamadı."}
    maskeli = kisisel_verileri_maskele(metin)
    if len(maskeli) > MAX_METIN_UZUNLUGU:
        return {"hata": "Metin uzunluğu sınırı aşıldı."}
    if kisisel_veri_kalmis(maskeli):
        return {
            "hata": "CV’de otomatik maskelenemeyen bir numara veya e-posta benzeri ifade var. "
            "10 veya daha fazla haneli sayıları ve @ içeren ifadeleri çıkarıp yeniden deneyin."
        }
    return {"metin": maskeli}


def main() -> None:
    sinirlari_uygula()
    # Betik yalıtılmış kipte (`-I`) çalışır; proje kökü import yoluna burada eklenir.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.stdout.write(json.dumps(isle(sys.argv[1], sys.stdin.buffer.read())))


if __name__ == "__main__":
    main()
