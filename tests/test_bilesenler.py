"""app/bilesenler.py testleri."""

import re
from html.parser import HTMLParser

import pytest

from app import bilesenler as b
from app.tema import _KURALLAR

ZARARLI = '<script>alert(1)</script><img src=x onerror="a()"> & "Python"'

# Her bileşen, dışarıdan metin alan bütün alanlarına aynı metin verilerek üretilir.
URETICILER = {
    "durum_etiketi": lambda m: b.durum_etiketi(m),
    "kart": lambda m: b.kart(m, m, simge="belge", maddeler=[m], etiket=b.durum_etiketi(m)),
    "bos_durum": lambda m: b.bos_durum(m, m, simge="belge"),
    "bilgi_kutusu": lambda m: b.bilgi_kutusu(m),
    "tanim_paneli": lambda m: b.tanim_paneli(m, [(m, m)]),
    "akis_paneli": lambda m: b.akis_paneli(m, [m, m]),
    "satir": lambda m: b.satir_listesi([b.satir(m, m, simge="belge", etiket=b.durum_etiketi(m))]),
    "simgeli_baslik": lambda m: b.simgeli_baslik(m, simge="kalkan"),
    "onay_listesi": lambda m: b.onay_listesi([m, m]),
    "adim_listesi": lambda m: b.adim_listesi(m, [(m, m)]),
    "alt_bilgi": lambda m: b.alt_bilgi(m),
}


class Ayristirici(HTMLParser):
    def __init__(self, icerik):
        super().__init__()
        self.etiketler, self.kapananlar, self.metin = [], [], ""
        self.feed(icerik)

    def handle_starttag(self, tag, attrs):
        self.etiketler.append(tag)

    def handle_endtag(self, tag):
        self.kapananlar.append(tag)

    def handle_data(self, data):
        self.metin += data


@pytest.mark.parametrize("ad", URETICILER)
def test_disaridan_gelen_metin_html_olarak_calismaz(ad):
    zararli, duz = Ayristirici(URETICILER[ad](ZARARLI)), Ayristirici(URETICILER[ad]("metin"))
    assert zararli.etiketler == duz.etiketler and sorted(duz.etiketler) == sorted(duz.kapananlar)
    # Metin kaybolmaz veya iki kez kaçışlanmaz; kullanıcı onu yazıldığı gibi görür.
    assert zararli.metin == duz.metin.replace("metin", ZARARLI)


def test_ikon_ekran_okuyucudan_gizlidir():
    assert all('aria-hidden="true"' in b.ikon(ad) for ad in b.IKONLAR)


def test_etiketsiz_ve_maddesiz_kart_bos_oge_gostermez():
    icerik = b.kart("a", "b", simge="belge")
    assert "beai-etiket" not in icerik and "<ul>" not in icerik


def test_adimlar_sirayla_numaralanir():
    assert re.findall(r"<b>(\d)</b><strong>(\w)", b.adim_listesi("x", [("a", ""), ("b", "")])) == [("1", "a"), ("2", "b")]


def test_bilesenlerin_css_siniflari_temada_tanimlidir():
    icerik = "".join(uret("m") for uret in URETICILER.values())
    icerik += b.kart_izgarasi([]) + b.iki_sutun(b.Html(""), b.Html("")) + b.durum_etiketi("m", "vurgu")
    siniflar = {s for grup in re.findall(r'class="([^"]+)"', icerik) for s in grup.split()}
    assert {s for s in siniflar if not re.search(rf"\.{s}(?![\w-])", _KURALLAR)} == set()
