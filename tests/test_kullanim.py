"""Token kaydı ve maliyet hesabı testleri; fiyatlar örnektir, ağ kullanılmaz."""

from datetime import date
from decimal import Decimal

import pytest

from core.kullanim import (
    MaliyetOzeti,
    ModelFiyati,
    Tokenlar,
    kayit_olustur,
    maliyet_ozeti,
    model_adini_temizle,
    tokenlari_oku,
)

BUGUN = date(2026, 12, 7)
FIYAT = ModelFiyati(model="m", girdi=Decimal("0.30"), cikti=Decimal("2.50"))
USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200}


def kayit(saglayici="openrouter", usage=USAGE, donen="m", fiyat=FIYAT, sonuc="basarili", bugun=BUGUN):
    return kayit_olustur(
        saglayici=saglayici, istenen_model="m", donen_model=donen, usage=usage,
        sure_ms=5, sonuc=sonuc, fiyat=fiyat, bugun=bugun,
    )  # fmt: skip


# --- Tokenlar ---


def test_tokenlar_okunur_ve_eksikler_tahmin_edilmez():
    assert tokenlari_oku(USAGE) == Tokenlar(1000, 200, 1200)
    assert tokenlari_oku({"prompt_tokens": 5}) == Tokenlar(5, None, None)
    assert [kayit(usage=u).kullanim_bilgisi for u in (USAGE, {"prompt_tokens": 5}, None)] == ["tam", "eksik", "yok"]


@pytest.mark.parametrize("deger", [True, "12", -1, 1.0, None, float("nan"), 10**4000, [], {}])
def test_gecersiz_token_bilinmiyor_sayilir(deger):
    k = kayit(usage=USAGE | {"prompt_tokens": deger})
    assert k.girdi_token is None and k.maliyet is None and k.maliyet_kaynagi == "hesaplanamadi"


@pytest.mark.parametrize("usage", [None, [], "x", 5, {}])
def test_bozuk_kullanim_nesnesi_hata_vermez(usage):
    assert kayit(usage=usage).kullanim_bilgisi == "yok"


# --- Maliyet kaynağı ---


def test_saglayicinin_bildirdigi_maliyet_gercektir_ve_fiyattan_once_gelir():
    k = kayit(usage=USAGE | {"cost": Decimal("0.00123")})
    assert (k.maliyet, k.birim, k.maliyet_kaynagi) == (Decimal("0.00123"), "kredi", "saglayici")


def test_fiyattan_hesaplanan_maliyet_tahminidir():
    k = kayit()
    # 1000 × 0,30/1M + 200 × 2,50/1M
    assert (k.maliyet, k.birim, k.maliyet_kaynagi) == (Decimal("0.0008"), "USD", "hesaplanan")


def test_gemini_dusunme_tokenlari_cikti_fiyatiyla_hesaplanir():
    k = kayit("gemini", usage=USAGE | {"total_tokens": 1700})
    assert k.maliyet == Decimal("0.00205")  # çıktı: 1700 - 1000
    assert (k.cikti_token, k.toplam_token) == (200, 1700)  # Ham alanlar değiştirilmez.


@pytest.mark.parametrize("toplam", [None, 1100])
def test_gemini_toplami_eksik_veya_tutarsizsa_maliyet_bilinmez(toplam):
    assert kayit("gemini", usage=USAGE | {"total_tokens": toplam}).maliyet is None


def test_gemini_maliyet_alani_gercek_sayilmaz():
    assert kayit("gemini", usage=USAGE | {"cost": 0}).maliyet_kaynagi == "hesaplanan"


@pytest.mark.parametrize("cost", [None, True, "0.1", -1, float("nan"), float("inf"), Decimal("1e999999"), 10**4000, [],
                                  Decimal("1e-50000000"), Decimal("0e-50000000")])
def test_gecersiz_bildirilen_maliyet_kullanilmaz(cost):
    k = kayit(usage=USAGE | {"cost": cost}, fiyat=None)
    assert k.maliyet is None and k.maliyet_kaynagi == "hesaplanamadi"


def test_kendi_anahtariyla_calisan_openrouter_ucreti_toplam_sayilmaz():
    """BYOK'ta `cost` yalnızca OpenRouter ücretidir; sağlayıcıya ödenen tutar dahil değildir."""
    assert kayit(usage=USAGE | {"cost": 0, "is_byok": True}, fiyat=None).maliyet is None


