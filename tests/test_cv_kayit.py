"""CV metnini kayıtlara ayırma: sınırlar model çıktısından değil, metinden bulunur."""

import time

import pytest

from core.cv_kayit import Gun, araliklari_bul, bolum_basligi, kayitlari_bul


def _ozet(metin):
    """Her kaydın başlık satırları ve tarih aralıklarının yılları."""
    return [
        (" / ".join(k.baslik), [(a.bas.yil, a.bit and a.bit.yil) for a in k.araliklar]) for k in kayitlari_bul(metin)
    ]


@pytest.mark.parametrize(
    "metin, beklenen",
    [
        (  # kurum - pozisyon, altında tarih
            "Deneyim\nAlfa - Stajyer\n2019 - 2020\nRapor hazırladım.\nBeta - Uzman\n2021 - 2023",
            [("Alfa - Stajyer / 2019 - 2020", [(2019, 2020)]), ("Beta - Uzman / 2021 - 2023", [(2021, 2023)])],
        ),
        (  # pozisyon, kurum, tarih; araya gövde girmeden
            "Deneyim\nUzman\nAlfa\n2021 - 2023\nStajyer\nBeta\n2019 - 2020",
            [("Uzman / Alfa / 2021 - 2023", [(2021, 2023)]), ("Stajyer / Beta / 2019 - 2020", [(2019, 2020)])],
        ),
        (  # tarih önce
            "Deneyim\n2021 - 2023\nAlfa - Uzman\n- Rapor\n2019 - 2020\nBeta - Stajyer",
            [("2021 - 2023 / Alfa - Uzman", [(2021, 2023)]), ("2019 - 2020 / Beta - Stajyer", [(2019, 2020)])],
        ),
        (  # tarihsiz kayıtlar
            "Deneyim\nAlfa - Uzman\nFatura kestim.\nBeta - Stajyer\nArşivi düzenledim.",
            [("Alfa - Uzman", []), ("Beta - Stajyer", [])],
        ),
        (  # ilk kayıt tek satırda, ikincisi ayrı satırlarda
            "Deneyim\nAlfa - Uzman (2021 - 2023)\nRapor yazdım.\nBeta\nStajyer\n2019 - 2020",
            [("Alfa - Uzman (2021 - 2023)", [(2021, 2023)]), ("Beta / Stajyer / 2019 - 2020", [(2019, 2020)])],
        ),
        (  # işin içindeki proje satırı bölüm başlığı değildir
            "Deneyim\nAlfa - Uzman\n2021 - 2023\nProje: Depo\nRapor yazdım.\nBeta - Stajyer\n2019 - 2020",
            [("Alfa - Uzman / 2021 - 2023", [(2021, 2023)]), ("Beta - Stajyer / 2019 - 2020", [(2019, 2020)])],
        ),
        ("Scrum - Kurum X\nBulut - Kurum Y", [("Scrum - Kurum X", []), ("Bulut - Kurum Y", [])]),
        (  # iki satıra bölünmüş aralık
            "Deneyim\nAlfa\nUzman\nOcak 2020 -\nAralık 2022\nRapor yazdım.",
            [("Alfa / Uzman / Ocak 2020 - Aralık 2022", [(2020, 2022)])],
        ),
    ],
)  # fmt: skip
def test_kayitlar_metinden_ayrilir(metin, beklenen):
    assert _ozet(metin) == beklenen


def test_ayni_kurumdaki_ikinci_pozisyon_yalnizca_kurumu_devralir():
    ilk, ikinci, beta = kayitlari_bul(
        "Deneyim\nAlfa\nTakım Lideri\n2022 - 2024\nEkibi yönettim.\nGeliştirici\n2018 - 2021\nKod yazdım.\n\nBeta\nStajyer\n2017 - 2018"
    )
    assert ilk.miras == () and beta.miras == ()
    assert ikinci.baslik == ("Geliştirici", "2018 - 2021") and ikinci.miras == ilk.baslik


@pytest.mark.parametrize("unvan", ["Kıdemli Veri Analisti", "Ticari Krediler Yönetmeni", "Bireysel ve Ticari Kredi"])
def test_fiile_benzeyen_unvan_aciklama_sayilmaz(unvan):
    assert kayitlari_bul(f"Deneyim\n{unvan}\nAlfa\n2020 - 2022")[0].baslik[0] == unvan


def test_ust_uste_yigilan_tarihlerin_sahibi_belirsizdir():
    kayitlar = kayitlari_bul("Deneyim\n2021 - 2023\n2018 - 2020\nAlfa - Uzman\nRapor yazdım.\nBeta - Stajyer\nTest yaptım.")
    assert [k.baslik for k in kayitlar] == [("Alfa - Uzman",), ("Beta - Stajyer",)]
    assert all(k.belirsiz and not k.araliklar for k in kayitlar)


def test_bolumler_kayitlari_ayirir_ve_turu_belirler():
    kayitlar = kayitlari_bul("İş Deneyimi\nAlfa - Uzman\n2020 - 2021\nEĞİTİM\nKuzey Üniversitesi\n2015 - 2019")
    assert [set(k.turler) for k in kayitlar] == [{"is"}, {"egitim"}]


@pytest.mark.parametrize(
    "satir, tur",
    [("Projem", "proje"), ("İş Projeleri", "proje"), ("Çalışma projeleri:", "proje"), ("Mesleki Eğitim", "egitim"),
     ("Mesleki Sertifikalar", "sertifika"), ("Staj Tecrübesi", "is"), ("Mesleki Staj", "is"), ("Profesyonel Yetkinlikler", "beceri"),
     ("Profesyonel Referanslar", "referans"), ("========== DENEYİM ==========", "is")],
)  # fmt: skip
def test_bolum_basliklari(satir, tur):
    baslik = bolum_basligi(satir)
    assert baslik and baslik[tur]


def test_staj_projesi_stajin_icinde_kalir():
    """Tekil "Staj projesi" yeni bir bölüm açmaz; altındaki satırlar ve sonraki iş deneyim bölümündedir."""
    for satir in ("Staj projesi", "Staj projesi: Depo"):
        kayitlar = kayitlari_bul(f"Deneyim\nAlfa - Stajyer\n2019 - 2020\n{satir}\nRapor yazdım.\nBeta - Uzman\n2021 - 2023")
        assert all(k.turler == {"is"} for k in kayitlar)
        assert [(a.bas.yil, a.bit.yil) for k in kayitlar for a in k.araliklar] == [(2019, 2020), (2021, 2023)]


def test_yan_yana_yazilan_iki_aralik_karismaz():
    metin = "2014 - 2018 Eylül 2018 - Haziran 2022"
    assert [(a.bas, a.bit) for a in araliklari_bul(metin)] == [
        (Gun(2014, None, None), Gun(2018, None, None)), (Gun(2018, 9, None), Gun(2022, 6, None)),
    ]  # fmt: skip


@pytest.mark.parametrize(
    "metin, bas, bit",
    [
        ("Eyl 2018 - Haz 2019", Gun(2018, 9, None), Gun(2019, 6, None)),
        ("2019 Eylül - 2021 Mart", Gun(2019, 9, None), Gun(2021, 3, None)),
        ("Eylül - Aralık 2022", Gun(2022, 9, None), Gun(2022, 12, None)),
        ("09/18 - 06/19", Gun(2018, 9, None), Gun(2019, 6, None)),
        ("Eylül'18 – Haziran'19", Gun(2018, 9, None), Gun(2019, 6, None)),
        ("15.04.2021 - 30.11.2021", Gun(2021, 4, 15), Gun(2021, 11, 30)),
        ("2023'ten beri", Gun(2023, None, None), None),
        ("Ocak 2023 - Halen", Gun(2023, 1, None), None),
    ],
)
def test_tarih_bicimleri(metin, bas, bit):
    assert [(a.bas, a.bit) for a in araliklari_bul(metin)] == [(bas, bit)]


@pytest.mark.parametrize("metin", ["Kasiyer 2021", "Temel 2020", "Ekip 2020", "Araştırma 2019"])
def test_ay_adina_benzeyen_kelime_ay_degildir(metin):
    assert araliklari_bul(f"{metin} - 2022")[0].bas.ay is None


@pytest.mark.parametrize("metin", ["2020 - " * 4000, "Alfa - " * 4000, "Alfa\n" * 6000, "Alfa\n" * 20_000, "2020\n" * 6000, "a" * 30_000])
def test_kotu_niyetli_metin_ayirmayi_kilitlemez(metin):
    bas = time.monotonic()
    kayitlari_bul(metin)
    assert time.monotonic() - bas < 2


# --- Doğru iş bilgisini kaybettiren veya komşuya veren düzenler ---


def _isler(metin):
    """İş kayıtları: başlık (üstteki kurum dahil), kaydın bütün tarih aralıkları ve açıklama satırları."""
    return [
        (
            " / ".join((*k.miras, *k.baslik)),
            [] if k.belirsiz else [(a.bas.yil, a.bit and a.bit.yil) for a in k.araliklar or araliklari_bul("\n".join(k.govde))],
            [s for s in k.govde if not araliklari_bul(s)],
        )
        for k in kayitlari_bul(metin)
        if k.turler == {"is"}
    ]


_ALFA, _BETA = "Alfa - Stajyer\n2019 - 2020\nTest yazdım.", "Beta - Lider\n2021 - 2024\nEkibi yönettim."
_ALFA_BETA = [
    ("Alfa - Stajyer / 2019 - 2020", [(2019, 2020)], ["Test yazdım."]),
    ("Beta - Lider / 2021 - 2024", [(2021, 2024)], ["Ekibi yönettim."]),
]


