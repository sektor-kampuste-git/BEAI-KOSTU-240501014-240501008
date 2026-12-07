"""Gerçek openai + instructor yolunun yerel HTTP sunucusuyla testleri; dış ağ ve gerçek API yoktur."""

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel, SecretStr

from core.cv_analiz import GozdenGecirmeOnayi, cv_bilgilerini_cikar, cv_onizleme_hazirla
from core.cv_model import CVYapisi
from core.llm import (
    SAGLAYICI_ALAN_ADLARI,
    LLMAyarlari,
    LLMHatasi,
    LLMIstemcisi,
    LLMYapilandirmaHatasi,
    ayarlari_yukle,
)
from core.rag import IlanIndeksi, ilanlari_yukle

ANAHTAR = "sk-test-gizli-anahtar-123"


class Cikti(BaseModel):
    deger: int


def govde(icerik):
    mesaj = {"role": "assistant", "content": json.dumps(icerik, ensure_ascii=False)}
    return json.dumps(
        {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
         "choices": [{"index": 0, "finish_reason": "stop", "message": mesaj}]}
    ).encode()  # fmt: skip


class Sunucu:
    """Her isteğe `yanit(handler)` ile cevap verir; istek ve kopan bağlantı sayısını tutar."""

    def __init__(self):
        self.istek, self.kopan, self.yanit = 0, threading.Event(), None
        dis = self

        class Isleyici(BaseHTTPRequestHandler):
            def do_POST(self):
                dis.istek += 1
                self.rfile.read(int(self.headers["Content-Length"]))
                try:
                    dis.yanit(self)
                except OSError:
                    dis.kopan.set()

            def log_message(self, *_):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Isleyici)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def istemci(self, zaman_asimi=5.0, toplam_sure=10.0):
        # Adres doğrulaması yalnızca sağlayıcıya izin verir; yerel sunucu için atlanır.
        return LLMIstemcisi(
            LLMAyarlari.model_construct(
                saglayici="openrouter",
                base_url=f"http://127.0.0.1:{self.http.server_port}/v1",
                api_key=SecretStr(ANAHTAR),
                model="m",
                zaman_asimi=zaman_asimi,
                toplam_sure=toplam_sure,
            )
        )


