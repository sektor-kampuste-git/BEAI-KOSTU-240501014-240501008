# TESLIM — Yapay Zeka Destekli CV Asistanı

> *Bulut Bilişim ve Yapay Zeka Teknolojileri, Güz 2026* final projesi teslim dosyası.
> **Durum: taslak.** Proje ilerledikçe güncellenecek. Son hali Hafta 13 sunumunda teslim edilecek, aynı dosyanın PDF çıktısı (≤ 6 sayfa) LMS'e yüklenecek.
> <!-- Hocanın week11/proje_teslim_sablonu.md şablonuyla başlıkları karşılaştır. -->

## 1. Takım

| Öğrenci no | Ad Soyad | GitHub | Sorumluluk |
|---|---|---|---|
| <!-- 2405010xx --> | Betül Kulaksız | [@betulkulaksizz](https://github.com/betulkulaksizz) | CV veri işleme ve maskeleme, yapay zeka ve ilan arama |
| <!-- 2405010xx --> | <!-- ad soyad --> | [@elifyldz0](https://github.com/elifyldz0) | Uyum skoru ve öneriler, arayüz ve yayın |

Ortak işler: dokümantasyon, test ve güvenlik, sunum. Tüm üyeler kod yazar ve her dosyayı anlatabilir.

## 2. Bağlantılar

| | |
|---|---|
| GitHub reposu | https://github.com/sektor-kampuste-git/BEAI-KOSTU-240501014-240501008 |
| Canlı URL | <!-- Streamlit Cloud adresi --> |
| Demo videosu (≤ 2 dk) | <!-- YouTube (liste dışı) / Drive --> |
| İzler (Langfuse) | <!-- proje linki veya ekran görüntüsü --> |

## 3. Kullanım senaryosu (özet)

**Kim için?** Türkiye'de iş arayan, CV'sini ilanlara göre uyarlamakta zorlanan adaylar.
**Ne yapıyor?** CV'yi ilanla karşılaştırır, kaynak gösteren bir uyum skoru verir. Skor %60 ve üzerindeyse CV için öneriler sunar. Kullanıcı önerileri tek tek onaylar.
**Ne yapmıyor?** Başvuru göndermez, CV'ye olmayan beceri eklemez, aday elemez.

Ayrıntı: [`docs/kullanim_senaryosu.md`](docs/kullanim_senaryosu.md)

## 4. Zorunlu bileşenler ve kanıtlar

| # | Gereksinim | Kanıt dosyası | Durum |
|---|---|---|---|
| 1 | Tipli ve doğrulanmış çıktılar (≥ 3 doğrulayıcı) | `core/sema.py`, `tests/` | ⏳ |
| 2 | Türkçe derlemde RAG, kaynak atıflı | `core/rag.py`, `data/ilanlar.json` | ⏳ |
| 3 | Sıfır maliyetli deploy, gizli bilgiler ortam değişkenlerinde | Canlı URL, `.env.example` | ⏳ |
| 4 | Eval (≥ 15 / hedef 30 vaka), red team (≥ 8), izler | `evals/evaller.json`, koşucu çıktısı, red team tablosu | ⏳ |
| 5 | Maliyet ölçümü | `maliyet_hesapla.py`, README Bölüm 9 | ⏳ |
| 6 | Güvenlik ve yönetişim | README Bölüm 10, `docs/kullanim_senaryosu.md`, `docs/model_karti.md` | 🟡 README taslağı hazır |
| 7 | Sağlayıcıdan bağımsız kod, iki sağlayıcı | `.env.example`, `core/llm.py` | 🟡 `.env.example` hazır |
| 8 | README "AI kullanımı" bölümü | README Bölüm 11 | 🟡 başladı |

## 5. Değerlendirme sonuçları

| Tarih | N | Zorlayıcı vaka | Geçme oranı | Hakem | Hakem–insan uyumu | Model |
|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — |

**Red team:** — / 8 saldırı engellendi. Kırılan saldırılar ve eval'e eklenen vakalar: —

**Ne bozuldu, nasıl düzelttik:** —

**Çözemediğimiz sorunlar:** —

## 6. Maliyet

| İstek başına | 1.000 kullanıcı/ay | Model kademesi | Kaldıraçlar |
|---|---|---|---|
| — | — | Ucuz model: yapılandırma · Güçlü model: uyum | Önbellek, `max_tokens`, girdi sınırı |

## 7. Güvenlik ve yönetişim (özet)

- **EU AI Act:** İK alanı, Ek III. Yüksek riskli sistem yükümlülükleri Omnibus ile 2 Aralık 2027'de başlıyor. Araç aday tarafında çalışıyor ve kimseyi elemiyor, yine de yüksek riskli sistem önlemlerini gönüllü uyguluyoruz.
- **KVKK:** Kişisel veriler modele gitmeden önce maskelenir, CV saklanmaz, repoda yalnızca sentetik veri var.
- **İnsan onayı:** Her öneri *kabul / düzelt / reddet* ile onaylanır, başvuruyu kullanıcı yapar.
- **Yetki kısıtı:** Sistem yalnızca metin üretir, e-posta göndermez, dış siteye bağlanmaz.
- **Injection savunması:** CV ve ilan metni prompt'ta veri olarak ayrılır, çıktı şemaya zorlanır.

## 8. AI kullanımı (özet)

README [Bölüm 11](README.md#11-ai-kullanımı)'deki tablonun özeti. Ajanın yaptığı bir hata ve bizim düzeltmemiz: —

## 9. Sınırlar

- Uyum skoru bir tahmindir.
- Karmaşık PDF'lerde metin çıkarımı hatalı olabilir.
- İlan derlemi küçüktür.
- Streamlit Cloud soğuk başlangıç süresi: —

## 10. Son kontrol listesi

- [ ] Canlı URL gizli pencereden, giriş yapmadan açılıyor
- [ ] Repoda `.env`, anahtar veya token yok
- [ ] Repoda gerçek isim, TCKN, telefon, IBAN yok
- [ ] Eval tablosunda **tarih** ve **N** yazıyor
- [ ] "Ne bozuldu, nasıl düzelttik" bölümü dolu
- [ ] CI rozeti yeşil
- [ ] `python week10/portfolyo_kontrol.py <repo>` ≥ 8/10
- [ ] `docs/kullanim_senaryosu.md` ve `docs/model_karti.md` hazır
- [ ] Demo videosu ≤ 2 dakika
- [ ] Bu dosyanın PDF'i ≤ 6 sayfa, LMS'e yüklendi