def test_tamami_kucuk_harfli_cv_de_kayitlara_ayrilir():
    beklenen = [(b.lower(), t, [s.lower() for s in g]) for b, t, g in _ALFA_BETA]
    assert _isler(f"deneyim\n{_ALFA}\n{_BETA}".lower()) == beklenen


@pytest.mark.parametrize("etiket", ["Görev", "Görevi", "Pozisyon"])
def test_gorev_etiketi_unvandir_gorevler_aciklamadir(etiket):
    metin = (
        f"Deneyim\nŞirket: Alfa\n{etiket}: Stajyer\nTarih: 2019 - 2020\nGörevler: rapor yazmak\n"
        f"Şirket: Beta\n{etiket}: Lider\nTarih: 2021 - 2024\nGörev ve sorumluluklar: ekip"
    )
    assert _isler(metin) == [
        (f"Şirket: Alfa / {etiket}: Stajyer / Tarih: 2019 - 2020", [(2019, 2020)], ["Görevler: rapor yazmak"]),
        (f"Şirket: Beta / {etiket}: Lider / Tarih: 2021 - 2024", [(2021, 2024)], ["Görev ve sorumluluklar: ekip"]),
    ]


@pytest.mark.parametrize(
    "satir",
    ["Skills: Docker, Python", "Yetenekler: Docker", "Beceriler: Docker", "Referans: Ali Kaya",
     "Skills: Docker, Python, Kubernetes, PostgreSQL, RabbitMQ, Terraform"],
)  # fmt: skip
def test_isin_icindeki_tek_satirlik_liste_sonraki_isi_dusurmez(satir):
    """Satırın kendisi hiçbir işin açıklaması olmaz: son işten sonraki genel beceri listesi de böyle yazılır."""
    assert _isler(f"Deneyim\n{_ALFA}\n{satir}\n{_BETA}") == _ALFA_BETA
    assert _isler(f"Deneyim\n{_ALFA}\n{_BETA}\n{satir}") == _ALFA_BETA


@pytest.mark.parametrize(
    "ek",
    ["Referanslar\nAli Kaya\nBeta - Lider\n2021 - 2024", "Referanslar: Ali Kaya\nBeta - Lider\n2021 - 2024", "Referans: Ali Kaya\nBeta - Lider",
     "Beceriler\nDocker\nBeta - Lider", "Beceriler: Docker\nKuzey Üniversitesi\nMatematik\n2014 - 2018",
     "Beceriler: Docker\n2014 - 2018\nKuzey Üniversitesi", "Beceriler: Docker\nPython Kursu, 2021"],
)  # fmt: skip
def test_gercek_beceri_ve_referans_bolumu_isleri_bitirir(ek):
    assert _isler(f"Deneyim\n{_ALFA}\n{ek}") == _ALFA_BETA[:1]


def test_kurumun_genel_tarihi_altindaki_pozisyonlar_kurumu_devralir():
    metin = (
        "Deneyim\nAlfa 2018 - 2024\nDirektör 2022 - 2024\nBütçeyi yönettim.\nUzman 2018 - 2022\nRapor yazdım.\n"
        "Beta 2015 - 2018\nStajyer 2015 - 2018\nArşiv düzenledim."
    )
    assert _isler(metin) == [
        ("Alfa 2018 - 2024", [(2018, 2024)], []),
        ("Alfa 2018 - 2024 / Direktör 2022 - 2024", [(2022, 2024)], ["Bütçeyi yönettim."]),
        ("Alfa 2018 - 2024 / Uzman 2018 - 2022", [(2018, 2022)], ["Rapor yazdım."]),
        ("Beta 2015 - 2018", [(2015, 2018)], []),
        ("Beta 2015 - 2018 / Stajyer 2015 - 2018", [(2015, 2018)], ["Arşiv düzenledim."]),
    ]


@pytest.mark.parametrize("ikinci", ["Beta 2019 - 2020", "Uzman 2015 - 2016"])
def test_baska_isveren_veya_kurum_tarihinin_disindaki_is_kurumu_devralmaz(ikinci):
    assert [b for b, _, _ in _isler(f"Deneyim\nAlfa 2018 - 2024\n{ikinci}\nRapor yazdım.")] == ["Alfa 2018 - 2024", ikinci]


@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
def test_aciklamanin_altindaki_tarih_ustundeki_ise_aittir(ayrac):
    isler = ["Alfa\nGeliştirici\n- Test yazdım\n- Kod yazdım\n2019 - 2020", "Beta\nLider\n- Ekip yönettim\n2021 - 2024"]
    assert _isler("Deneyim\n" + ayrac.join(isler)) == [
        ("Alfa / Geliştirici", [(2019, 2020)], ["- Test yazdım", "- Kod yazdım"]), ("Beta / Lider", [(2021, 2024)], ["- Ekip yönettim"]),
    ]  # fmt: skip


def test_yonu_anlasilamayan_tarih_hicbir_ise_verilmez():
    """Tarih üstündeki Alfa'nın da altındaki Beta'nın da olabilir."""
    metin = "Deneyim\nAlfa\nStajyer\n- Test yazdım\n2019 - 2020\nBeta\nLider\n- Ekip yönettim"
    assert _isler(metin) == [("Alfa / Stajyer", [], ["- Test yazdım"]), ("Beta / Lider", [], ["- Ekip yönettim"])]


def test_tarihi_altta_kalan_ikinci_is_ilk_ise_karismaz():
    metin = "Deneyim\nAlfa\nStajyer\n2019 - 2020\n- Test yazdım\nBeta\nLider\n- Ekip yönettim\n2021 - 2024"
    assert _isler(metin) == [
        ("Alfa / Stajyer / 2019 - 2020", [(2019, 2020)], ["- Test yazdım"]), ("Beta / Lider", [(2021, 2024)], ["- Ekip yönettim"]),
    ]  # fmt: skip


@pytest.mark.parametrize("kurum, unvan", [("Alfa", "Gönüllü Eğitmen"), ("Alfa", "Gönüllü"), ("Profil", "Satış Uzmanı")])
def test_bolum_adina_benzeyen_unvan_ve_kurum_kayitta_kalir(kurum, unvan):
    ilk = f"{kurum}\n{unvan}\n2019 - 2020\nDers verdim."
    beklenen = (f"{kurum} / {unvan} / 2019 - 2020", [(2019, 2020)], ["Ders verdim."])
    assert _isler(f"Deneyim\n{ilk}") == [beklenen]
    assert _isler(f"Deneyim\nBeta\nLider\n2021 - 2024\nEkibi yönettim.\n{ilk}")[1:] == [beklenen]


@pytest.mark.parametrize("baslik", ["Gönüllü Çalışmalar", "Gönüllülük", "Profil"])
def test_gonullu_ve_profil_bolumu_isleri_bitirir(baslik):
    assert _isler(f"Deneyim\n{_ALFA}\n{baslik}\nBeta şirketinde lider olmak isterim.") == _ALFA_BETA[:1]


def test_kurumun_tarihini_asan_pozisyon_o_kurumu_devralmaz():
    son = kayitlari_bul("Deneyim\nAlfa 2018 - 2022\nDirektör 2018 - 2024\nBütçeyi yönettim.")[-1]
    assert son.baslik == ("Direktör 2018 - 2024",) and son.miras == ()


def test_boslukla_ayrilan_kaydin_basligi_ilk_kayittan_uzun_olabilir():
    ilk, ikinci = kayitlari_bul("Deneyim\nAlfa\n2021 - 2023\nRapor yazdım.\nArşivi düzenledim.\n\nBeta\nTakım Lideri\n2018 - 2020")
    assert ilk.govde == ("Rapor yazdım.", "Arşivi düzenledim.")
    assert ikinci.baslik == ("Beta", "Takım Lideri", "2018 - 2020")


def test_ters_yazilmis_aralik_okunmaz():
    assert araliklari_bul("2022 - 2019") == []


def test_kurumu_yazilmis_is_usttekinin_kurumunu_devralmaz():
    son = kayitlari_bul("Deneyim\nAlfa\nMüdür\n2022 - 2024\nEkip yönettim.\nBeta, Uzman\n2018 - 2021")[-1]
    assert son.baslik == ("Beta, Uzman", "2018 - 2021") and son.miras == ()


def test_tarihli_islerin_arasindaki_tarihsiz_is_ayri_kayittir():
    metin = f"Deneyim\n{_ALFA}\nBeta - Lider\nEkibi yönettim.\nGama - Uzman\n2015 - 2018"
    assert _isler(metin)[1] == ("Beta - Lider", [], ["Ekibi yönettim."])


def test_ust_uste_gelen_basliklarin_ikisi_de_gecerlidir():
    (kayit,) = kayitlari_bul("Deneyim\nBeceriler\nAlfa - Uzman\n2019 - 2020")
    assert kayit.turler == {"is", "beceri"} and kayit.baslik == ("Alfa - Uzman", "2019 - 2020")


def test_tek_satirlik_kayittan_sonra_boslukla_ayrilan_uzun_baslik():
    metin = "Deneyim\nAlfa - Uzman (2019 - 2020)\nRapor yazdım.\n\nBeta\nLider\n2021 - 2022"
    assert _ozet(metin)[1] == ("Beta / Lider / 2021 - 2022", [(2021, 2022)])


