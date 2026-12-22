"""Sağlayıcıdan bağımsız LLM istemcisinin çevrimdışı testleri."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from core.llm import (
    SAGLAYICI_ADRESLERI,
    LLMAyarlari,
    LLMHatasi,
    LLMIstemcisi,
    LLMYapilandirmaHatasi,
    ayarlari_yukle,
    yedek_ayarlari_yukle,
)

SAHTE_ANAHTAR = "sk-test-gizli-anahtar-123"


@pytest.mark.parametrize("saglayici", ["openrouter", "gemini"])
def test_iki_saglayici_on_ayari(saglayici):
    ayarlar = ayarlari_yukle(
        ortam={
            "LLM_PROVIDER": saglayici,
            "LLM_API_KEY": SAHTE_ANAHTAR,
            "LLM_MODEL": "ornek/model",
        }
    )
    assert ayarlar.saglayici == saglayici
    assert ayarlar.base_url == SAGLAYICI_ADRESLERI[saglayici]


def test_saglayici_base_url_ile_cikarilir():
    ayarlar = ayarlari_yukle(
        ortam={
            "LLM_BASE_URL": SAGLAYICI_ADRESLERI["gemini"],
            "LLM_API_KEY": SAHTE_ANAHTAR,
            "LLM_MODEL": "m",
        }
    )
    assert ayarlar.saglayici == "gemini"


@pytest.mark.parametrize(
    "ortam",
    [
        {"LLM_PROVIDER": "openrouter", "LLM_MODEL": "m"},
        {"LLM_PROVIDER": "openrouter", "LLM_API_KEY": "buraya-anahtar", "LLM_MODEL": "m"},
        {"LLM_PROVIDER": "openrouter", "LLM_API_KEY": SAHTE_ANAHTAR},
        {"LLM_PROVIDER": "bilinmeyen", "LLM_API_KEY": SAHTE_ANAHTAR, "LLM_MODEL": "m"},
        {"LLM_PROVIDER": "gemini", "LLM_API_KEY": SAHTE_ANAHTAR, "LLM_MODEL": "m", "LLM_TIMEOUT": "-1"},
    ],
)
def test_eksik_veya_gecersiz_ayar_guvenli_hata(ortam):
    with pytest.raises(LLMYapilandirmaHatasi) as hata:
        ayarlari_yukle(ortam=ortam)
    assert SAHTE_ANAHTAR not in str(hata.value)


def test_embedding_varsayilanlari():
    ayarlar = ayarlari_yukle("EMBEDDING", ortam={"EMBEDDING_API_KEY": SAHTE_ANAHTAR})
    assert ayarlar.saglayici == "gemini"
    assert ayarlar.model == "gemini-embedding-001"


def _istemci(sdk):
    ayarlar = ayarlari_yukle(
        ortam={"LLM_PROVIDER": "openrouter", "LLM_API_KEY": SAHTE_ANAHTAR, "LLM_MODEL": "m"}
    )
    return LLMIstemcisi(ayarlar, sdk_istemcisi=sdk)


def test_anahtar_repr_ve_dokumde_gorunmez():
    istemci = _istemci(SimpleNamespace())
    assert SAHTE_ANAHTAR not in repr(istemci)
    assert SAHTE_ANAHTAR not in repr(istemci.ayarlar)
    assert SAHTE_ANAHTAR not in istemci.ayarlar.model_dump_json()


def test_gercek_sdk_istemcisi_ag_cagrisi_olmadan_kurulur():
    istemci = LLMIstemcisi(
        LLMAyarlari(
            saglayici="gemini",
            base_url=SAGLAYICI_ADRESLERI["gemini"],
            api_key=SAHTE_ANAHTAR,
            model="m",
        )
    )
    assert str(istemci._sdk.base_url).startswith(SAGLAYICI_ADRESLERI["gemini"])


class _Cikti(BaseModel):
    deger: int


def test_yapilandirilmis_yanit_dogrulanir(monkeypatch):
    istemci = _istemci(SimpleNamespace())
    cagrilar = {}

    def sahte_create(**kwargs):
        cagrilar.update(kwargs)
        return kwargs["response_model"](deger=3)

    monkeypatch.setattr(
        istemci,
        "_instructor",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=sahte_create))
        ),
    )
    sonuc = istemci.yapilandirilmis_yanit(_Cikti, "sistem", "kullanici")
    assert sonuc == _Cikti(deger=3)
    assert cagrilar["model"] == "m"
    assert cagrilar["messages"][0] == {"role": "system", "content": "sistem"}


def test_yapilandirilmis_yanit_hatasi_icerik_sizdirmaz(monkeypatch):
    istemci = _istemci(SimpleNamespace())

    def patlayan(**_):
        raise RuntimeError(f"istem: aday@example.test anahtar={SAHTE_ANAHTAR}")

    monkeypatch.setattr(
        istemci,
        "_instructor",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=patlayan))
        ),
    )
    with pytest.raises(LLMHatasi) as hata:
        istemci.yapilandirilmis_yanit(_Cikti, "s", "k")
    assert SAHTE_ANAHTAR not in str(hata.value)
    assert "aday@example.test" not in str(hata.value)
    assert hata.value.__cause__ is None and hata.value.__context__ is None


def _embedding_sdk(vektorler):
    data = [
        SimpleNamespace(index=i, embedding=v) for i, v in reversed(list(enumerate(vektorler)))
    ]
    return SimpleNamespace(
        embeddings=SimpleNamespace(create=lambda **_: SimpleNamespace(data=data))
    )


def test_embedding_sira_korunur():
    istemci = _istemci(_embedding_sdk([[1.0, 0.0], [0.0, 1.0]]))
    assert istemci.embed(["a", "b"]) == [[1.0, 0.0], [0.0, 1.0]]


def test_embedding_eksik_yanit_hata():
    istemci = _istemci(_embedding_sdk([[1.0]]))
    with pytest.raises(LLMHatasi):
        istemci.embed(["a", "b"])


# --- Adres doğrulaması (regresyon): anahtar yalnızca sağlayıcıya HTTPS ile gider ---


@pytest.mark.parametrize(
    "saglayici, adres",
    [
        ("openrouter", "http://openrouter.ai/api/v1"),
        ("openrouter", "https://openrouter.ai.saldirgan.example/api/v1"),
        ("openrouter", "https://saldirgan.example/?https://openrouter.ai/api/v1"),
        ("openrouter", "https://kullanici:sifre@openrouter.ai/api/v1"),
        ("openrouter", "https://openrouter.ai:8443/api/v1"),
        ("openrouter", SAGLAYICI_ADRESLERI["gemini"]),
        ("gemini", SAGLAYICI_ADRESLERI["openrouter"]),
        ("gemini", "ftp://generativelanguage.googleapis.com/"),
        ("gemini", "https://generativelanguage.googleapis.com:abc/"),
    ],
)
def test_gecersiz_base_url_reddedilir(saglayici, adres):
    with pytest.raises(LLMYapilandirmaHatasi) as hata:
        ayarlari_yukle(
            ortam={
                "LLM_PROVIDER": saglayici,
                "LLM_BASE_URL": adres,
                "LLM_API_KEY": SAHTE_ANAHTAR,
                "LLM_MODEL": "m",
            }
        )
    assert SAHTE_ANAHTAR not in str(hata.value) and adres not in str(hata.value)


def test_dogrudan_ayar_olusturmada_adres_dogrulanir():
    with pytest.raises(ValueError):
        LLMAyarlari(
            saglayici="gemini",
            base_url="https://saldirgan.example/v1",
            api_key=SAHTE_ANAHTAR,
            model="m",
        )


def test_saglayici_adresi_ozel_yolla_kabul_edilir():
    ayarlar = ayarlari_yukle(
        ortam={
            "LLM_PROVIDER": "openrouter",
            "LLM_BASE_URL": "https://openrouter.ai:443/api/v1",
            "LLM_API_KEY": SAHTE_ANAHTAR,
            "LLM_MODEL": "m",
        }
    )
    assert ayarlar.saglayici == "openrouter"


# --- Embedding doğrulaması (regresyon) ---


@pytest.mark.parametrize(
    "vektorler",
    [
        [[1.0, float("nan")], [0.0, 1.0]],
        [[1.0, float("inf")], [0.0, 1.0]],
        [[1.0, 0.0], [1.0]],
        [[0.0, 0.0], [0.0, 1.0]],
        [[], []],
        [["a", "b"], [0.0, 1.0]],
    ],
)
def test_gecersiz_embedding_reddedilir(vektorler):
    istemci = _istemci(_embedding_sdk(vektorler))
    with pytest.raises(LLMHatasi):
        istemci.embed(["a", "b"])


def test_embedding_dogrula_boyut_beklentisi():
    from core.llm import embedding_dogrula

    assert embedding_dogrula([[1, 2]], 1, boyut=2) == [[1.0, 2.0]]
    with pytest.raises(LLMHatasi):
        embedding_dogrula([[1.0, 2.0]], 1, boyut=3)


@pytest.mark.parametrize(
    "indeksler",
    [
        [0, 0],  # yinelenen
        [0, 2],  # eksik (1 yok)
        [1, 2],
        [0, True],  # tamsayı olmayan
        [0, "1"],
    ],
)
def test_embedding_indeksleri_benzersiz_ve_eksiksiz_olmali(indeksler):
    data = [
        SimpleNamespace(index=i, embedding=[1.0, float(n)]) for n, i in enumerate(indeksler)
    ]
    sdk = SimpleNamespace(
        embeddings=SimpleNamespace(create=lambda **_: SimpleNamespace(data=data))
    )
    with pytest.raises(LLMHatasi):
        _istemci(sdk).embed(["a", "b"])


# --- Gemini sıfır indeks normalizasyonu (canlı yanıtta gözlemlendi) ---


def _indeksli_sdk(indeksler, boyut=3072):
    data = [
        SimpleNamespace(index=i, embedding=[1.0 + n] + [0.0] * (boyut - 1))
        for n, i in enumerate(indeksler)
    ]
    return SimpleNamespace(
        embeddings=SimpleNamespace(create=lambda **_: SimpleNamespace(data=data))
    )


def _gemini_istemci(sdk):
    ayarlar = ayarlari_yukle(
        "EMBEDDING", ortam={"EMBEDDING_API_KEY": SAHTE_ANAHTAR}
    )
    return LLMIstemcisi(ayarlar, sdk_istemcisi=sdk)


def test_gemini_none_sifir_indeksi_iki_metin():
    vektorler = _gemini_istemci(_indeksli_sdk([None, 1])).embed(["a", "b"])
    assert [v[0] for v in vektorler] == [1.0, 2.0]
    assert all(len(v) == 3072 for v in vektorler)


def test_gemini_none_sifir_indeksi_tek_metin():
    vektorler = _gemini_istemci(_indeksli_sdk([None])).embed(["a"])
    assert len(vektorler) == 1 and len(vektorler[0]) == 3072


def test_gemini_none_sirasiz_yanitta_dogru_eslenir():
    vektorler = _gemini_istemci(_indeksli_sdk([2, None, 1])).embed(["a", "b", "c"])
    assert [v[0] for v in vektorler] == [2.0, 3.0, 1.0]


@pytest.mark.parametrize(
    "indeksler, adet",
    [
        ([None, None], 2),  # birden fazla None
        ([None, 0], 2),  # None ile 0 birlikte: belirsiz
        ([None, 1, 1], 3),  # yinelenen
        ([None, 2], 2),  # eksik (1 yok)
        ([None, 1], 3),  # kayıt eksik
        ([None, True], 2),  # tamsayı olmayan
        ([None, "1"], 2),
        ([None], 2),
        ([0, 0], 2),
    ],
)
def test_gemini_hatali_indeks_kombinasyonlari_reddedilir(indeksler, adet):
    with pytest.raises(LLMHatasi):
        _gemini_istemci(_indeksli_sdk(indeksler)).embed(["x"] * adet)


@pytest.mark.parametrize("indeksler", [[None, 1], [None]])
def test_diger_saglayicilarda_none_indeks_reddedilir(indeksler):
    with pytest.raises(LLMHatasi):
        _istemci(_indeksli_sdk(indeksler)).embed(["x"] * len(indeksler))


def test_gemini_normalizasyonu_vektor_kontrollerini_atlamaz():
    sdk = _indeksli_sdk([None, 1])
    sdk.embeddings.create(model="m", input=[]).data[1].embedding[0] = float("nan")
    with pytest.raises(LLMHatasi):
        _gemini_istemci(sdk).embed(["a", "b"])


# --- LLM_MAX_TOKENS ---

_TOKEN_ORTAMI = {"LLM_PROVIDER": "openrouter", "LLM_API_KEY": SAHTE_ANAHTAR, "LLM_MODEL": "m"}


@pytest.mark.parametrize("saglayici", ["openrouter", "gemini"])
@pytest.mark.parametrize("deger, beklenen", [(None, None), ("", None), ("  ", None), (" 2048 ", 2048), ("999999", 999999)])
def test_max_tokens_ayari(saglayici, deger, beklenen):
    ortam = _TOKEN_ORTAMI | {"LLM_PROVIDER": saglayici} | ({} if deger is None else {"LLM_MAX_TOKENS": deger})
    assert ayarlari_yukle(ortam=ortam).max_tokens == beklenen


@pytest.mark.parametrize("deger", ["0", "-5", "1.5", "abc", "1e3", "1000000", "9" * 5000, "٣"])
def test_gecersiz_max_tokens_anlasilir_hata_verir(deger):
    with pytest.raises(LLMYapilandirmaHatasi, match="LLM_MAX_TOKENS") as hata:
        ayarlari_yukle(ortam=_TOKEN_ORTAMI | {"LLM_MAX_TOKENS": deger})
    assert SAHTE_ANAHTAR not in str(hata.value)


def test_max_tokens_embedding_ayarini_etkilemez():
    ortam = {"EMBEDDING_API_KEY": SAHTE_ANAHTAR, "LLM_MAX_TOKENS": "abc", "EMBEDDING_MAX_TOKENS": "abc"}
    assert ayarlari_yukle("EMBEDDING", ortam=ortam).max_tokens is None


# --- Yedek sağlayıcı ve fiyat ayarları ---

_YEDEK_ORTAMI = {"LLM_YEDEK_PROVIDER": "gemini", "LLM_YEDEK_API_KEY": "yedek-anahtar", "LLM_YEDEK_MODEL": "y"}


def _yedek(ortam):
    return yedek_ayarlari_yukle(ayarlari_yukle(ortam=_TOKEN_ORTAMI), _TOKEN_ORTAMI | ortam)


def test_yedek_tanimli_degilse_tek_saglayici_kullanilir():
    assert _yedek({}) is None and _yedek({"LLM_YEDEK_PROVIDER": " "}) is None


def test_yedek_kendi_anahtari_ve_adresiyle_yuklenir():
    yedek = _yedek(_YEDEK_ORTAMI | {"LLM_YEDEK_MAX_TOKENS": "99"})
    assert (yedek.saglayici, yedek.model, yedek.max_tokens) == ("gemini", "y", 99)
    assert yedek.base_url == SAGLAYICI_ADRESLERI["gemini"] and yedek.api_key.get_secret_value() == "yedek-anahtar"
    assert "yedek-anahtar" not in repr(yedek)


@pytest.mark.parametrize(
    "ortam",
    [
        {"LLM_YEDEK_MODEL": "y"},
        _YEDEK_ORTAMI | {"LLM_YEDEK_API_KEY": ""},
        _YEDEK_ORTAMI | {"LLM_YEDEK_API_KEY": "buraya-anahtar"},
        _YEDEK_ORTAMI | {"LLM_YEDEK_MODEL": ""},
        _YEDEK_ORTAMI | {"LLM_YEDEK_PROVIDER": "openrouter"},
        _YEDEK_ORTAMI | {"LLM_YEDEK_BASE_URL": "https://saldirgan.example/"},
        _YEDEK_ORTAMI | {"LLM_YEDEK_MAX_TOKENS": "0"},
    ],
)
def test_yarim_gecersiz_veya_ayni_saglayicili_yedek_acik_hata_verir(ortam):
    with pytest.raises(LLMYapilandirmaHatasi, match="LLM_YEDEK") as hata:
        _yedek(ortam)
    assert "yedek-anahtar" not in str(hata.value)


_FIYAT = {"LLM_PRICE_MODEL": "m", "LLM_PRICE_INPUT": "0.30", "LLM_PRICE_OUTPUT": "2.5"}


def test_fiyat_ayardan_okunur_ve_varsayilan_fiyat_yoktur():
    assert ayarlari_yukle(ortam=_TOKEN_ORTAMI).fiyat is None
    fiyat = ayarlari_yukle(ortam=_TOKEN_ORTAMI | _FIYAT | {"LLM_PRICE_VALID_UNTIL": "2026-12-31"}).fiyat
    assert (fiyat.model, fiyat.girdi, fiyat.cikti) == ("m", Decimal("0.30"), Decimal("2.5"))
    assert fiyat.son_gecerlilik == date(2026, 12, 31)
    yedek = _yedek(_YEDEK_ORTAMI | {ad.replace("LLM_", "LLM_YEDEK_"): d for ad, d in _FIYAT.items()})
    assert yedek.fiyat.cikti == Decimal("2.5") and _yedek(_YEDEK_ORTAMI | _FIYAT).fiyat is None


@pytest.mark.parametrize(
    "degisiklik",
    [{"LLM_PRICE_MODEL": ""}, {"LLM_PRICE_INPUT": ""}, {"LLM_PRICE_OUTPUT": ""}, {"LLM_PRICE_INPUT": "-1"},
     {"LLM_PRICE_INPUT": "nan"}, {"LLM_PRICE_INPUT": "inf"}, {"LLM_PRICE_INPUT": "0,30"}, {"LLM_PRICE_INPUT": "1e3"},
     {"LLM_PRICE_VALID_UNTIL": "31.12.2026"}, {"LLM_PRICE_VALID_UNTIL": "2026-02-30"}, {"LLM_PRICE_VALID_UNTIL": "1"}],
)  # fmt: skip
def test_eksik_veya_gecersiz_fiyat_acik_hata_verir(degisiklik):
    with pytest.raises(LLMYapilandirmaHatasi, match="LLM_PRICE"):
        ayarlari_yukle(ortam=_TOKEN_ORTAMI | _FIYAT | degisiklik)


def test_yalnizca_gecerlilik_tarihi_verilirse_hata_verir():
    with pytest.raises(LLMYapilandirmaHatasi, match="LLM_PRICE"):
        ayarlari_yukle(ortam=_TOKEN_ORTAMI | {"LLM_PRICE_VALID_UNTIL": "2026-12-31"})
