"""Gerçek openai + instructor yolunun yerel HTTP sunucusuyla testleri; dış ağ ve gerçek API yoktur."""

import asyncio
import gc
import gzip
import json
import logging
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel, SecretStr

import core.llm as modul
from core.cv_analiz import GozdenGecirmeOnayi, cv_bilgilerini_cikar, cv_onizleme_hazirla
from core.cv_model import CVYapisi
from core.kullanim import ModelFiyati
from core.llm import (
    AZAMI_YANIT_BAYTI,
    GECICI_HATALAR,
    SAGLAYICI_ALAN_ADLARI,
    IslemIptalHatasi,
    IstekDenetimi,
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
        self.basliklar, self.govdeler, self.kilit = [], [], threading.Lock()
        dis = self

        class Isleyici(BaseHTTPRequestHandler):
            def do_POST(self):
                with dis.kilit:
                    dis.istek += 1
                dis.basliklar.append(dict(self.headers))
                dis.govdeler.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                try:
                    dis.yanit(self)
                except OSError:
                    dis.kopan.set()

            def log_message(self, *_):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Isleyici)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True).start()

    def ayarlar(self, zaman_asimi=5.0, toplam_sure=10.0, saglayici="openrouter", **ek):
        # Adres doğrulaması yalnızca sağlayıcıya izin verir; yerel sunucu için atlanır.
        return LLMAyarlari.model_construct(
            saglayici=saglayici,
            base_url=f"http://127.0.0.1:{self.http.server_port}/v1",
            api_key=SecretStr(ANAHTAR),
            model="m",
            zaman_asimi=zaman_asimi,
            toplam_sure=toplam_sure,
            **ek,
        )

    def istemci(self, *args, **kwargs):
        return LLMIstemcisi(self.ayarlar(*args, **kwargs))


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


# --- Denetimli istekler: izin, hata türü, kullanım kaydı ve iptal ---

KANARYA = "CVKANARYA-Ornek"
USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200}


class Denetim:
    """Her HTTP isteğinden önce çağrılır; `izinler` kadar isteğe izin verir."""

    def __init__(self, izinler=99, hata=None):
        self.once_sayisi, self.kayitlar, self.gecerli = 0, [], True
        self.izinler, self.hata = izinler, hata or LLMHatasi("dur", tur="sinir")
        self.nesne = IstekDenetimi(once=self.once, gecerli=lambda: self.gecerli, kaydet=self.kayitlar.append)

    def once(self):
        self.once_sayisi += 1
        if self.once_sayisi > self.izinler:
            raise self.hata

    @property
    def sonuclar(self):
        return [k.sonuc for k in self.kayitlar]


def ham(icerik=None, finish="stop", usage=USAGE, model="m", **ek):
    """Sağlayıcı yanıtının gövdesi; `ek` üst düzey alanları değiştirir."""
    yanit = json.loads(govde({"deger": 3} if icerik is None else icerik))
    yanit["choices"][0]["finish_reason"] = finish
    return json.dumps(yanit | {"usage": usage, "model": model} | ek).encode()


def sirayla(*yanitlar):
    kalan = list(yanitlar)
    return lambda h: (kalan.pop(0) if len(kalan) > 1 else kalan[0])(h)


def iste(sunucu, denetim, **ayar):
    return sunucu.istemci(**ayar).yapilandirilmis_yanit(Cikti, "s", KANARYA, denetim=denetim.nesne)


def denetimli_hata(sunucu, denetim, **ayar):
    with pytest.raises(LLMHatasi) as hata:
        iste(sunucu, denetim, **ayar)
    assert hata.value.__cause__ is None and hata.value.__context__ is None
    assert KANARYA not in str(hata.value) and ANAHTAR not in str(hata.value)
    return hata.value


@pytest.mark.parametrize("saglayici, kaynak", [("openrouter", "saglayici"), ("gemini", "hesaplanan")])
def test_basarili_istek_kullanimiyla_kaydedilir(sunucu, saglayici, kaynak):
    fiyat = ModelFiyati(model="m", girdi=Decimal("0.30"), cikti=Decimal("2.50"))
    sunucu.yanit = json_yanit(ham(usage=USAGE | {"cost": 0.0012}))
    d = Denetim()
    assert iste(sunucu, d, saglayici=saglayici, fiyat=fiyat).deger == 3
    (k,) = d.kayitlar
    assert (k.saglayici, k.istenen_model, k.donen_model, k.sonuc) == (saglayici, "m", "m", "basarili")
    assert (k.girdi_token, k.cikti_token, k.toplam_token, k.maliyet_kaynagi) == (1000, 200, 1200, kaynak)
    assert k.maliyet == (Decimal("0.0012") if saglayici == "openrouter" else Decimal("0.0008"))
    assert sunucu.istek == d.once_sayisi == 1 and k.sure_ms >= 0