@pytest.mark.parametrize(
    "metin, beklenen",
    [
        (  # ilk işin açıklaması yok, ikincinin tarihi açıklamasının altında
            "Alfa - Lider\n2021 - 2024\nBeta - Analist\nRapor yazdım.\n2019 - 2020",
            [("Alfa - Lider / 2021 - 2024", [(2021, 2024)], []), ("Beta - Analist", [(2019, 2020)], ["Rapor yazdım."])],
        ),
        (  # altta yazılan tarihin hemen üstünde fiilsiz bir madde var
            "Alfa - Stajyer\nRapor yazdım.\nBütçe planı\n2023 - 2024\nBeta - Lider\nEkibi yönettim.\n2020 - 2022",
            [("Alfa - Stajyer", [], ["Rapor yazdım."]), ("Bütçe planı / 2023 - 2024", [(2023, 2024)], []),
             ("Beta - Lider", [(2020, 2022)], ["Ekibi yönettim."])],
        ),
        (  # ikinci işin unvanı tarihin altında: "Beta Yazılım", Alfa'daki bir pozisyon değildir
            "Alfa\nUzman\n2021 - 2024\nRapor yazdım.\nBeta Yazılım\n2017 - 2020\nVeri Analisti",
            [("Alfa / Uzman / 2021 - 2024", [(2021, 2024)], ["Rapor yazdım."]),
             ("Beta Yazılım / 2017 - 2020 / Veri Analisti", [(2017, 2020)], [])],
        ),
        (  # başlığı tamamlanmış işin altındaki ad o işin kurumu veya unvanı olamaz
            "Alfa - Müdür\n2021 - 2024\nStajyer\nBeta\n2018 - 2020",
            [("Alfa - Müdür / 2021 - 2024", [(2021, 2024)], ["Stajyer"]), ("Beta / 2018 - 2020", [(2018, 2020)], [])],
        ),
        (  # tarihi altında kalan Beta'nın açıklaması Alfa'ya geçmez
            "Alfa - Müdür\n2021 - 2024\nBeta - Lider\nEkibi yönettim.\nBütçe planı\n2018 - 2020",
            [("Alfa - Müdür / 2021 - 2024", [(2021, 2024)], []), ("Beta - Lider", [], ["Ekibi yönettim."]),
             ("Bütçe planı / 2018 - 2020", [(2018, 2020)], [])],
        ),
        (  # adı ve tarihi aynı satırda olan iş, üstteki açıklamayı başlığına almaz
            "Alfa\nStajyer\n2021 - 2024\nEkip eğitimleri\nBeta - Geliştirici (2017 - 2020)",
            [("Alfa / Stajyer / 2021 - 2024", [(2021, 2024)], ["Ekip eğitimleri"]), ("Beta - Geliştirici (2017 - 2020)", [(2017, 2020)], [])],
        ),
    ],
)  # fmt: skip
def test_karisik_duzende_bir_isin_bilgisi_digerine_gecmez(metin, beklenen):
    assert _isler(f"Deneyim\n{metin}") == beklenen


@pytest.mark.parametrize("ad", ["Gama - Uzman", "Gama\nUzman"])
def test_sondaki_tarihsiz_is_usttekinin_tarihini_almaz(ad):
    son = _isler(f"Deneyim\nAlfa - Stajyer\n2019 - 2020\nTest yazdım.\n{ad}\n2015 - 2018\nBeta - Lider\nEkibi yönettim.")
    assert not any("Beta" in baslik and tarihler for baslik, tarihler, _ in son)


@pytest.mark.parametrize(
    "ilk",
    ["Alfa\n2021 - 2024\nStajyer", "2021 - 2024\nAlfa\nStajyer", "2021 - 2024\nAlfa - Stajyer", "Alfa - Stajyer (2021 - 2024)",
     "Stajyer, Alfa | 2021 - 2024", "Alfa\nStajyer\n2021 - 2024"],
)  # fmt: skip
def test_kurumu_ve_unvani_tamamlanan_kayit_sonraki_isin_adini_almaz(ilk):
    """Açıklaması olmayan işin altındaki ad, hangi düzende olursa olsun onun kurumu sayılmaz."""
    for sonraki in ("Beta\nMuhasebe Uzmanı\n2018 - 2020", "Beta\n2018 - 2020\nMuhasebe Uzmanı", "Beta - Muhasebe Uzmanı\n2018 - 2020"):
        for baslik, tarihler, _ in _isler(f"Deneyim\n{ilk}\n{sonraki}\nRapor yazdım."):
            assert "Beta" not in baslik or (2021, 2024) not in tarihler


def test_tarihi_ustte_olan_aciklamasiz_isler_ayrilir():
    metin = "Deneyim\n2021 - 2024\nAlfa - Müdür\n2018 - 2020\nBeta - Uzman\nRapor yazdım."
    assert _isler(metin) == [
        ("2021 - 2024 / Alfa - Müdür", [(2021, 2024)], []), ("2018 - 2020 / Beta - Uzman", [(2018, 2020)], ["Rapor yazdım."]),
    ]  # fmt: skip


def test_bolum_tarihle_bitiyorsa_ortadaki_tarih_alttaki_ise_verilmez():
    metin = "Deneyim\nGama - Uzman\n2022 - 2024\nAlfa - Stajyer\n- Test yazdım.\n2019 - 2021\nBeta - Lider\n- Ekibi yönettim.\n2015 - 2018"
    assert [(b, t) for b, t, _ in _isler(metin)] == [
        ("Gama - Uzman / 2022 - 2024", [(2022, 2024)]), ("Alfa - Stajyer", [(2019, 2021)]), ("Beta - Lider", [(2015, 2018)]),
    ]  # fmt: skip


@pytest.mark.parametrize(
    "metin",
    [
        "Alfa - Müdür (2021 - 2024)\nBütçe planı\n2018 - 2020\nBeta - Lider\nEkibi yönettim.",
        "Gama\nUzman\n2021 - 2024\nArşiv düzenledim.\nAlfa\nStajyer\nTest yazdım.\n2018 - 2020\nBeta - Lider\nEkibi yönettim.",
        "Gama\nUzman\n2021 - 2024\nArşiv düzenledim.\n2018 - 2020\nAlfa - Stajyer\n2015 - 2017\nBeta - Lider\nEkibi yönettim.",
        "Gama\n2021 - 2024\nUzman\n- Arşiv\n2018 - 2020\nAlfa - Stajyer\n2015 - 2017\nBeta - Lider\nEkibi yönettim.",
        "2021 - 2024\nGama - Uzman\n2018 - 2020\nBeta - Lider\n- Ekip\nMüdür\nAlfa\n2015 - 2017\n- Test",
        "2021 - 2024\nGama - Uzman\nArşiv düzenledim.\nAlfa - Stajyer\n2018 - 2020\nBeta\n2015 - 2017\nLider",
    ],
)
def test_tarihlerin_yonu_bolum_icinde_degisiyorsa_yalniz_yazilan_tarihler_verilmez(metin):
    """Tarih bir işte adın üstünde, başka bir işte altındaysa aradaki tarihin sahibi bilinemez."""
    isler = _isler(f"Deneyim\n{metin}")
    assert not any(tarihler for _, tarihler, _ in isler)
    beta = next(b for b, _, _ in isler if "Beta" in b)  # Tarihi silinen kayıtlar birleşmez.
    assert "Alfa" not in beta and "Gama" not in beta


# --- Başlığı tanınmayan bölüm, unvan ve konum satırları ---

_IKI_IS = "Merkür Lojistik\nDepo Uzmanı\n2021 - 2023\nSevkiyat planı hazırladım.{ara}Yıldız Perakende\nKasiyer\n2018 - 2021\nKasa raporlarını denetledim."
_IKI_IS_SONUCU = [
    ("Merkür Lojistik / Depo Uzmanı / 2021 - 2023", [(2021, 2023)], ["Sevkiyat planı hazırladım."]),
    ("Yıldız Perakende / Kasiyer / 2018 - 2021", [(2018, 2021)], ["Kasa raporlarını denetledim."]),
]


@pytest.mark.parametrize(
    "baslik",
    ["EXPERIENCE", "WORK EXPERIENCE", "STAJ VE İŞ DENEYİMİ", "DENEYİM VE STAJLAR", "Deneyimler & Stajlar", "İş Deneyimi / Stajlar",
     "ÇALIŞTIĞIM YERLER", "Çalıştığım Kurumlar", "ÖNCEKİ İŞLER", "DENEYİM BİLGİLERİ", "SEKTÖR DENEYİMİ", "İŞ YERİ BİLGİLERİ",
     "1. İŞ DENEYİMİ", "İŞ DENEYİMİ (5 YIL)", "Kariyerim"],
)  # fmt: skip
def test_is_bolumunun_diger_yazimlari_taninir(baslik):
    for on in ("HAKKIMDA\nLojistik alanında çalışıyorum.\n", "Beceriler\nExcel, SAP\n\n"):
        assert _isler(f"{on}{baslik}\n{_IKI_IS.format(ara=chr(10))}") == _IKI_IS_SONUCU


@pytest.mark.parametrize("baslik", ["EDUCATION", "EĞİTİM HAYATI", "Okul Bilgileri", "EĞİTİM VE ÖĞRETİM"])
def test_egitim_bolumunun_diger_yazimlari_taninir(baslik):
    son = kayitlari_bul(f"LANGUAGES\nEnglish\n{baslik}\nKuzey Üniversitesi\n2014 - 2018")[-1]
    assert son.turler == {"egitim"} and son.baslik == ("Kuzey Üniversitesi", "2014 - 2018")


@pytest.mark.parametrize("baslik", ["", "İ Ş D E N E Y İ M İ\n", "NELER YAPTIM\n", "Neler Yaptım\n\n"])
@pytest.mark.parametrize("on", ["HAKKIMDA\nLojistik alanında çalışıyorum.", "SUMMARY\nI work hard.", "Beceriler\nExcel, SAP", "Diller\nİngilizce"])
@pytest.mark.parametrize("ara", ["\n", "\n\n"])
def test_basligi_taninmayan_isler_onceki_bolumde_kaybolmaz(on, baslik, ara):
    """Hangi başlık yazılırsa yazılsın tarihli işler "Hakkımda" veya "Beceriler" bölümüne yutulmamalı."""
    kayitlar = [k for k in kayitlari_bul(f"{on}\n\n{baslik}{_IKI_IS.format(ara=ara)}") if k.araliklar]
    assert [(" / ".join(k.baslik), list(k.govde)) for k in kayitlar] == [(b, g) for b, _, g in _IKI_IS_SONUCU]
    assert all(not k.turler for k in kayitlar)


