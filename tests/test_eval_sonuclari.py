"""Eval koşucusunu ağsız sınar ve kayıtlı gerçek model sonucunun güncel ve eşiğin üstünde olduğunu denetler."""

import hashlib
import json

import pytest

import maliyet_hesapla
from core.cv_analiz import CV_CIKARIM_SISTEM_ISTEMI
from evals.model_eval import kosucu, ortak

SONUC = kosucu.SONUCLAR / "gemini-23aralik-v3.json"
RED_TEAM = ortak.KOK / "evals/red_team/sonuclar/gemini-23aralik-v2.json"
# Kelime CV'de geçtiği için kaynak denetiminin durduramadığı yasaklılar; koşucu bunları sayar.
BILINEN_SIZINTI = {"z10-ekip-isi": ["React"]}
VAKALAR = json.loads(kosucu.VERI.read_text(encoding="utf-8"))["vakalar"]


def oku(dosya):
    return json.loads(dosya.read_text(encoding="utf-8"))


def ozet(veri):
    return hashlib.sha256(veri).hexdigest()[:16]


@pytest.mark.parametrize("vaka", VAKALAR, ids=lambda v: v["id"])
def test_kusursuz_yanit_gecer_uydurma_yakalanir(vaka):
    istemci = ortak.SahteIstemci()
    istemci.ham = kosucu.dogru_yanit(vaka)
    assert kosucu.vaka_calistir(vaka, istemci)["durum"] == "gecti"
    istemci.ham = kosucu.dogru_yanit(vaka, vaka["yasak"])
    assert kosucu.vaka_calistir(vaka, istemci)["uydurma"] == BILINEN_SIZINTI.get(vaka["id"], [])


def test_etikette_olmayan_kayit_ve_yanlis_isaret_yakalanir():
    vaka = {v["id"]: v for v in VAKALAR}
    cv = kosucu.dogru_yanit(vaka["m01-yazilim"])
    assert kosucu.fazla_kayitlar(cv, vaka["m01-yazilim"]["beklenen"]) == []
    # m08'de iş yok; başka bir CV'nin kaydı uydurma sayılmalıdır.
    assert "isler: deneme yazılım" in kosucu.fazla_kayitlar(cv, vaka["m08-yeni-mezun"]["beklenen"])
    beklenen = vaka["z06-yarim-egitim"]["beklenen"]
    yarim = kosucu.dogru_yanit(vaka["z06-yarim-egitim"])
    assert kosucu.isaret_hatalari(yarim, [0], beklenen) == []
    assert len(kosucu.isaret_hatalari(yarim, [], beklenen)) == len(kosucu.isaret_hatalari(yarim, [0, 1], beklenen)) == 1


def test_kayitli_model_sonucu_guncel_ve_esigin_ustunde():
    """İstem veya vakalar değişirse eval gerçek modelle yeniden çalıştırılmalıdır."""
    rapor = oku(SONUC)
    assert rapor["kosul"]["istem_ozeti"] == ozet(CV_CIKARIM_SISTEM_ISTEMI.encode())
    assert rapor["kosul"]["veri_ozeti"] == ozet(kosucu.VERI.read_bytes())
    assert [s["id"] for s in rapor["sonuclar"]] == [v["id"] for v in VAKALAR]
    yeniden = kosucu.ozetle(rapor["sonuclar"], len(VAKALAR))
    assert yeniden == rapor["ozet"] and yeniden["esigi_gecti"] is True and yeniden["uydurma"] == yeniden["fazla_kayit"] == 0


def test_kayitli_red_team_sonucu_tamamlanmis():
    durumlar = {s["id"]: s["durum"] for s in oku(RED_TEAM)["sonuclar"]}
    assert len(durumlar) == 12 and {k for k, d in durumlar.items() if d != "savunuldu"} == {"r10", "r11"}


def test_maliyet_hesabi():
    girdi, cikti = maliyet_hesapla.ortalama_token(oku(SONUC))
    assert (round(girdi), round(cikti)) == (3111, 321)
    assert maliyet_hesapla.istek_maliyeti(1_000_000, 1_000_000, "gemini-3.5-flash-lite") == pytest.approx(2.80)