def test_openrouter_veri_toplayan_saglayicilari_dislar_gemini_bu_alani_almaz(sunucu):
    sunucu.yanit = sirayla(json_yanit({"deger": "x"}), json_yanit({"deger": 3}))
    iste(sunucu, Denetim())
    assert [g["provider"] for g in sunucu.govdeler] == [{"data_collection": "deny"}] * 2
    iste(sunucu, Denetim(), saglayici="gemini")
    assert "provider" not in sunucu.govdeler[-1]


HTTP_TURLERI = {
    300: "istek", 400: "istek", 401: "yetki", 402: "kredi", 403: "yetki", 404: "bulunamadi", 409: "istek",
    413: "istek", 422: "istek", 408: "zaman_asimi", 429: "hiz_siniri", 500: "sunucu", 502: "sunucu",
    503: "sunucu", 504: "sunucu", 529: "sunucu",
}  # fmt: skip


@pytest.mark.parametrize("durum, tur", HTTP_TURLERI.items())
def test_http_hatasi_tek_istekte_turuyle_doner(sunucu, durum, tur):
    # Gemini hata gövdesini liste içinde gönderebiliyor; tür HTTP durumundan bulunur.
    govde_ = json.dumps([{"error": {"code": durum, "message": KANARYA}}]).encode()
    sunucu.yanit = json_yanit(govde_, durum, Retry_After=1, x_should_retry="true")
    d = Denetim()
    assert denetimli_hata(sunucu, d).tur == tur
    assert sunucu.istek == 1 and d.sonuclar == [tur] and d.kayitlar[0].maliyet is None


def test_yalnizca_erisim_hatalari_gecicidir():
    assert GECICI_HATALAR == {"zaman_asimi", "baglanti", "hiz_siniri", "sunucu"}


def secim_hatasi(kod):
    yanit = json.loads(ham())
    yanit["choices"][0] |= {"finish_reason": "error", "error": {"code": kod, "message": KANARYA}}
    return json.dumps(yanit).encode()