@pytest.mark.parametrize(
    "bolum",
    ["Gönüllülük\nTema\nEğitmen\n2018 - 2020\n\nKIZILAY\nLider\n2016 - 2018", "Ödüller\nYılın Uzmanı\n\nYILIN LİDERİ\n2016 - 2018",
     "Referanslar\nAli Kaya\n\nBETA\nLider\n2016 - 2018", "Hakkımda\nMerhaba.\n\n2018 - 2020 arasında Alfa'da uzman olarak çalıştım."],
)  # fmt: skip
def test_gonulluluk_odul_referans_ve_ozet_cumlesi_is_kaydi_olmaz(bolum):
    assert not any(not k.turler or "is" in k.turler for k in kayitlari_bul(bolum))


@pytest.mark.parametrize("konum", ["Muğla", "Operasyon Departmanı"])
def test_yalniz_ikinci_iste_yazan_konum_isi_bolmez(konum):
    metin = _IKI_IS.format(ara="\n").replace("Kasiyer", f"{konum}\nKasiyer")
    ilk, ikinci = _isler(f"Deneyim\n{metin}")
    assert ilk == _IKI_IS_SONUCU[0] and ikinci[0] == f"Yıldız Perakende / {konum} / Kasiyer / 2018 - 2021"


def test_mavi_yaka_unvanlari_da_kurumun_genel_tarihini_devralir():
    metin = "Deneyim\nAlfa 2018 - 2024\nFormen 2021 - 2024\nVardiyayı planladım.\nForklift Şoförü 2018 - 2021\nPalet taşıdım."
    assert [b for b, _, _ in _isler(metin)][1:] == ["Alfa 2018 - 2024 / Formen 2021 - 2024", "Alfa 2018 - 2024 / Forklift Şoförü 2018 - 2021"]


def test_son_isin_beceri_satirindan_sonraki_aciklama_iste_kalir():
    (alfa,) = _isler("Deneyim\nAlfa - Geliştirici\n2019 - 2020\nBeceriler: Docker\nServis geliştirdim.")
    assert alfa == ("Alfa - Geliştirici / 2019 - 2020", [(2019, 2020)], ["Servis geliştirdim."])


def test_buyuk_harfli_ingilizce_bolumler_tarih_yonunu_bozmaz():
    metin = (
        "WORK EXPERIENCE\nJan 2021 - May 2024\nNorthwind Labs\nSoftware Engineer\nBuilt payment services in Go.\nReduced build time by 40 percent.\n"
        "May 2018 - Dec 2020\nBluefin Systems\nQA Analyst\nWrote regression suites.\n\nEDUCATION\nNorthern University, BSc Physics\n2010 - 2014"
    )
    assert [a for _, a, _ in _isler(metin)] == [[(2021, 2024)], [(2018, 2020)]]


@pytest.mark.parametrize(
    "metin, baslik",
    [
        ("Beceriler\nExcel\nMERKÜR LOJİSTİK\nDepo Uzmanı\n2021 - 2023", "MERKÜR LOJİSTİK / Depo Uzmanı / 2021 - 2023"),
        ("Beceriler\nExcel\nNELER YAPTIM\nMerkür - Uzman\n2021 - 2023", "Merkür - Uzman / 2021 - 2023"),
        ("Hakkımda\nMerhaba.\nLojistikte çalışıyorum.\nMerkür - Uzman\n2021 - 2023", "Merkür - Uzman / 2021 - 2023"),
        ("Beceriler\nExcel\nSAP\n\nMerkür\nAmbar\n2021 - 2023", "Merkür / Ambar / 2021 - 2023"),
        ("Beceriler\nExcel\nSAP\nWord\n\n2021 - 2023\nMerkür\nUzman", "2021 - 2023 / Merkür / Uzman"),
        ("Hakkımda\n\nMerhaba.\n\nMerkür\n\nUzman\n\n2021 - 2023\n\nSevkiyat planı hazırladım.", "Merkür / Uzman / 2021 - 2023"),
    ],
)
def test_basligi_taninmayan_ilk_isin_adi_eksiksiz_ayrilir(metin, baslik):
    (kayit,) = [k for k in kayitlari_bul(metin) if not k.turler]
    assert " / ".join(kayit.baslik) == baslik and [a.bas.yil for a in kayit.araliklar] == [2021]


def test_beceri_listesindeki_tarih_tek_basina_kayit_baslatmaz():
    assert all(k.turler == {"beceri"} for k in kayitlari_bul("Beceriler\nExcel\nSAP\n2018 - 2020"))


def test_parantezinde_tarih_yazan_satir_bolum_basligi_degildir():
    assert bolum_basligi("Deneyim (5 yıl)") and not bolum_basligi("Deneyim (2018 - 2020)")


def test_bos_satirdan_sonraki_cumle_beceri_satirinin_ustundeki_ise_eklenmez():
    assert _isler("Deneyim\nAlfa - Geliştirici\n2019 - 2020\nBeceriler: Docker\n\nServis geliştirdim.")[0][2] == []


# --- Tarihli işlerin arasındaki tarihsiz iş ---

_MERKUR, _CINAR = "Merkür Lojistik\nDepo Uzmanı\n2021 - 2024\nSevkiyat planı hazırladım.", "Çınar Gıda\nPlasiyer\n2016 - 2018\nBayi ziyareti yaptım."


@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
@pytest.mark.parametrize("madde", ["", "- "])
@pytest.mark.parametrize(
    "ad",
    ["Yıldız Perakende\nKasiyer", "Kasiyer\nYıldız Perakende", "Yıldız Perakende, Kasiyer", "Kasiyer, Yıldız Perakende", "Yıldız Perakende\nMuğla\nKasiyer",
     "Yıldız Perakende\nMağaza Müdür Yardımcısı", "Yıldız Perakende\nDirector of Sales", "Yıldız Perakende\nKasa sorumlusu"],
)  # fmt: skip
def test_tarihsiz_is_hangi_duzende_yazilirsa_yazilsin_ayri_kayittir(ad, madde, ayrac):
    tarihsiz = f"{ad}\n{madde}Kasa raporlarını denetledim."
    beklenen = (ad.replace("\n", " / "), [], [f"{madde}Kasa raporlarını denetledim."])
    for sira in ([_MERKUR, tarihsiz, _CINAR], [_MERKUR, _CINAR, tarihsiz], [tarihsiz, _MERKUR, _CINAR]):
        isler = _isler("Deneyim\n" + ayrac.join(sira))
        assert isler[sira.index(tarihsiz)] == beklenen
        assert [t for _, t, _ in isler] == [[(2021, 2024)] if s is _MERKUR else [(2016, 2018)] if s is _CINAR else [] for s in sira]


@pytest.mark.parametrize(
    "satir",
    ["Takım lideri desteği", "Müdür onayı süreçleri", "Uzman ekiple koordinasyon", "Müdür, uzman ve ekip toplantıları", "Yönetici raporları",
     "Saha Mühendisi Eğitimleri", "Takım lideri", "- Takım Lideri"],
)  # fmt: skip
def test_unvan_gecen_kisa_aciklama_yeni_is_baslatmaz(satir):
    ilk, ikinci = _isler(f"Deneyim\n{_MERKUR}\n{satir}\nStok saydım.\n{_CINAR}")
    assert ilk[2] == ["Sevkiyat planı hazırladım.", satir, "Stok saydım."] and ikinci[1] == [(2016, 2018)]


def test_aciklamasiz_tarihsiz_isler_birbirine_ve_tarihli_ise_karismaz():
    isler = _isler(f"Deneyim\n{_MERKUR}\nYıldız Perakende\nKasiyer\nDefne Market\nGarson\n{_CINAR}")
    assert [b for b, _, _ in isler[1:3]] == ["Yıldız Perakende / Kasiyer", "Defne Market / Garson"]
    assert isler[3][0] == "Çınar Gıda / Plasiyer / 2016 - 2018"


def test_fiilsiz_aciklamadan_sonraki_tarihsiz_is_ayrilir():
    metin = f"Deneyim\n{_MERKUR}\nStok sayımı\nYıldız Perakende\nKasiyer\nKasa raporlarını denetledim."
    assert _isler(metin) == [
        ("Merkür Lojistik / Depo Uzmanı / 2021 - 2024", [(2021, 2024)], ["Sevkiyat planı hazırladım.", "Stok sayımı"]),
        ("Yıldız Perakende / Kasiyer", [], ["Kasa raporlarını denetledim."]),
    ]


def test_sirasi_otekilerden_farkli_tarihsiz_isler_yanlis_eslesmez():
    """Kurum mu unvan mı önce yazılmış anlaşılamıyorsa hiçbir unvan komşu kuruma verilmez."""
    for adlar in ("Stok sayımı\nKasiyer\nYıldız Perakende\nGarson\nDefne Market", "Yıldız Perakende\nKasiyer\nDefne Market\nGarson"):
        for baslik, _, _ in _isler(f"Deneyim\nDepo Uzmanı\nMerkür Lojistik\n2021 - 2024\nSevkiyat planı hazırladım.\n{adlar}"):
            assert not ("Yıldız" in baslik and "Garson" in baslik) and not ("Defne" in baslik and "Kasiyer" in baslik)


