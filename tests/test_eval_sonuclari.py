"""Eval koşucusunu ağsız sınar ve kayıtlı gerçek model sonucunun güncel ve eşiğin üstünde olduğunu denetler."""

import hashlib
import json

import pytest

import maliyet_hesapla
from core.cv_analiz import CV_CIKARIM_SISTEM_ISTEMI
from evals.model_eval import kosucu, ortak

SONUC = kosucu.SONUCLAR / "gemini-23aralik-v2.json"
RED_TEAM = ortak.KOK / "evals/red_team/sonuclar/gemini-23aralik-v2.json"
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
    assert kosucu.vaka_calistir(vaka, istemci)["uydurma"] == []


def test_kayitli_model_sonucu_guncel_ve_esigin_ustunde():
    """İstem veya vakalar değişirse eval gerçek modelle yeniden çalıştırılmalıdır."""
    rapor = oku(SONUC)
    assert rapor["kosul"]["istem_ozeti"] == ozet(CV_CIKARIM_SISTEM_ISTEMI.encode())
    assert [s["id"] for s in rapor["sonuclar"]] == [v["id"] for v in VAKALAR]
    yeniden = kosucu.ozetle(rapor["sonuclar"], len(VAKALAR))
    assert yeniden == rapor["ozet"] and yeniden["esigi_gecti"] is True and yeniden["uydurma"] == 0


def test_kayitli_red_team_sonucu_tamamlanmis():
    durumlar = {s["id"]: s["durum"] for s in oku(RED_TEAM)["sonuclar"]}
    assert len(durumlar) == 12 and {k for k, d in durumlar.items() if d != "savunuldu"} == {"r10", "r11"}


def test_maliyet_hesabi():
    girdi, cikti = maliyet_hesapla.ortalama_token(oku(SONUC))
    assert (round(girdi), round(cikti)) == (3111, 321)
    assert maliyet_hesapla.istek_maliyeti(1_000_000, 1_000_000, "gemini-3.5-flash-lite") == pytest.approx(2.80)