@pytest.mark.parametrize(
    "degisiklik",
    [
        {"fiyat": None},
        {"donen": "baska-model"},
        {"donen": None},
        {"usage": None},
        {"usage": USAGE | {"completion_tokens": None}},
        {"usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}},
        {"fiyat": FIYAT.model_copy(update={"son_gecerlilik": date(2026, 12, 6)})},
        {"sonuc": "filtre"},
        {"sonuc": "bos_yanit"},
    ],
)
def test_bilinmeyen_maliyet_sifir_olmaz(degisiklik):
    k = kayit(**degisiklik)
    assert k.maliyet is None and k.birim is None and k.maliyet_kaynagi == "hesaplanamadi"


def test_fiyat_son_gecerlilik_gununde_kullanilir():
    assert kayit(fiyat=FIYAT.model_copy(update={"son_gecerlilik": BUGUN})).maliyet is not None


def test_ucretsiz_model_yalnizca_acik_bilgiyle_sifirdir():
    assert kayit(usage=USAGE | {"cost": 0}).maliyet == 0
    ucretsiz = ModelFiyati(model="m", girdi=Decimal(0), cikti=Decimal(0))
    assert kayit(fiyat=ucretsiz).maliyet == 0
    assert kayit(fiyat=None).maliyet is None


def test_kesilen_yanitin_bilinen_maliyeti_kaydedilir():
    assert kayit(sonuc="kesildi").maliyet == Decimal("0.0008")


# --- Toplam ---


def test_kredi_ve_usd_toplanmaz():
    ozet = maliyet_ozeti([kayit(usage=USAGE | {"cost": Decimal("0.002")}), kayit("gemini"), kayit("gemini")])
    assert (ozet.gercek_kredi, ozet.tahmini_usd, ozet.bilinmeyen) == (Decimal("0.002"), Decimal("0.0016"), 0)
    assert ozet.metin() == "0,002 kredi (gerçek) + 0,0016 $ (tahmini)"


def test_bilinmeyen_istek_tutara_katilmaz_ve_belirtilir():
    ozet = maliyet_ozeti([kayit(usage=None, sonuc="zaman_asimi"), kayit("gemini")])
    assert ozet.bilinmeyen == 1
    assert ozet.metin() == "0,0008 $ (tahmini); maliyeti bilinmeyen 1 istek dahil değil"
    assert maliyet_ozeti([kayit(usage=None)]).metin() == "hesaplanamadı (1 istek bilinmiyor)"


def test_ekrandaki_tutar_yuvarlanir_ama_kucuk_tutar_sifir_gorunmez():
    assert MaliyetOzeti(None, Decimal("0.0022444"), 0).metin() == "0,0022 $ (tahmini)"
    assert MaliyetOzeti(None, Decimal("0.00001"), 0).metin() == "0,00001 $ (tahmini)"
    assert MaliyetOzeti(None, Decimal(0), 0).metin() == "0 $ (tahmini)"


def test_kayit_yoksa_sifir_gosterilmez_gercek_sifir_gosterilir():
    assert maliyet_ozeti([]).metin() == "kullanım kaydı yok"
    assert maliyet_ozeti([kayit(usage=USAGE | {"cost": Decimal("0.0")})]).metin() == "0 kredi (gerçek)"


def test_kucuk_tutar_us_gosterimi_olmadan_yazilir():
    assert maliyet_ozeti([kayit(usage=USAGE | {"cost": Decimal("1E-8")})]).metin() == "0,00000001 kredi (gerçek)"


# --- Güvenlik ---


@pytest.mark.parametrize("ad", ["a\nb", "\x1b[31m", "Ayşe Yılmaz", "x" * 101, "", 5, None, "a b"])
def test_guvenilmeyen_model_adi_saklanmaz(ad):
    assert model_adini_temizle(ad) is None and kayit(donen=ad).donen_model is None


def test_gecerli_model_adlari_korunur():
    for ad in ("gemini-3.5-flash-lite", "upstage/solar-pro-3:free", "~a/b-latest"):
        assert model_adini_temizle(ad) == ad
    assert model_adini_temizle("models/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"


def test_log_satiri_yalnizca_teknik_bilgi_icerir():
    satir = kayit(donen="Gizli-Ad", usage=USAGE).log_satiri()
    assert "Gizli-Ad" not in satir and "donen_model=farkli" in satir and "\n" not in satir
    assert "maliyet=hesaplanamadi" in satir and "sonuc=basarili" in satir
    assert "donen_model=ayni" in kayit().log_satiri() and "donen_model=yok" in kayit(donen=None).log_satiri()