# --- Projeler ---


def _projeler(metin):
    return [(" / ".join(k.baslik), list(k.govde)) for k in kayitlari_bul(metin) if k.turler == {"proje"}]


@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
def test_adi_ve_aciklamasi_ayni_satirda_olan_projeler_ayrilir(ayrac):
    projeler = ["Stok Takip: Depo sayımını otomatikleştirir.\nTeknolojiler: Django", "Kitap öneri sistemi: Okur geçmişini inceler.\nRol: Geliştirici\nSonuç: Arama hızlandı.",
                "Chatbot: Soruları yanıtlar.\nTeknolojiler: Redis"]  # fmt: skip
    assert _projeler("Projeler\n" + ayrac.join(projeler)) == [(p.split("\n")[0], p.split("\n")[1:]) for p in projeler]


def test_yalniz_bir_projenin_aciklamasi_adinin_yanindaysa_komsusuna_gecmez():
    for govde in ("Depo sayımını otomatikleştirir.", "Depo sayımı"):
        ilk, ikinci = _projeler(f"Projeler\nStok Takip\n{govde}\nDuygu Analizi: Yorumları sınıflandırır.\nTeknolojiler: PyTorch")
        assert "Stok Takip" in ilk[0] and "PyTorch" not in str(ilk) and "Yorumları" not in str(ilk)
        assert ikinci == ("Duygu Analizi: Yorumları sınıflandırır.", ["Teknolojiler: PyTorch"])


@pytest.mark.parametrize("ad", ["Not Defteri", "Takım Yönetimi", "Web Kazıyıcı", "Ders Takip", "Müşteri Takip Sistemi"])
def test_etikete_benzeyen_proje_adi_usttekine_katilmaz(ad):
    assert _projeler(f"Projeler\nStok Takip: Depo sayar.\nRol: Geliştirici\n{ad}: Kayıtları saklar.")[1:] == [(f"{ad}: Kayıtları saklar.", [])]


def test_tarihli_projelerin_arasindaki_aciklamali_ad_ayri_projedir():
    metin = "Projeler\nStok Takip\n2021 - 2022\nDepo sayımını yapar.\nDuygu Analizi: Yorumları sınıflandırır.\nRota Planlama\n2019 - 2020\nYol bulur."
    assert [b.split(" /")[0] for b, _ in _projeler(metin)] == ["Stok Takip", "Duygu Analizi: Yorumları sınıflandırır.", "Rota Planlama"]


def test_yinelenen_etiket_proje_adi_degildir():
    metin = "Projeler\nStok Takip\nÖlçek: On depo.\nDjango kullandım.\nDuygu Analizi\nÖlçek: Bin yorum.\nPyTorch kullandım."
    assert _projeler(metin) == [
        ("Stok Takip", ["Ölçek: On depo.", "Django kullandım."]), ("Duygu Analizi", ["Ölçek: Bin yorum.", "PyTorch kullandım."]),
    ]  # fmt: skip


@pytest.mark.parametrize(
    "ad", ["Proje Adı: Kütüphane Botu", "Proje Adı: Kampüs duyuru kaydı", "Akıllı Sulama Robotu", "Üniversite Öğrenci Kartı", "Kütüphane takip botu"]
)
def test_fiile_benzeyen_proje_adi_aciklama_sayilmaz(ad):
    metin = f"Projeler\nProje Adı: Stok Takip\nDepo sayımını yapar.\nTeknolojiler: Django\n{ad}\nSoruları yanıtlar.\nTeknolojiler: Redis"
    assert _projeler(metin)[1] == (ad, ["Soruları yanıtlar.", "Teknolojiler: Redis"])


def test_projedeki_fiilli_cumle_aciklama_kalir():
    assert _projeler("Projeler\nStok Takip\nDepo sayımı otomatik yapıldı\nYeni Modül Geliştirdim") == [
        ("Stok Takip", ["Depo sayımı otomatik yapıldı", "Yeni Modül Geliştirdim"])
    ]


@pytest.mark.parametrize("etiket", ["Yetenekler", "Skills", "Diller", "Teknik Beceriler"])
@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
def test_her_projede_yinelenen_beceri_satiri_o_projenindir(etiket, ayrac):
    projeler = [f"Stok Takip\nDepo sayımını yapar.\n{etiket}: Django", f"Duygu Analizi\n{etiket}: PyTorch\nYorumları sınıflandırır."]
    assert _projeler("Projeler\n" + ayrac.join(projeler)) == [(p.split("\n")[0], p.split("\n")[1:]) for p in projeler]


def test_tek_beceri_satiri_hicbir_projeye_yazilmaz_ama_sonraki_proje_kaybolmaz():
    metin = "Projeler\nStok Takip\nDepo sayımını yapar.\nYetenekler: Django\nDuygu Analizi\nYorumları sınıflandırır."
    assert _projeler(metin) == [("Stok Takip", ["Depo sayımını yapar."]), ("Duygu Analizi", ["Yorumları sınıflandırır."])]
    assert [k.baslik for k in kayitlari_bul(metin) if k.turler == {"beceri"}] == [("Django",)]


@pytest.mark.parametrize(
    "ek",
    ["Beceriler: Excel", "\nBeceriler: Excel", "Beceriler: Excel\nWord", "Beceriler\nExcel", "\nYetenekler: Excel", "Yetenekler: Excel\nYetenekler: Word",
     "Beceriler: Excel\nTakım çalışmasına yatkınım.", "Beceriler: Excel\n\nMerkür Lojistik\nDepo Uzmanı\n2021 - 2024\nSevkiyat planı hazırladım.",
     "Referans: Ali Kaya\nReferans: Can Kaya"],
)  # fmt: skip
def test_gercek_beceri_bolumu_projeleri_bitirir(ek):
    for etiket in ("Teknolojiler", "Yetenekler"):
        projeler = f"Stok Takip\nDepo sayımını yapar.\n{etiket}: Django\nDuygu Analizi\nYorumları sınıflandırır.\n{etiket}: PyTorch"
        assert _projeler(f"Projeler\n{projeler}\n{ek}") == [
            ("Stok Takip", ["Depo sayımını yapar.", f"{etiket}: Django"]), ("Duygu Analizi", ["Yorumları sınıflandırır.", f"{etiket}: PyTorch"]),
        ]  # fmt: skip


def test_islerdeki_beceri_satiri_projelerin_altindaki_genel_listeyi_projeye_baglamaz():
    metin = "Deneyim\nAlfa - Uzman\n2020 - 2021\nYetenekler: SAP\nRapor yazdım.\nProjeler\nStok Takip\nDepo sayımını yapar.\nYetenekler: Excel"
    assert _projeler(metin) == [("Stok Takip", ["Depo sayımını yapar."])]


def test_beceri_satirinin_altindaki_sahipsiz_cumle_ve_sonraki_projeler_karismaz():
    metin = "Projeler\nStok Takip\nYetenekler: Django\nDepo sayımını yapar.\nDuygu Analizi\n{}Yorumları sınıflandırır.\nRota Planlama\nYol bulur."
    for tarih in ("", "2021 - 2022\n"):
        projeler = _projeler(metin.format(tarih))
        assert [b.split(" /")[0] for b, _ in projeler] == ["Stok Takip", "Duygu Analizi", "Rota Planlama"]
        assert [g for _, g in projeler] == [[], ["Yorumları sınıflandırır."], ["Yol bulur."]]


@pytest.mark.parametrize("son", ["Duygu Analizi (Neo4j)\nYorumları sınıflandırır.", "Duygu Analizi\n- Teknolojiler: PyTorch"])
def test_teknolojisi_yazilmis_son_projenin_altindaki_liste_projeye_yazilmaz(son):
    assert "Excel" not in str(_projeler(f"Projeler\nStok Takip\nDepo sayımını yapar.\nYetenekler: Django\n{son}\nYetenekler: Excel"))


def test_tarihli_projelerin_arasindaki_tarihsiz_proje_ayridir():
    metin = "Projeler\nStok Takip\n2021 - 2022\nDepo sayımını yapar.\nDuygu Analizi\nYorumları sınıflandırır.\nRota Planlama\n2019 - 2020\nYol bulur."
    assert [b for b, _ in _projeler(metin)] == ["Stok Takip / 2021 - 2022", "Duygu Analizi", "Rota Planlama / 2019 - 2020"]


def test_maddeyle_yazilan_proje_adlari_ayrilir_ozellik_maddeleri_ayrilmaz():
    adlar = ["- Stok Takip: Depo sayar.", "Duygu Analizi: Yorumları sınıflandırır.", "- Rota Planlama: Yol bulur."]
    assert [b for b, _ in _projeler("Projeler\n" + "\nTeknolojiler: Redis\n".join(adlar))] == adlar
    assert len(_projeler("Projeler\nStok Takip\n- Rapor modülü: PDF üretir.\n- Sayım modülü: Barkod okur.")) == 1


@pytest.mark.parametrize("ust", ["Teknolojiler: Django", "- Teknolojiler: Django", "Yetenekler: Django"])
@pytest.mark.parametrize("ad", ["Duygu Analizi", "- Duygu Analizi", "Duygu analizi uygulaması"])
def test_teknolojileri_yazilan_projenin_altindaki_aciklamali_ad_yeni_projedir(ust, ad):
    son = f"{ad}: Yorumları sınıflandırır."
    projeler = _projeler(f"Projeler\nStok Takip\nDepo sayımını yapar.\n{ust}\n{son}\nTeknolojiler: PyTorch")
    assert projeler[0][0] == "Stok Takip" and projeler[1:] == [(son, ["Teknolojiler: PyTorch"])]