@pytest.fixture
def sunucu(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    s = Sunucu()
    yield s
    s.http.shutdown()
    s.http.server_close()


def json_yanit(icerik, durum=200, **basliklar):
    veri = icerik if isinstance(icerik, bytes) else govde(icerik)

    def yanit(h):
        h.send_response(durum)
        for ad, deger in ({"Content-Type": "application/json", "Content-Length": len(veri)} | basliklar).items():
            h.send_header(ad.replace("_", "-"), str(deger))
        h.end_headers()
        h.wfile.write(veri)

    return yanit


def damlatan(icerik, sure):
    """OpenRouter gibi, yanıt hazır olana kadar bağlantıyı boşluk karakteriyle canlı tutar."""

    def yanit(h):
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.end_headers()
        son = time.monotonic() + sure
        while time.monotonic() < son:
            h.wfile.write(b" ")
            h.wfile.flush()
            time.sleep(0.05)
        h.wfile.write(govde(icerik))

    return yanit


def hata_suresi(cagri):
    bas = time.monotonic()
    with pytest.raises(LLMHatasi) as hata:
        cagri()
    assert ANAHTAR not in str(hata.value) and hata.value.__cause__ is None and hata.value.__context__ is None
    return time.monotonic() - bas, str(hata.value)


# --- Dış ağ ve yönlendirme ---


@pytest.mark.parametrize("saglayici", ["openrouter", "gemini"])
def test_testlerde_gercek_saglayiciya_baglanilamaz(dis_ag_denemeleri, saglayici):
    ortam = {"LLM_PROVIDER": saglayici, "LLM_API_KEY": ANAHTAR, "LLM_MODEL": "m"}
    hata_suresi(lambda: LLMIstemcisi(ayarlari_yukle(ortam=ortam)).yapilandirilmis_yanit(Cikti, "s", "k"))
    assert set(dis_ag_denemeleri) == {SAGLAYICI_ALAN_ADLARI[saglayici]}
    dis_ag_denemeleri.clear()  # Bu testte deneme beklenir; temizlenmezse test başarısız sayılır.


def test_testlerde_yerel_env_dosyasi_okunmaz(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(f"LLM_PROVIDER=gemini\nLLM_API_KEY={ANAHTAR}\nLLM_MODEL=m\n")
    # dotenv dosyayı çalışma dizininde değil, çağıran modülün üst klasörlerinde arar.
    monkeypatch.setattr("dotenv.main.find_dotenv", lambda *_, **__: str(tmp_path / ".env"))
    with pytest.raises(LLMYapilandirmaHatasi):
        ayarlari_yukle()


@pytest.mark.parametrize("durum", [301, 302, 303, 307, 308])
def test_yonlendirme_izlenmez_ve_cv_baska_adrese_gitmez(sunucu, durum):
    diger = Sunucu()
    diger.yanit = json_yanit({"deger": 3})
    try:
        sunucu.yanit = json_yanit(b"", durum, Location=f"http://127.0.0.1:{diger.http.server_port}/v1/chat/completions")
        hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k"))
        hata_suresi(lambda: sunucu.istemci().embed(["k"]))
        assert sunucu.istek == 2 and diger.istek == 0
    finally:
        diger.http.shutdown()
        diger.http.server_close()


# --- Tarihli CV ---


def is_kaydi(**ek):
    return {"is_deneyimleri": [{"kurum": "Örnek Yazılım", "pozisyon": "Geliştirici"} | ek]}


def test_iso_tarihli_cv_gercek_instructor_yolundan_gecer(sunucu):
    metin = "Örnek Yazılım - Geliştirici\nOcak 2022 - Kasım 2025"
    sunucu.yanit = json_yanit(is_kaydi(baslangic_tarihi="2022-01-01", bitis_tarihi="2025-11-01"))
    onizleme = cv_onizleme_hazirla(metin)
    onay = GozdenGecirmeOnayi(onizleme_ozeti=onizleme.ozet, onaylandi=True)
    sonuc = cv_bilgilerini_cikar(onizleme, sunucu.istemci(), onay)
    kayit = sonuc.cv.is_deneyimleri[0]
    assert (kayit.baslangic_tarihi.isoformat(), kayit.bitis_tarihi.isoformat()) == ("2022-01-01", "2025-11-01")
    assert sunucu.istek == 1 and sonuc.dogrulanamayan_alanlar == []


@pytest.mark.parametrize(
    "icerik",
    [
        is_kaydi(baslangic_tarihi="2022-13-01"),
        is_kaydi(baslangic_tarihi="2022-02-30"),
        is_kaydi(baslangic_tarihi="2022"),
        is_kaydi(baslangic_tarihi="01.02.2022"),
        is_kaydi(baslangic_tarihi="2022-01-01T00:00:00"),
        is_kaydi(baslangic_tarihi=1640995200),
        is_kaydi(baslangic_tarihi=True),
        is_kaydi(baslangic_tarihi="1800-01-01"),
        is_kaydi(baslangic_tarihi="2024-01-01", bitis_tarihi="2022-01-01"),
        is_kaydi(kurum=5),
        is_kaydi(maas="1"),
        is_kaydi(aciklama="aday@example.com"),
        {"projeler": [{"ad": "X", "teknolojiler": "Python"}]},
    ],
)
def test_gecersiz_cv_yaniti_gercek_yolda_reddedilir(sunucu, icerik):
    sunucu.yanit = json_yanit(icerik)
    hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(CVYapisi, "s", "k", deneme=0))


def test_diger_modellerde_kati_dogrulama_korunur(sunucu):
    sunucu.yanit = json_yanit({"deger": "3"})
    hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k", deneme=0))


def test_tarih_alani_json_semasinda_tarih_kalir():
    alan = CVYapisi.model_json_schema()["$defs"]["IsDeneyimi"]["properties"]["baslangic_tarihi"]
    assert {"type": "string", "format": "date"} in alan["anyOf"]


# --- Toplam süre sınırı ---


def test_damlayan_yanit_toplam_sureyi_asamaz(sunucu):
    sunucu.yanit = damlatan({"deger": 3}, sure=3)
    istemci = sunucu.istemci(zaman_asimi=0.5, toplam_sure=0.8)
    sure, mesaj = hata_suresi(lambda: istemci.yapilandirilmis_yanit(Cikti, "s", "k"))
    assert sure < 2 and "süre" in mesaj
    # Bağlantı kapatılır; arka planda süren veya yeniden denenen istek kalmaz.
    assert sunucu.kopan.wait(2)
    time.sleep(0.3)
    assert sunucu.istek == 1


def test_sinir_icinde_damlayan_yanit_kabul_edilir(sunucu):
    sunucu.yanit = damlatan({"deger": 3}, sure=0.4)
    assert sunucu.istemci(zaman_asimi=0.3).yapilandirilmis_yanit(Cikti, "s", "k").deger == 3


def test_sdk_tekrar_beklemesi_toplam_sureye_dahildir(sunucu):
    sunucu.yanit = json_yanit(b"{}", 429, Retry_After=3)
    istemci = sunucu.istemci(toplam_sure=0.8)
    sure, _ = hata_suresi(lambda: istemci.yapilandirilmis_yanit(Cikti, "s", "k"))
    assert sure < 2 and sunucu.istek == 1


def test_instructor_tekrarlari_toplam_sureye_dahildir(sunucu):
    sunucu.yanit = damlatan({"deger": "gecersiz"}, sure=0.5)
    istemci = sunucu.istemci(toplam_sure=0.8)
    sure, _ = hata_suresi(lambda: istemci.yapilandirilmis_yanit(Cikti, "s", "k"))
    assert sure < 1.3 and sunucu.istek == 2


def test_tekrar_sayisi_sinirlidir(sunucu):
    sunucu.yanit = json_yanit({"deger": "gecersiz"})
    hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k"))
    assert sunucu.istek == 3  # ilk istek + en fazla iki düzeltme
    sunucu.istek, sunucu.yanit = 0, json_yanit(b"{}", 401)
    hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k"))
    assert sunucu.istek == 1


def test_embedding_zaman_asiminda_seyrek_aramaya_donulur(sunucu):
    sunucu.yanit = damlatan({}, sure=3)
    istemci = sunucu.istemci(toplam_sure=0.5)
    bas = time.monotonic()
    indeks = IlanIndeksi(ilanlari_yukle()[:2], embedder=istemci.embed)
    assert indeks.ara("Python").mod == "seyrek" and time.monotonic() - bas < 2


def test_istemci_art_arda_ve_calisan_dongu_icinde_kullanilabilir(sunucu):
    sunucu.yanit = json_yanit({"deger": 3})
    istemci = sunucu.istemci()

    async def dongu_icinde():
        return istemci.yapilandirilmis_yanit(Cikti, "s", "k")

    assert [istemci.yapilandirilmis_yanit(Cikti, "s", "k").deger for _ in range(2)] == [3, 3]
    assert asyncio.run(dongu_icinde()).deger == 3


def test_toplam_sure_ayari():
    ortam = {"LLM_PROVIDER": "openrouter", "LLM_API_KEY": ANAHTAR, "LLM_MODEL": "m"}
    assert ayarlari_yukle(ortam=ortam).toplam_sure == 120
    assert ayarlari_yukle(ortam=ortam | {"LLM_TOTAL_TIMEOUT": "45"}).toplam_sure == 45
    for ad in ("LLM_TOTAL_TIMEOUT", "LLM_TIMEOUT"):
        for deger in ("0", "-1", "inf", "nan", "abc"):
            with pytest.raises(LLMYapilandirmaHatasi):
                ayarlari_yukle(ortam=ortam | {ad: deger})


# --- Token sınırı ---


@pytest.mark.parametrize("max_tokens", [None, 256])
def test_max_tokens_yalnizca_tanimliysa_gonderilir(sunucu, monkeypatch, max_tokens):
    istekler = []
    sunucu.yanit = json_yanit({"deger": 3})
    istemci = sunucu.istemci()
    istemci.ayarlar = istemci.ayarlar.model_copy(update={"max_tokens": max_tokens})
    ozgun = istemci._sinirli_calistir

    def kaydet(islem):
        async def kaydeden(sdk):
            async def istek_kancasi(istek):
                istekler.append(json.loads(istek.content))

            sdk._client.event_hooks["request"].append(istek_kancasi)
            return await islem(sdk)

        return ozgun(kaydeden)

    monkeypatch.setattr(istemci, "_sinirli_calistir", kaydet)
    assert istemci.yapilandirilmis_yanit(Cikti, "s", "k").deger == 3
    (istek,) = istekler
    assert istek.get("max_tokens") == max_tokens and ("max_tokens" in istek) == (max_tokens is not None)


def test_token_sinirinda_kesilen_yanit_anlasilir_hata_verir(sunucu):
    yanit = json.loads(govde({}))
    yanit["choices"][0] |= {"finish_reason": "length", "message": {"role": "assistant", "content": '{"deger":'}}
    sunucu.yanit = json_yanit(json.dumps(yanit).encode())
    _, mesaj = hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k"))
    assert "token sınırında kesildi" in mesaj and sunucu.istek == 1