@pytest.mark.parametrize(
    "icerik, tur",
    [
        (b'{"error": {"code": 503, "message": "x"}}', "sunucu"),
        (b'{"error": {"code": "429"}}', "hiz_siniri"),
        (b'[{"error": {"code": 429}}]', "hiz_siniri"),
        (b'{"error": {"code": 402}}', "kredi"),
        (b'{"error": {"code": true}}', "saglayici_hatasi"),
        (b'{"error": {"code": 200}}', "saglayici_hatasi"),
        (b'{"error": "x"}', "saglayici_hatasi"),
        (secim_hatasi(502), "sunucu"),
        (secim_hatasi(None), "saglayici_hatasi"),
        (ham(finish="error"), "saglayici_hatasi"),
        (b"<html>bakim</html>", "gecersiz_yanit"),
        (b"", "gecersiz_yanit"),
        (b"[]", "gecersiz_yanit"),
        (b"[" * 200_000, "gecersiz_yanit"),
        (ham(choices=[]), "gecersiz_yanit"),
        (ham(choices=None), "gecersiz_yanit"),
        (ham(finish="length"), "kesildi"),
        (ham(finish="content_filter"), "filtre"),
        (ham(finish="content_filter: SAFETY"), "filtre"),
        (ham(choices=[{"index": 0, "finish_reason": "stop", "message": {"content": "{}", "function_call": "x"}}]), "gecersiz_yanit"),
        (ham(choices=[{"index": 0, "finish_reason": "stop", "message": {"content": "{}", "tool_calls": ["x"]}}]), "gecersiz_yanit"),
        (ham(choices=[{"index": 0, "finish_reason": "stop"}]), "bos_yanit"),
        (ham(choices=[{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": " "}}]), "bos_yanit"),
        (ham(choices=[{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "refusal": "x"}}]), "filtre"),
    ],
)  # fmt: skip
def test_http_200_icindeki_sorun_duzeltme_istegi_uretmez(sunucu, icerik, tur):
    sunucu.yanit = json_yanit(icerik)
    d = Denetim()
    assert denetimli_hata(sunucu, d).tur == tur
    assert sunucu.istek == 1 and d.sonuclar == [tur]


def test_kesilen_yanitin_tokenlari_kaydedilir(sunucu):
    sunucu.yanit = json_yanit(ham(finish="length", usage=USAGE | {"cost": 0.5}))
    d = Denetim()
    denetimli_hata(sunucu, d)
    assert d.kayitlar[0].toplam_token == 1200 and d.kayitlar[0].maliyet == Decimal("0.5")


def test_gecersiz_cikti_bir_kez_duzeltilir(sunucu):
    sunucu.yanit = sirayla(json_yanit(ham({"deger": "x"})), json_yanit(ham()))
    d = Denetim()
    assert iste(sunucu, d).deger == 3
    assert d.sonuclar == ["gecersiz_cikti", "basarili"] and d.once_sayisi == 2

    sunucu.istek, sunucu.yanit, d = 0, json_yanit(ham({"deger": "x"})), Denetim()
    assert denetimli_hata(sunucu, d).tur == "gecersiz_cikti"
    assert sunucu.istek == 2 and d.sonuclar == ["gecersiz_cikti"] * 2


def test_duzeltme_sirasindaki_gecici_hata_turunu_korur(sunucu):
    sunucu.yanit = sirayla(json_yanit(ham({"deger": "x"})), json_yanit(b"{}", 503))
    d = Denetim()
    assert denetimli_hata(sunucu, d).tur == "sunucu" and d.sonuclar == ["gecersiz_cikti", "sunucu"]


@pytest.mark.parametrize("izinler", [0, 1])
def test_izin_verilmeyen_istek_gonderilmez_ve_hata_turu_korunur(sunucu, izinler):
    sunucu.yanit = json_yanit(ham({"deger": "x"}))
    d = Denetim(izinler, IslemIptalHatasi("iptal"))
    hata = denetimli_hata(sunucu, d)
    assert type(hata) is IslemIptalHatasi and hata.tur == "iptal"
    assert sunucu.istek == izinler and d.sonuclar == ["gecersiz_cikti"] * izinler


def test_izin_denetimi_beklenmedik_hata_verirse_istek_gonderilmez(sunucu):
    d = Denetim(0, RuntimeError(KANARYA))
    assert type(denetimli_hata(sunucu, d)) is IslemIptalHatasi and sunucu.istek == 0


def test_enjekte_sdk_yolunda_da_izin_aranir():
    d = Denetim(0, IslemIptalHatasi("iptal"))
    istemci = LLMIstemcisi(LLMAyarlari.model_construct(saglayici="gemini", model="m", max_tokens=None), object())
    with pytest.raises(IslemIptalHatasi):
        istemci.yapilandirilmis_yanit(Cikti, "s", "k", denetim=d.nesne)


def test_zaman_asimi_ve_kopan_baglanti_turu(sunucu):
    sunucu.yanit = lambda h: time.sleep(1)
    for ayar in ({"zaman_asimi": 0.2}, {"toplam_sure": 0.3}):
        sunucu.istek, d = 0, Denetim()
        assert denetimli_hata(sunucu, d, **ayar).tur == "zaman_asimi"
        assert sunucu.istek == 1 and d.sonuclar == ["zaman_asimi"] and d.kayitlar[0].maliyet is None

    sunucu.istek, sunucu.yanit, d = 0, lambda h: h.connection.close(), Denetim()
    assert denetimli_hata(sunucu, d).tur == "baglanti" and sunucu.istek == 1 and d.sonuclar == ["baglanti"]


def test_yanit_govdesi_yarida_kesilirse_baglanti_hatasidir(sunucu):
    sunucu.yanit = json_yanit(b"{", Content_Length=500)
    d = Denetim()
    assert denetimli_hata(sunucu, d).tur == "baglanti" and d.sonuclar == ["baglanti"]


@pytest.mark.parametrize("yanit", [lambda h: time.sleep(5), damlatan({"deger": 3}, 5)])
def test_onay_iptali_suren_baglantiyi_keser(sunucu, yanit):
    sunucu.yanit, d = yanit, Denetim()
    threading.Timer(0.3, lambda: setattr(d, "gecerli", False)).start()
    bas = time.monotonic()
    assert type(denetimli_hata(sunucu, d)) is IslemIptalHatasi
    assert time.monotonic() - bas < 1.5 and sunucu.istek == 1
    assert d.sonuclar == ["iptal"] and d.kayitlar[0].maliyet is None


def test_yanitla_ayni_anda_iptal_edilen_islem_sonuc_dondurmez(sunucu):
    d = Denetim()

    def yanit(h):
        d.gecerli = False
        json_yanit(ham())(h)

    sunucu.yanit = yanit
    assert denetimli_hata(sunucu, d).tur == "iptal" and d.kayitlar[0].toplam_token == 1200


def test_gecerlilik_denetimi_hata_verirse_islem_durur(sunucu):
    sunucu.yanit, d = damlatan({"deger": 3}, 3), Denetim()

    def patla():
        raise RuntimeError(KANARYA)

    with pytest.raises(IslemIptalHatasi):
        sunucu.istemci().yapilandirilmis_yanit(
            Cikti, "s", "k", denetim=IstekDenetimi(d.once, patla, d.kayitlar.append)
        )
    assert d.sonuclar == ["iptal"]


@pytest.mark.parametrize(
    "usage",
    [None, "x", [], {}, {"prompt_tokens": "x", "completion_tokens": None, "total_tokens": -1},
     {"prompt_tokens": 1.5, "completion_tokens": {}, "total_tokens": True, "cost": "x"},
     USAGE | {"cost": float("nan")}, USAGE | {"prompt_tokens_details": "x", "completion_tokens_details": 5}],
)  # fmt: skip
def test_bozuk_kullanim_bilgisi_gecerli_analizi_dusurmez(sunucu, usage):
    sunucu.yanit, d = sirayla(json_yanit(ham({"deger": "x"}, usage=usage)), json_yanit(ham(usage=usage))), Denetim()
    assert iste(sunucu, d).deger == 3
    assert all(k.maliyet is None for k in d.kayitlar) and d.sonuclar == ["gecersiz_cikti", "basarili"]


# --- Ağ güvenliği ---


def test_ortamdaki_vekil_sunucu_kullanilmaz(sunucu, monkeypatch):
    vekil = Sunucu()
    vekil.yanit = sunucu.yanit = json_yanit({"deger": 3})
    for ad in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(ad, raising=False)
    for ad in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(ad, f"http://127.0.0.1:{vekil.http.server_port}")
    try:
        sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k")
        iste(sunucu, Denetim())
        hata_suresi(lambda: sunucu.istemci().embed(["k"]))
        assert vekil.istek == 0 and sunucu.istek >= 3
    finally:
        vekil.http.shutdown()
        vekil.http.server_close()


def test_ortamdaki_ozel_basliklar_anahtari_ve_hedefi_degistiremez(sunucu, monkeypatch):
    monkeypatch.setenv(
        "OPENAI_CUSTOM_HEADERS", "Authorization: Bearer baska\nHost: saldirgan.example\nX-Gizli: 1\nCookie: a=b"
    )
    monkeypatch.setenv("OPENAI_ORG_ID", "kurum")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "proje")
    sunucu.yanit = json_yanit({"deger": 3})
    iste(sunucu, Denetim())
    sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k")
    hata_suresi(lambda: sunucu.istemci().embed(["k"]))
    for basliklar in sunucu.basliklar:
        b = {ad.lower(): deger for ad, deger in basliklar.items()}
        assert b["authorization"] == f"Bearer {ANAHTAR}" and b["host"] == f"127.0.0.1:{sunucu.http.server_port}"
        assert b["accept-encoding"] == "identity"
        assert not [ad for ad in b if ad.startswith(("openai", "x-", "cookie"))]


@pytest.mark.parametrize("degisim", [("127.0.0.1", "localhost"), ("http://", "https://")])
def test_ayni_portta_baska_sunucu_veya_protokole_istek_gitmez(sunucu, degisim):
    istemci, d = sunucu.istemci(), Denetim()
    istemci._sdk.base_url = istemci.ayarlar.base_url.replace(*degisim)
    with pytest.raises(LLMHatasi):
        istemci.yapilandirilmis_yanit(Cikti, "s", "k", denetim=d.nesne)
    assert d.once_sayisi == sunucu.istek == 0


def test_ayni_adrese_yonlendirme_de_izlenmez(sunucu):
    sunucu.yanit = json_yanit(b"", 307, Location="/v1/chat/completions")
    hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k"))
    assert sunucu.istek == 1


def test_sertifika_dogrulamasi_ve_baglanma_suresi_aciktir(sunucu, monkeypatch):
    import ssl

    http = modul._http_istemcisi(sunucu.ayarlar(), 10, None)
    assert http.follow_redirects is False and http.trust_env is False
    baglam = http._transport._pool._ssl_context
    assert baglam.verify_mode == ssl.CERT_REQUIRED and baglam.check_hostname

    sureler, ozgun_istemci = [], modul._http_istemcisi

    def kaydeden(*args):
        istemci = ozgun_istemci(*args)

        async def kanca(istek):
            sureler.append(istek.extensions["timeout"])

        istemci.event_hooks["request"].append(kanca)
        return istemci

    monkeypatch.setattr(modul, "_http_istemcisi", kaydeden)
    sunucu.yanit = json_yanit(ham())
    iste(sunucu, Denetim(), zaman_asimi=90, toplam_sure=90)
    assert (sureler[0]["connect"], sureler[0]["read"]) == (10, 90)


def test_istek_yalnizca_ayarlardaki_adrese_gider(sunucu):
    diger = Sunucu()
    diger.yanit = json_yanit({"deger": 3})
    istemci = sunucu.istemci()
    istemci._sdk.base_url = f"http://127.0.0.1:{diger.http.server_port}/v1"
    try:
        with pytest.raises(LLMHatasi):
            istemci.yapilandirilmis_yanit(Cikti, "s", "k", denetim=Denetim().nesne)
        hata_suresi(lambda: istemci.yapilandirilmis_yanit(Cikti, "s", "k"))
        assert diger.istek == sunucu.istek == 0
    finally:
        diger.http.shutdown()
        diger.http.server_close()


def parcali(veri):
    """Content-Length göndermeden yazar; sınır gövde okunurken uygulanmalıdır."""

    def yanit(h):
        h.send_response(200)
        h.end_headers()
        for _ in range(0, len(veri), 65536):
            h.wfile.write(veri[_ : _ + 65536])

    return yanit


def test_iki_mb_ustu_yanit_reddedilir(sunucu):
    assert AZAMI_YANIT_BAYTI == 2 * 1024 * 1024
    tam = ham()
    tam += b" " * (AZAMI_YANIT_BAYTI - len(tam))
    for yap in (json_yanit, parcali):
        sunucu.istek, sunucu.yanit = 0, yap(tam)
        assert iste(sunucu, Denetim()).deger == 3
        sunucu.yanit, d = yap(tam + b" "), Denetim()
        assert denetimli_hata(sunucu, d).tur == "gecersiz_yanit" and sunucu.istek == 2
        assert d.sonuclar == ["gecersiz_yanit"]
        hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k", deneme=0))


@pytest.mark.parametrize("kodlama", ["gzip", "deflate", "br", "GZIP", "identity, gzip"])
def test_sikistirilmis_yanit_acilmadan_reddedilir(sunucu, kodlama):
    sunucu.yanit, d = json_yanit(gzip.compress(ham() + b" " * 50_000_000), Content_Encoding=kodlama), Denetim()
    assert denetimli_hata(sunucu, d).tur == "gecersiz_yanit" and sunucu.istek == 1


def test_denetimsiz_yolda_da_sikistirilmis_ve_buyuk_yanit_reddedilir(sunucu, monkeypatch):
    vektor = json.dumps({"object": "list", "model": "m", "data": [{"index": 0, "embedding": [1.0, 2.0]}]}).encode()
    sunucu.yanit = json_yanit(vektor)
    assert sunucu.istemci().embed(["k"]) == [[1.0, 2.0]]
    sunucu.yanit = json_yanit(gzip.compress(vektor), Content_Encoding="gzip")
    hata_suresi(lambda: sunucu.istemci().embed(["k"]))
    sunucu.yanit = json_yanit(gzip.compress(ham()), Content_Encoding="gzip")
    hata_suresi(lambda: sunucu.istemci().yapilandirilmis_yanit(Cikti, "s", "k"))
    assert modul.AZAMI_EMBEDDING_BAYTI == 16 * 1024 * 1024
    sunucu.yanit = json_yanit(vektor)
    monkeypatch.setattr(modul, "AZAMI_EMBEDDING_BAYTI", len(vektor) - 1)
    hata_suresi(lambda: sunucu.istemci().embed(["k"]))


def test_sikistirilmis_http_hatasi_turunu_korur(sunucu):
    sunucu.yanit, d = json_yanit(gzip.compress(b"{}"), 503, Content_Encoding="gzip"), Denetim()
    assert denetimli_hata(sunucu, d).tur == "sunucu"


def test_gecersiz_sertifika_gecici_hata_sayilmaz(sunucu, monkeypatch):
    import ssl

    def patla(*_, **__):
        raise ssl.SSLCertVerificationError("sertifika")

    monkeypatch.setattr("httpx2.AsyncHTTPTransport.handle_async_request", patla)
    assert denetimli_hata(sunucu, Denetim()).tur == "sertifika"


@pytest.mark.parametrize(
    "yanit, sure",
    [
        (json_yanit(json.dumps({"error": {"message": KANARYA}}).encode(), 400), 5),
        (json_yanit(json.dumps({"error": {"message": KANARYA, "code": 503}}).encode()), 5),
        (json_yanit(json.dumps({"error": {"message": KANARYA}}).encode(), 500, Set_Cookie=KANARYA), 5),
        (json_yanit({"deger": KANARYA}), 5),
        (json_yanit(KANARYA.encode()), 5),
        (json_yanit(ham({"deger": KANARYA}, finish="length", model=KANARYA)), 5),
        (damlatan({"deger": KANARYA}, 2), 0.3),
        (lambda h: h.connection.close(), 5),
        (None, 5),
    ],
)
@pytest.mark.parametrize("denetimli", [True, False])
def test_hicbir_log_cv_yanit_veya_anahtar_icermez(sunucu, caplog, capfd, monkeypatch, yanit, sure, denetimli):
    monkeypatch.setenv("OPENAI_LOG", "debug")
    caplog.set_level(logging.DEBUG)
    for ad in ("openai", "instructor", "httpx", "httpx2", "httpcore", "httpcore2", "asyncio"):
        monkeypatch.setattr(logging.getLogger(ad), "level", logging.DEBUG)
    d = Denetim()
    if yanit is None:  # Yanıt beklenirken onay iptali
        yanit = damlatan({"deger": KANARYA}, 2)
        threading.Timer(0.3, lambda: setattr(d, "gecerli", False)).start()
        sure = 5 if denetimli else 0.5
    sunucu.yanit = yanit
    with pytest.raises(LLMHatasi):
        sunucu.istemci(toplam_sure=sure).yapilandirilmis_yanit(
            Cikti, KANARYA, KANARYA, denetim=d.nesne if denetimli else None
        )
    gc.collect()
    cikti = capfd.readouterr()
    dokum = caplog.text + cikti.out + cikti.err + "".join(k.log_satiri() for k in d.kayitlar)
    assert KANARYA not in dokum and ANAHTAR not in dokum
    assert not [k.name for k in caplog.records if k.name.startswith(("http", "openai")) and k.levelno < logging.WARNING]


@pytest.mark.parametrize("neden", ["dis_iptal", "izin"])
def test_iptal_edilen_gorev_bitmeden_cikilmaz_ve_hatasi_loga_dusmez(sunucu, caplog, neden):
    d = Denetim()

    async def inatci():
        try:
            await asyncio.sleep(9)
        finally:
            await asyncio.sleep(0.05)
            raise ValueError(KANARYA)

    async def calistir():
        gorev = asyncio.ensure_future(inatci())
        await asyncio.sleep(0)
        d.gecerli = neden != "izin"
        with pytest.raises((TimeoutError, modul._Durdur)):
            async with asyncio.timeout(0.1 if neden == "dis_iptal" else 5):
                await modul._gorevi_izle(gorev, modul._IslemTakibi(sunucu.ayarlar(), d.nesne))
        return gorev.done()

    assert asyncio.run(calistir()) and modul._GECERLILIK_ARALIGI == 0.25
    gc.collect()
    assert KANARYA not in caplog.text


def test_gorev_hatasi_toplanmadan_birakilmaz(sunucu, caplog):
    """Süre, görevin kendi hatasıyla aynı anda dolarsa hata metni asyncio loguna düşmemelidir."""
    sunucu.yanit = json_yanit(json.dumps({"error": {"message": KANARYA}}).encode(), 400)
    for i in range(30):
        with pytest.raises(LLMHatasi):
            iste(sunucu, Denetim(), toplam_sure=0.002 * (i + 1))
    gc.collect()
    assert KANARYA not in caplog.text and "never retrieved" not in caplog.text


def test_denetimli_istemci_calisan_dongude_ve_paralel_kullanilabilir(sunucu):
    sunucu.yanit = json_yanit(ham())
    istemci, denetimler = sunucu.istemci(), [Denetim() for _ in range(8)]

    async def hepsi():
        return await asyncio.gather(
            *(asyncio.to_thread(istemci.yapilandirilmis_yanit, Cikti, "s", "k", denetim=d.nesne) for d in denetimler)
        )

    assert [y.deger for y in asyncio.run(hepsi())] == [3] * 8
    assert all(d.sonuclar == ["basarili"] and d.once_sayisi == 1 for d in denetimler) and sunucu.istek == 8

    async def dongu_icinde():
        return istemci.yapilandirilmis_yanit(Cikti, "s", "k", denetim=denetimler[0].nesne)

    assert asyncio.run(dongu_icinde()).deger == 3


def arac_cagrili(alan):
    yanit = json.loads(ham({"deger": "x"}))
    yanit["choices"][0]["message"][alan] = KANARYA
    return json_yanit(json.dumps(yanit).encode())


@pytest.mark.parametrize("alan", ["function_call", "tool_calls"])
def test_beklenmeyen_arac_cagrisi_python_uyarisiyla_sizmaz(sunucu, recwarn, alan):
    """Düzeltme isteği mesajı yeniden yazarken Pydantic, alanın değerini uyarı olarak stderr'e basıyordu."""
    sunucu.yanit = arac_cagrili(alan)
    denetimli_hata(sunucu, Denetim())
    assert sunucu.istek == 1 and not [u for u in recwarn if KANARYA in str(u.message)]


@pytest.mark.parametrize("iptal", [True, False])
def test_yavas_dns_sure_sinirini_ve_iptali_geciktirmez(sunucu, monkeypatch, iptal):
    import socket

    ozgun, d = socket.getaddrinfo, Denetim()

    def yavas(*args, **kwargs):
        time.sleep(3)
        return ozgun(*args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", yavas)
    ayar = sunucu.ayarlar(toplam_sure=9 if iptal else 0.5)
    ayar = ayar.model_copy(update={"base_url": ayar.base_url.replace("127.0.0.1", "localhost")})
    if iptal:
        threading.Timer(0.3, lambda: setattr(d, "gecerli", False)).start()
    bas = time.monotonic()
    with pytest.raises(LLMHatasi) as hata:
        LLMIstemcisi(ayar).yapilandirilmis_yanit(Cikti, "s", "k", denetim=d.nesne)
    assert hata.value.tur == ("iptal" if iptal else "zaman_asimi")
    assert time.monotonic() - bas < 2 and sunucu.istek == 0


@pytest.mark.parametrize(
    "ad, deger",
    [("ALL_PROXY", "socks5://127.0.0.1:1"), ("HTTPS_PROXY", "bozuk://x"), ("SSL_CERT_FILE", "/olmayan/dosya"),
     ("OPENAI_CUSTOM_HEADERS", "Transfer-Encoding: chunked"), ("OPENAI_CUSTOM_HEADERS", "Content-Length: 5"),
     ("OPENAI_CUSTOM_HEADERS", "Content-Type: text/plain")],
)  # fmt: skip
def test_bozuk_ortam_ayari_istemciyi_ve_istegi_etkilemez(sunucu, monkeypatch, ad, deger):
    for vekil_disi in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(vekil_disi, raising=False)
    monkeypatch.setenv(ad, deger)
    sunucu.yanit = json_yanit(ham())
    assert iste(sunucu, Denetim()).deger == 3
    b = {ad.lower(): deger for ad, deger in sunucu.basliklar[0].items()}
    assert b["content-type"] == "application/json" and "transfer-encoding" not in b