def test_teknolojiden_sonraki_ozellik_maddesi_projede_kalir():
    assert len(_projeler("Projeler\nStok Takip\n- Teknolojiler: Django\n- Rapor modülü: PDF üretir.\n- Sonuç: Hata azaldı.")) == 1


def test_iki_teknoloji_satirinin_arasindaki_madde_yeni_projedir():
    son = "- Duygu analizi uygulaması: Yorumları sınıflandırır."
    assert _projeler(f"Projeler\nStok Takip\nTeknolojiler: Django\n{son}\nTeknolojiler: PyTorch")[1:] == [(son, ["Teknolojiler: PyTorch"])]


def test_beceri_satirindan_sonra_rol_satiriyla_baslayan_proje_kaybolmaz():
    metin = "Projeler\nStok Takip\nDepo sayımını yapar.\nYetenekler: Django\nÜniversite Yemek Uygulaması\nRol: Geliştirici\nBakiyeyi gösterir."
    assert _projeler(metin)[1] == ("Üniversite Yemek Uygulaması", ["Rol: Geliştirici", "Bakiyeyi gösterir."])


def test_projelerden_sonraki_basliksiz_okul_proje_olmaz():
    metin = "Projeler\nStok Takip\nDepo sayımını yapar.\nBeceriler: Excel\n\nKuzey Üniversitesi\n2014 - 2018\nMatematik okudum."
    assert [b for b, _ in _projeler(metin)] == ["Stok Takip"]


def test_tek_harfli_satir_projeleri_bozmaz():
    assert _projeler("Projeler\nA\n\nYetenekler: Go\nB\nC yapar.") == [("A", []), ("B", ["C yapar."])]


# --- Küçük harfli ve tireli proje adları ---


@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
@pytest.mark.parametrize(
    "duzen",
    ["- {}: {}\n  Kullanılan teknolojiler: {}", "{}\nRol: Geliştirici\n{}\nTeknolojiler: {}", "{}\n{}\nTeknolojiler: {}", "{}: {}\nTeknolojiler: {}",
     "{} – {}\nAraçlar: {}", "{} - {}\nAraçlar: {}", "{} — {}\nRol – Geliştirici\nAraçlar: {}", "- {} – {}\nAraçlar: {}"],
)  # fmt: skip
def test_buyuk_harfli_bolumdeki_kucuk_harfli_proje_ustundekine_katilmaz(duzen, ayrac):
    for ad in ("kampüs harita uygulaması", "Kampüs Haritası"):
        projeler = [duzen.format("Sera Otomasyonu", "Nemi ölçer.", "Arduino"), duzen.format(ad, "Derslikleri gösterir.", "Kotlin")]
        ilk, ikinci = _projeler("Projeler\n" + ayrac.join(projeler))
        assert "Sera" in ilk[0] and "Arduino" in str(ilk) and "Nemi" in str(ilk) and "Kotlin" not in str(ilk) and "Derslik" not in str(ilk)
        assert ad in ikinci[0] and "Kotlin" in str(ikinci) and "Derslik" in str(ikinci)


def test_ayni_etiket_bir_projede_iki_kez_gecmez():
    """Adı bulunamayan ikinci projenin rolü ve teknolojisi ilkine yazılmaz."""
    metin = "Projeler\nSera Otomasyonu\nRol: Geliştirici\nNemi ölçer.\nDerslikleri ve binaları gösterir.\nRol: Tasarımcı\nKotlin kullandım."
    assert "Tasarımcı" not in str(_projeler(metin)[0]) and "Kotlin" not in str(_projeler(metin)[0])


@pytest.mark.parametrize("satir", ["- Rapor modülü – PDF üretir.", "Sonuç – Hata azaldı.", "Teknolojiler: Go, Redis,\nkafka", "Depo sayımını yapan ve\nrapor üreten uygulama"])
def test_tireli_ozellik_ic_etiket_ve_tasan_satir_projede_kalir(satir):
    assert len(_projeler(f"Projeler\nStok Takip\n{satir}\nBarkod okur.")) == 1


# --- Unvan sözlüğü ---


@pytest.mark.parametrize(
    "unvan", ["Resepsiyonist", "Eczacı", "Ebe", "Avukat", "Stajyer Avukat", "Veteriner", "Veteriner Hekim", "Diş Hekimi", "Fizyoterapist", "Güvenlik Görevlisi", "Satış Elemanı",
              "Elektrikçi", "Grafiker", "Çevirmen", "Kuaför", "Laborant", "Kaynakçı", "Barmen"]
)  # fmt: skip
@pytest.mark.parametrize("kurum", ["Doruk Eczanesi", "Pati Veteriner", "Pati Veteriner Kliniği", "Avukat Kaya Hukuk Bürosu", "Kaya Avukatlık", "Işıl Kuaför", "Doktor Kaya Polikliniği"])
def test_meslek_adi_tarihsiz_isi_ayirir_kurum_adi_unvan_sayilmaz(unvan, kurum):
    for ad in (f"{kurum}\n{unvan}", f"{kurum}, {unvan}"):
        isler = _isler(f"Deneyim\n{_MERKUR}\n{ad}\nKayıt tuttum.\n{_CINAR}")
        assert [b for b, _, _ in isler][1] == ad.replace("\n", " / ") and isler[0][2] == ["Sevkiyat planı hazırladım."]


@pytest.mark.parametrize("kurum", ["Doruk Eczanesi", "Pati Veteriner", "Avukat Kaya Hukuk Bürosu", "Kaya Avukatlık", "Işıl Kuaför"])
def test_meslek_adi_gecen_kurum_tek_basina_is_baslatmaz(kurum):
    assert len(_isler(f"Deneyim\n{_MERKUR}\n{kurum}\nZiyaretlerini planladım.\n{_CINAR}")) == 2


# --- Kuralların sınır durumları ---


@pytest.mark.parametrize(
    "ara, baslik",
    [
        ("Stok sayımı\nYıldız Perakende, Kasiyer", "Yıldız Perakende, Kasiyer"),
        ("Yıldız Perakende\nKasiyer, Muğla", "Yıldız Perakende / Kasiyer, Muğla"),
        ("Stok Sayımı\n\nKasiyer\nYıldız Perakende", "Kasiyer / Yıldız Perakende"),
    ],
)
def test_tarihsiz_isin_basligi_tam_yerinde_baslar(ara, baslik):
    assert _isler(f"Deneyim\n{_MERKUR}\n{ara}\nKasa raporlarını denetledim.\n{_CINAR}")[1] == (baslik, [], ["Kasa raporlarını denetledim."])


def test_kucuk_harfli_cvde_tarihsiz_is_ayrilir():
    isler = _isler(f"Deneyim\n{_MERKUR}\nYıldız Perakende, Kasiyer\nKasa raporlarını denetledim.\n{_CINAR}".lower())
    assert isler[1] == ("yıldız perakende, kasiyer", [], ["kasa raporlarını denetledim."])


@pytest.mark.parametrize("ilk", ["Depo Uzmanı\nMerkür Lojistik\n2021 - 2024", "Merkür Lojistik - Depo Uzmanı\n2021 - 2024"])
def test_sirasi_bilinmeyen_islerin_aciklamasi_usttekine_gecmez(ilk):
    metin = f"Deneyim\n{ilk}\nSevkiyat planı hazırladım.\nStok sayımı\nKasiyer\nYıldız Perakende\nGarson\nDefne Market\nServis yaptım."
    isler = _isler(metin)
    assert "Servis yaptım." not in isler[0][2]
    assert not any("Yıldız" in b and "Garson" in b for b, _, _ in isler)


def test_maddeli_ilk_projeden_sonra_aciklama_altindaki_madde_de_projedir():
    metin = "Projeler\n- Stok Takip: Depo sayar.\nDuygu Analizi: Yorumları sınıflandırır.\nOn bin yorum okundu.\n- Rota planlama: Yol bulur."
    assert [b for b, _ in _projeler(metin)][1:] == ["Duygu Analizi: Yorumları sınıflandırır.", "- Rota planlama: Yol bulur."]


@pytest.mark.parametrize(
    "satir", ["- Rapor Modülü: PDF üretir.", "Bu sürümde yer alan yeni modüller şunlardır: stok ve rapor."]
)
def test_iki_nokta_iceren_aciklama_yeni_proje_baslatmaz(satir):
    assert _projeler(f"Projeler\nStok Takip\nDepo sayımını yapar.\n{satir}") == [("Stok Takip", ["Depo sayımını yapar.", satir])]


def test_aciklamasi_alt_satira_tasan_proje_adi_ad_kalir():
    metin = "Projeler\nStok Takip\nDepo sayar.\nDuygu Analizi: Müşteri yorumlarını ve puanları\nsınıflandıran uygulama."
    assert _projeler(metin)[1] == ("Duygu Analizi: Müşteri yorumlarını ve puanları", ["sınıflandıran uygulama."])


@pytest.mark.parametrize(
    "ara, ek",
    [("", "\nYetenekler: Excel"), ("Eğitim\nKuzey Lisesi\nKişisel Projeler\nRota Planlama\nYol bulur.\n", "Yetenekler: Excel")],
)
def test_bosluk_veya_baska_bolumle_ayrilan_liste_yinelenmis_sayilmaz(ara, ek):
    metin = f"Projeler\nStok Takip\nDepo sayar.\nYetenekler: Django\n{ara or 'Duygu Analizi' + chr(10) + 'Yorum okur.' + chr(10)}{ek}"
    assert "Excel" not in str(_projeler(metin))


def test_yinelenen_referans_satiri_projeye_yazilmaz():
    assert "Kaya" not in str(_projeler("Projeler\nStok Takip\nDepo sayar.\nReferans: Ali Kaya\nDuygu Analizi\nYorum okur.\nReferans: Can Kaya"))


