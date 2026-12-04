# TESLIM — Yapay Zeka Destekli CV Asistanı

> Hocanın [`week11/proje_teslim_sablonu.md`](https://github.com/sektor-kampuste-git/sektor-kampuste-git/blob/main/week11/proje_teslim_sablonu.md) şablonuna göre hazırlanmıştır.
> **Durum: taslak.** Proje ilerledikçe güncellenecek. Aynı dosyanın PDF çıktısı (≤ 6 sayfa) LMS'e yüklenecek.

## Takım
| Ad Soyad | Üniversite / No | GitHub | Sorumluluk |
|---|---|---|---|
| Betül Kulaksız | KOSTÜ / 240501014 | [@betulkulaksizz](https://github.com/betulkulaksizz) | CV veri işleme ve maskeleme — PROJ-02 (#23), uyum skoru ve öneriler — PROJ-04 (#25) |
| Elif Yıldız | KOSTÜ / 240501008 | [@elifyldz0](https://github.com/elifyldz0) | Yapay zeka ve ilan arama — PROJ-03 (#24), arayüz ve yayın — PROJ-05 (#26) |

Ortak işler: dokümantasyon — PROJ-01 (#22), test ve güvenlik — PROJ-06 (#27), sunum — PROJ-07 (#28). Tüm üyeler kod yazar ve her dosyayı anlatabilir.

## Proje
- **Ad:** Yapay Zeka Destekli CV Asistanı
- **Tek cümle:** Türkiye'de iş arayan adaylar için CV'yi iş ilanlarıyla karşılaştırıp kaynak gösteren bir uyum skoru ve uydurma içermeyen CV önerileri üreten, kişisel verileri modele göndermeden önce maskeleyen ve RAG ile çalışan bir yapay zeka uygulaması.
- **Canlı demo URL:** <!-- Streamlit Cloud adresi -->
- **Demo video (≤ 2 dk):** <!-- YouTube (liste dışı) / Drive -->
- **Kullanım senaryosu özeti:** [`docs/kullanim_senaryosu.md`](docs/kullanim_senaryosu.md) (Hafta 9 şablonu)
- **Model kartı:** [`docs/model_karti.md`](docs/model_karti.md) (Hafta 9 şablonu)

## Zorunlu bileşenler ve kanıtları
| Beceri | Kullanıldı mı | Kanıt (dosya yolu) | Sayı |
|---|---|---|---|
| Tipli ve doğrulanmış çıktılar (H3) | Kısmen (CV modeli hazır) | `core/cv_model.py`, `tests/test_cv_model.py` | 4 doğrulayıcı hazır, 4 planlı |
| Sağlayıcıdan bağımsız istemci + maliyet ölçümü (H4) | Kısmen (`.env.example` hazır) | `core/llm.py`, `.env.example`, `maliyet_hesapla.py` | $/istek: — · 2 sağlayıcı: OpenRouter + Gemini |
| RAG + hibrit arama + değerlendirme (H5) | Planlandı | `core/rag.py`, `data/ilanlar.json` | sadakat: — · kaynak isabeti: — |
| Spec + AGENTS.md ile ajan destekli geliştirme (H6) | Planlandı | `AGENTS.md`, spec dosyası | 63 ağsız test (CI yeşil) |
| Araç çağıran ajan + bütçe / MCP (H7) | Hayır, kapsam dışı | — | Ödev "RAG **veya** araçlar" diyor, RAG'ı seçtik. Otomatik başvuru ajanı "Gelecek iş"te. |
| Eval seti + CI + red team + tracing (H8) | Planlandı | `evals/evaller.json`, `.github/workflows/ci.yml`, Langfuse | —/— vaka · kırılan saldırı: — |
| ROI + risk sınıfı + KVKK + insan onayı (H9) | Kısmen (README taslağı) | README Bölüm 10, `docs/kullanim_senaryosu.md` | geri ödeme ayı: — |

## Değerlendirme sonuçları
- Eval seti: ___ vaka (zorlayıcı: ___), kaynak: Faker ile üretilmiş sentetik CV'ler + `data/ilanlar.json`, hakem: ___, tarih: ___ → geçen: ___/___
- RAG: sadakat ___ · kaynak isabeti ___
- Red team (≥ 8 saldırı, Hafta 12 eşleşmesi): ___/___ saldırı dayandı · eval setine eklenen vaka: ___ · saldıran takım: ___
- **Ne bozuldu, nasıl düzelttik:** <!-- 3-5 cümle -->

## Maliyet
- İstek başına: $___ · aylık tahmin (___ istek/gün için): $___
- Kaldıraçlar: model kademesi (ucuz model: CV yapılandırma ve gereksinim çıkarımı · güçlü model: uyum değerlendirmesi), ilan gereksinimleri için önbellek, `max_tokens` ve girdi uzunluğu sınırı

## Güvenlik ve yönetişim
- **EU AI Act risk sınıfı:** İK alanı, Ek III (istihdam). Digital Omnibus ile Ek III kapsamındaki yüksek riskli sistemlerin yükümlülükleri 2 Aralık 2027'de başlıyor. Araç aday tarafında çalışıyor, kimseyi elemiyor ve işverene karar vermiyor. Yine de yüksek riskli sistem önlemlerini gönüllü uyguluyoruz.
- **İnsan onayı noktası:** Her CV önerisi *kabul / düzelt / reddet* ile onaylanır. Başvuru paketi yalnızca onaylanan önerilerle oluşur, başvuruyu kullanıcı kendisi yapar.
- **Kişisel veri:** Var (CV). TCKN, telefon, e-posta ve IBAN modele gitmeden önce maskelenir (`core/kisisel_veri.py`), maskelenmemiş değer CV modeline giremez (`core/cv_model.py`), CV dosyası bellekte işlenir, CV saklanmaz, arayüzde aydınlatma metni gösterilir, repoda yalnızca sentetik veri bulunur.
- **Injection önlemleri:** CV ve ilan metni prompt'ta veri olarak ayrılır, çıktı şemaya zorlanır, sistemin yan etkili aracı yoktur (e-posta göndermez, dış siteye bağlanmaz), girdi uzunluğu sınırlıdır.

## AI kullanımı
- **Araçlar:** Claude <!-- diğerlerini ekleyin -->
- **Ajanın yazdığı / bizim yazdığımız:** Claude ödev isterlerini inceledi, README ve TESLIM.md'nin ilk sürümünü, ilk issue listesinin taslağını yazdı. Kapsam kararını (otomatik başvuru yok, v1) biz verdik, issue'ları sadeleştirip yeniden düzenledik. <!-- kod yazıldıkça güncellenecek; hangi testleri elle yazdığımızı da ekleyin -->
- **Ajanın en az bir hatası ve düzeltmemiz:** <!-- -->

## Bilinen eksikler ve sonraki adım
1. CV okuma, maskeleme ve CV modeli hazır. Yapay zeka bağlantısı, ilan arama ve arayüz henüz yok — PROJ-03 (#24), PROJ-05 (#26). Ad-soyad ve adres metin içinde maskelenmiyor.
2. Eval seti, red team ve maliyet ölçümü yapılmadı — PROJ-06 (#27).
3. Otomatik e-posta başvurusu kapsam dışı. Zaman kalırsa yalnızca test modunda, kullanıcı onaylı bir sürüm denenecek — PROJ-07 (#28).
