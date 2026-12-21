"""Bütün testlerde gerçek API çağrısını engeller: yerel `.env` okunmaz, dış bağlantı kurulamaz."""

import os
import sys

import dotenv
import pytest

_AYAR_ONEKLERI = ("LLM_", "EMBEDDING_", "OPENAI_", "OPENROUTER_", "GEMINI_", "GOOGLE_")
_YEREL = frozenset({"", "localhost", "127.0.0.1", "::1"})
_denemeler: list[str] = []

# Test dosyaları içe aktarılmadan önce uygulanır; geliştiricinin gerçek anahtarı hiçbir teste ulaşmaz.
dotenv.load_dotenv = lambda *_, **__: False
for _ad in [ad for ad in os.environ if ad.upper().startswith(_AYAR_ONEKLERI)]:
    del os.environ[_ad]
# Yerel bir vekil sunucu üzerinden dışarı çıkılamasın.
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"


def _dis_agi_engelle(olay: str, argumanlar: tuple) -> None:
    if olay in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        adres = argumanlar[1]
        if not isinstance(adres, tuple):
            return  # Unix soketi veya zaten bağlı soket
        sunucu = adres[0]
    elif olay in ("socket.getaddrinfo", "socket.gethostbyname"):
        sunucu = argumanlar[0]
    else:
        return
    sunucu = sunucu.decode(errors="replace") if isinstance(sunucu, bytes) else sunucu or ""
    if sunucu not in _YEREL:
        _denemeler.append(sunucu)
        raise RuntimeError("Testlerde dış ağ bağlantısı kapalıdır.")


sys.addaudithook(_dis_agi_engelle)


@pytest.fixture(autouse=True)
def dis_ag_denemeleri():
    """Uygulama bağlantı hatasını yakalasa bile dış bağlantı deneyen test başarısız olur."""
    _denemeler.clear()
    yield _denemeler
    assert not _denemeler, f"Test dış ağa bağlanmayı denedi: {sorted(set(_denemeler))}"


# Testler dosya adına göre türlerine ayrılır: `pytest -m birim`, `-m entegrasyon` veya `-m arayuz`.
_ARAYUZ = frozenset({"test_arayuz", "test_bilesenler", "test_ekranlar"})
_ENTEGRASYON = frozenset(
    {"test_akis", "test_cv_entegrasyon", "test_cv_isci", "test_llm_yerel_sunucu", "test_uyum_entegrasyon", "test_yukleme"}
)


def pytest_configure(config):
    config.addinivalue_line("markers", "birim: tek modülü sınayan testler")
    config.addinivalue_line("markers", "entegrasyon: birden çok katmanı veya ayrı işlemi birlikte sınayan testler")
    config.addinivalue_line("markers", "arayuz: Streamlit ekranlarını sınayan testler")


def pytest_collection_modifyitems(items):
    for oge in items:
        ad = oge.path.stem
        oge.add_marker("arayuz" if ad in _ARAYUZ else "entegrasyon" if ad in _ENTEGRASYON else "birim")