def test_adinda_yil_olan_projenin_beceri_satiri_kendisinindir():
    projeler = _projeler("Projeler\nStok Takip (2021)\nDepo sayar.\nYetenekler: Django\nDuygu Analizi (2020)\nYorum okur.\nYetenekler: PyTorch")
    assert [g[-1] for _, g in projeler] == ["Yetenekler: Django", "Yetenekler: PyTorch"]


@pytest.mark.parametrize(
    "ek", ["Beta - Uzman (2020 - 2021)\nRapor yazdım.", "- Ofis programları: Word bilirim.", "Araçlar: Jira kullanırım.", "Depo Uzmanı\n2021 - 2024\nSevkiyat yaptım."]
)
def test_beceri_bolumunun_devami_proje_olmaz(ek):
    assert _projeler(f"Projeler\nStok Takip\nDepo sayar.\nBeceriler: Excel\n{ek}") == [("Stok Takip", ["Depo sayar."])]


def test_farkli_etiketli_beceri_satirlari_arasindaki_proje_kaybolmaz():
    metin = "Projeler\nStok Takip\nDepo sayar.\nYetenekler: Django\nDuygu Analizi\nSkills: PyTorch\nRota Planlama\nYol bulur."
    assert _projeler(metin) == [("Stok Takip", ["Depo sayar."]), ("Duygu Analizi", []), ("Rota Planlama", ["Yol bulur."])]


def test_tarihli_projenin_fiilsiz_aciklamasindan_sonraki_aciklamali_ad_ayrilir():
    metin = "Projeler\nStok Takip\n2021 - 2022\nDepo sayımı\nDuygu Analizi: Yorumları sınıflandırır."
    assert _projeler(metin)[-1] == ("Duygu Analizi: Yorumları sınıflandırır.", [])


def test_projenin_kurum_gorev_ve_tarih_etiketleri_projeden_ayrilmaz():
    (proje,) = kayitlari_bul("Projeler\nStok Takip\nKurum: Alfa\nGörev: Geliştirici\nTarih: 2020 - 2021\nDepo sayar.")
    assert proje.satirlar[0] == "Stok Takip" and len(proje.satirlar) == 5


def test_sirasi_belirsiz_fiilsiz_satir_tarihsiz_isin_basligina_girmez():
    metin = "Deneyim\nDepo Uzmanı\nMerkür Lojistik\n2021 - 2024\nSevkiyat yaptım.\nStok sayımı\nKasiyer\nYıldız Perakende\nKasa denetledim."
    assert not any("Stok" in b and "Kasiyer" in b for b, _, _ in _isler(metin))


@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
@pytest.mark.parametrize("duzen", ["{}: {}. ({})", "{}: {} ({})", "{} – {}. ({})", "{} - {} ({})", "{} ({2})\n{1}.", "- {}: {}. ({})"])
def test_teknolojisi_parantezde_yazan_projeler_karismaz(duzen, ayrac):
    duzen = duzen.replace("{}", "{0}", 1).replace("{}", "{1}", 1).replace("{}", "{2}", 1)
    for ad in ("kampüs harita uygulaması", "Kampüs Haritası"):
        projeler = [duzen.format("Sera Otomasyonu", "Nemi ölçer", "Arduino"), duzen.format(ad, "Derslikleri gösterir", "Kotlin")]
        ilk, ikinci = _projeler("Projeler\n" + ayrac.join(projeler))
        assert "Arduino" in str(ilk) and "Kotlin" not in str(ilk) and "Derslik" not in str(ilk)
        assert ad in ikinci[0] and "Kotlin" in str(ikinci)


def test_adinda_cizgi_olan_proje_yinelenen_etiketle_bolunmez():
    metin = "Projeler\nE-Ticaret Paneli: Siparişleri listeler.\nTeknolojiler: Vue\nE-Fatura Servisi: Fatura keser.\nTeknolojiler: Go"
    assert [b.split(":")[0] for b, _ in _projeler(metin)] == ["E-Ticaret Paneli", "E-Fatura Servisi"]


@pytest.mark.parametrize("ust", ["Depo sayımını ve", "Depo sayımını yapan, barkod ve karekod okuyabilen kapsamlı"])
def test_bitmemis_cumlenin_iki_noktali_devami_proje_adi_degildir(ust):
    assert len(_projeler(f"Projeler\nStok Takip\n{ust}\nraporlamayı sağlayan sistem: PDF üretir.")) == 1


@pytest.mark.parametrize("ayrac", ["\n", "\n\n"])
@pytest.mark.parametrize("etiket", ["Teknolojiler", "Yetenekler", "Kullandıklarım"])
def test_noktasiz_aciklama_rol_satirindan_sonra_projeden_kopmaz(etiket, ayrac):
    projeler = [f"Sera Otomasyonu\nRol: Geliştirici\nNemi ölçer\n{etiket}: Arduino", f"Fatura Okuyucu\nRol: Geliştirici\nTutarı çıkarır\n{etiket}: OpenCV"]
    assert [list(k.satirlar) for k in kayitlari_bul("Projeler\n" + ayrac.join(projeler))] == [p.split("\n") for p in projeler]


@pytest.mark.parametrize("duzen", ["{}\n{}\nKullandıklarım: {}", "{}\n- {}\n- Kullandıklarım: {}", "{}\nRol: Geliştirici\n{}\nKullandıklarım: {}"])
def test_yinelenen_bilinmeyen_etiketin_altindaki_kucuk_harfli_ad_yeni_projedir(duzen):
    projeler = [duzen.format("Sera Otomasyonu", "Nemi ölçer.", "Arduino"), duzen.format("kampüs haritası", "Derslikleri gösterir.", "Kotlin")]
    assert [list(k.satirlar) for k in kayitlari_bul("Projeler\n" + "\n".join(projeler))] == [p.split("\n") for p in projeler]


@pytest.mark.parametrize("duzen", ["{}\nKurum: Alfa\nTarih: 2021 - 2022\n{}\nTeknolojiler: {}", "{} (2021)\n{}\nTeknolojiler: {}"])
def test_ilk_proje_adi_kucuk_harfliyse_tarihli_projeler_bozulmaz(duzen):
    projeler = [duzen.format("sera otomasyonu", "Nemi ölçer", "Arduino"), duzen.format("Fatura Okuyucu", "Tutarı çıkarır", "OpenCV")]
    assert [list(k.satirlar) for k in kayitlari_bul("Projeler\n" + "\n\n".join(projeler))] == [p.split("\n") for p in projeler]


def test_ilk_ad_kucuk_harfliyse_noktasiz_projeler_tek_kayitta_birlesmez():
    metin = "Projeler\nsera otomasyonu (Arduino)\nNemi ölçer\nkampüs haritası (Kotlin)\nDerslikleri gösterir"
    assert not any("Arduino" in str(p) and "Kotlin" in str(p) for p in _projeler(metin))


def _ilkler(metin):
    return [k.satirlar[0] for k in kayitlari_bul(f"Projeler\n{metin}")]


@pytest.mark.parametrize(
    "metin, ilkler",
    [
        ("Sera Otomasyonu\n- Nemi ölçer (Arduino)\nkampüs haritası\n- Derslik gösterir", ["Sera Otomasyonu", "kampüs haritası"]),
        ("Sera Otomasyonu\nNemi ölçer.\nbarkod okur.", ["Sera Otomasyonu"]),
        ("Sera Otomasyonu\nNemi ölçer.\nraporları her gün otomatik olarak yöneticiye gönderen ek modül", ["Sera Otomasyonu"]),
        ("Sera Otomasyonu (Arduino)\nsulama sistemi\nNemi ölçer.", ["Sera Otomasyonu (Arduino)"]),
        ("- Sera Otomasyonu: Nemi ölçer.\n- Kampüs haritası yaptım.\n- Fatura okudum.", ["- Sera Otomasyonu: Nemi ölçer.", "- Kampüs haritası yaptım.", "- Fatura okudum."]),
        ("- Sera Otomasyonu: Nemi ölçer.\n- Teknolojiler: Go\n- Chatbot: Yanıt verir.", ["- Sera Otomasyonu: Nemi ölçer.", "- Chatbot: Yanıt verir."]),
        ("- Sera Otomasyonu: Nemi ölçer.\nDuygu Analizi\n- Yorum okur.\n- Grafik çizer.", ["- Sera Otomasyonu: Nemi ölçer.", "Duygu Analizi"]),
        ("Proje Adı: Sera\nNemi ölçer.\nSulama planı\nProje Adı: Chatbot\nYanıt verir.", ["Proje Adı: Sera", "Sulama planı", "Proje Adı: Chatbot"]),
        ("Stok Takip\nGeliştirici - Alfa Yazılım\nDepo sayar.", ["Stok Takip"]),
        ("Stok Takip\nDepodaki bütün ürünleri barkodla sayar ve eksikleri raporlar.\nduygu analizi: Yorum okur.", ["Stok Takip", "duygu analizi: Yorum okur."]),
        ("Stok Takip\n2021 - 2022\nDepo sayar.\nKurum: Alfa\nBarkod okur.", ["Stok Takip"]),
    ],
)
def test_proje_sinirlari(metin, ilkler):
    assert _ilkler(metin) == ilkler


def test_tarihten_sonraki_yinelenen_beceri_satiri_aciklamadir():
    metin = "Projeler\nStok Takip\n2021 - 2022\nYetenekler: Django\nDepo sayar.\nDuygu Analizi\n2020 - 2021\nYetenekler: PyTorch\nYorum okur."
    assert [g for _, g in _projeler(metin)] == [["Yetenekler: Django", "Depo sayar."], ["Yetenekler: PyTorch", "Yorum okur."]]


def test_tarihleri_belirsiz_bolumde_de_aciklamali_ad_ayri_projedir():
    metin = "Alfa - Panel (2021 - 2024)\nBütçe planı\n2018 - 2020\nBeta - Servis\nFatura kesildi.\nStok sayımı\nDuygu Analizi: Yorum okur."
    assert _ilkler(metin)[-1] == "Duygu Analizi: Yorum okur."


@pytest.mark.parametrize("kurum", ["Avukat Kaya Hukuk Bürosu", "Veteriner Kaya Kliniği", "Pati Veteriner"])
def test_meslek_adi_gecen_kurumun_genel_tarihi_altindaki_unvan_kurumu_devralir(kurum):
    assert kayitlari_bul(f"Deneyim\n{kurum} 2018 - 2024\nSekreter 2020 - 2022\nKayıt tuttum.")[-1].miras == (f"{kurum} 2018 - 2024",)


@pytest.mark.parametrize("ilk", ["Stok Takip: Depo sayar.", "Stok Takip – Depo sayar.", "- Stok Takip: Depo sayar."])
def test_aciklamasi_bitmis_adin_altindaki_ad_yeni_projedir(ilk):
    assert _ilkler(f"{ilk}\nDuygu Analizi\nYorum okur.") == [ilk, "Duygu Analizi"]
    assert _ilkler(f"{ilk}\n2021 - 2022\nBarkod okur.") == [ilk]


@pytest.mark.parametrize("ad", ["Fatura Okuyucu", "Fatura Okuma Robotu"])
@pytest.mark.parametrize("ust", ["{}\n2021 - 2022\nTutarı okur.", "Proje Adı: {}\nTutarı okur.\nTeknolojiler: Go"])
@pytest.mark.parametrize("alt", ["- Chatbot\nYanıt verir.", "- Chatbot: Yanıt verir.", "- Chatbot – Yanıt verir. (Rasa)", "- Chatbot: Yanıt verir.\n- Teknolojiler: Rasa"])
def test_cumlenin_altindaki_tek_maddeli_ad_usttekine_yazilmaz(ad, ust, alt):
    ust = ust.format(ad)
    assert [list(k.satirlar) for k in kayitlari_bul(f"Projeler\n{ust}\n{alt}")] == [ust.split("\n"), alt.split("\n")]


@pytest.mark.parametrize(
    "maddeler",
    ["- Raporlama: PDF üretir.\n- Bildirim: Uyarı yollar.", "- Raporlama modülü: PDF üretir.", "- Docker.", "- Teknolojiler: Go"],
)
def test_cumlenin_altindaki_ozellik_maddeleri_projede_kalir(maddeler):
    assert len(kayitlari_bul(f"Projeler\nFatura Okuyucu\nTutarı okur.\n{maddeler}")) == 1


def test_iki_noktayla_acilan_listenin_tek_maddesi_projede_kalir():
    assert len(kayitlari_bul("Projeler\nFatura Okuyucu\nTutarı okur.\nTeknolojiler:\n- Docker")) == 1


@pytest.mark.parametrize("alt", ["- chatbot: Yanıt verir.", "- chatbot\nYanıt verir."])
def test_tarihli_projenin_altindaki_kucuk_harfli_tek_maddeli_ad_usttekine_yazilmaz(alt):
    ust = "Fatura Okuma Robotu\n2021 - 2022\nTutarı okur."
    assert list(kayitlari_bul(f"Projeler\n{ust}\n{alt}")[0].satirlar) == ust.split("\n")


@pytest.mark.parametrize("maddeler", ["- Raporlama: PDF üretir.\n- Bildirim: Uyarı yollar.", "- Uyarı mesajı gönderildi", "- PDF üretir.", "- her gün yöneticiye yollanan ek rapor modülü"])
def test_tarihli_projenin_ozellik_maddeleri_projede_kalir(maddeler):
    assert len(kayitlari_bul(f"Projeler\nFatura Okuyucu\n2021 - 2022\nTutarı okur.\n{maddeler}")) == 1


@pytest.mark.parametrize("alt", ["Duygu Analizi\n2021 - 2022\nYorum okur.", "Duygu Analizi 2021 - 2022\nYorum okur."])
def test_tarihsiz_ilk_kucuk_satir_sonraki_tarih_yuzunden_ad_sayilmaz(alt):
    kayitlar = [list(k.satirlar) for k in kayitlari_bul(f"Projeler\nsera otomasyonu\nNemi ölçer\n{alt}")]
    assert not any("sera otomasyonu" in k and "Yorum okur." in k for k in kayitlar)


@pytest.mark.parametrize(
    "kayitlar",
    [
        [["Akıllı Ev Kartı", "2021 - 2022", "Nemi ölçer."]],
        [["Sera Otomasyonu", "2021 - 2022", "Yorum okur ve"], ["Chatbot", "Yanıt verir."]],
        [["sera otomasyonu"], ["Duygu Analizi 2020", "Yorum okur."]],
        [["sera otomasyonu", "2021 - 2022", "Nemi ölçer"]],
        [["- Chatbot"], ["2021 - 2022", "Teknolojiler: Go"]],
        [["Sera Otomasyonu", "2021 - 2022", "nemi ölçen ve", "raporlayan modül"]],
        [["Sera Otomasyonu", "2021 - 2022", "- Nem ölçümü"]],
        [["Sera Otomasyonu", "Nemi ölçer.", "Teknolojiler: Go", "- rapor modülü: PDF üretir."]],
        [["Sera Otomasyonu", "2021 - 2022", "Nemi ölçer.", "- Teknolojiler: Go"]],
        [["Chatbot", "Sera Kartı", "Nemi ölçer."]],
        [["Sera Otomasyonu", "Nemi ölçer.", "raporları yolladı"]],
        [["Fatura Okuma Robotu"], ["Tutarı buldu", "Chatbot", "Randevu oluşturur"]],
        [["kampüs haritası"], ["Rol: Geliştirici", "Derslik gösterir."]],
        [["Fatura Okuma Robotu"], ["Rol: Geliştirici", "Tutarı buldu", "Chatbot", "Randevu oluşturur"]],
        [["Stok Takip: Depo sayar"], ["kampüs haritası", "2021 - 2022", "Derslik gösterir."]],
        [["Chatbot: Randevu oluşturur."], ["sera otomasyonu", "Nemi ölçer."]],
        [["Stok Takip: Depo sayımı"], ["Chatbot"]],
        [["Stok Takip: Depo sayımı"], ["Duygu Analizi", "Yorum okur."]],
        [["Chatbot"], ["Fatura Okuma Robotu", "Tutarı okur."]],
        [["Chatbot", "Kullandıklarım: Go", "Yanıt verir."]],
        [["Stok Takip – Alfa Yazılım", "Chatbot", "Yanıt verir."]],
        [["Chatbot", "Rol: Geliştirici", "Yanıt üretimi"]],
        [["Chatbot kurdum."], ["Rol: Geliştirici", "Yanıt üretimi"]],
        [["Sera Otomasyonu", "2021 - 2022", "Nemi ölçer."], ["Tarih: 2022 - 2023"]],
        [["Fatura Okuma Robotu"], ["Duygu Analizi 2020", "Yorum okur."]],
        [["Stok Takip: Depo sayımı"], ["Chatbot", "2021 - 2022", "Yanıt verir."]],
    ],
)
def test_proje_ad_kurallari(kayitlar):
    metin = "\n".join(satir for kayit in kayitlar for satir in kayit)
    assert [list(k.satirlar) for k in kayitlari_bul(f"Projeler\n{metin}")] == kayitlar


def test_ara_listenin_altindaki_kucuk_harfli_ad_usttekine_yazilmaz():
    metin = "Projeler\nSera Otomasyonu\nNemi ölçer.\nYetenekler: Go\nkampüs haritası\nDerslik gösterir."
    assert [list(k.satirlar) for k in kayitlari_bul(metin)] == [["Go"], ["Sera Otomasyonu", "Nemi ölçer."], ["kampüs haritası", "Derslik gösterir."]]


def test_ara_listenin_altindaki_kurum_etiketi_proje_adi_sayilmaz():
    metin = "Projeler\nSera Otomasyonu\nNemi ölçer.\nYetenekler: Go\nKurum: Alfa\nYorum okur."
    assert list(kayitlari_bul(metin)[0].satirlar) == ["Sera Otomasyonu", "Nemi ölçer."]


def test_ara_listenin_altindaki_fiile_benzeyen_ad_usttekine_yazilmaz():
    metin = "Projeler\nSera Otomasyonu\nNemi ölçer.\nYetenekler: Go\nAkıllı Ev Kartı\nKapıyı açar."
    assert [list(k.satirlar) for k in kayitlari_bul(metin)] == [["Go"], ["Sera Otomasyonu", "Nemi ölçer."], ["Akıllı Ev Kartı", "Kapıyı açar."]]


@pytest.mark.parametrize("ayrac", ["\n\n", "\n\n\n"])
def test_bosluktan_sonraki_tarihsiz_proje_ustteki_tarihli_projeye_katilmaz(ayrac):
    # Kısa, noktasız açıklama cümle sayılmaz; projeyi boş satırdan sonra gelen "Ad - Rol" satırı ayırır.
    kayitlar = [
        ["Stok Takip - Geliştirici", "2019 - 2021", "Sayımı hızlandırdım"],
        ["Randevu Botu - Geliştirici", "Randevuları yönettim"],
        ["Fatura Okuyucu - Geliştirici", "2016 - 2018", "Tutarları çıkardım"],
    ]
    metin = "Projeler\n" + ayrac.join("\n".join(k) for k in kayitlar)
    assert [list(k.satirlar) for k in kayitlari_bul(metin)] == kayitlar
