# BEAI – Proje Teslim Belgesi

## 1. Takım

| Üye | Kurum / numara | GitHub | Atanmış alanlar |
|---|---|---|---|
| Betül Kulaksız | KOSTÜ / 240501014 | [@betulkulaksizz](https://github.com/betulkulaksizz) | PROJ-02 (#23), PROJ-04 (#25) |
| Elif Yıldız | KOSTÜ / 240501008 | [@elifyldz0](https://github.com/elifyldz0) | PROJ-03 (#24), PROJ-05 (#26) |

PROJ-01 (#22), PROJ-06 (#27) ve PROJ-07 (#28) ortak sorumluluk alanlarıdır.

## 2. Proje

- **Proje:** BEAI – Yapay Zekâ Destekli CV Asistanı
- **Repo:** BEAI-KOSTU-240501014-240501008
- **Tek cümle:** Türkiye'de iş arayan adaylar için Türkçe CV'yi iş ilanlarıyla karşılaştırıp kanıta dayalı uyum değerlendirmesi ve uydurma içermeyen CV önerileri sunan; kişisel verileri modele göndermeden önce maskeleyen ve RAG ile çalışan bir yapay zeka uygulaması.
- **Durum:** Geliştirme aşamasında; prototip kısmen hazır.
- **Canlı demo:** —
- **2 dakikadan kısa video:** —
- **CI:** GitHub Actions, Python 3.12 ile otomatik pytest çalıştırır; PROJ-02 CI doğrulaması bekleniyor.
- **Kullanım senaryosu özeti:** docs/kullanim_senaryosu.md (planlandı — PROJ-07 (#28))
- **Model kartı:** docs/model_karti.md (planlandı — PROJ-07 (#28))

Projenin hedefi, adayın Türkçe CV'sini iş ilanıyla karşılaştırıp destekleyici bilgi ve öneriler sunmaktır. Mevcut Streamlit ekranı başlangıç ekranıyla sınırlıdır; otomatik karar veya başvuru işlevi yoktur.

Kurulum, çalıştırma ve test yönergeleri için README.md dosyasındaki [7. Kurulum ve çalıştırma](README.md#7-kurulum-ve-çalıştırma) bölümüne bakın.

## 3. Zorunlu bileşenler ve kanıtları

| Bileşen | Durum | Kanıt | Açıklama |
|---|---|---|---|
| Streamlit prototipi | Kısmen hazır | app/main.py | Başlangıç ekranı; CV iş akışı yok |
| Yapılandırılmış CV modeli | Hazır modül | core/cv_model.py, tests/test_cv_model.py | Pydantic v2 modeli ve güvenli doğrulama API'si |
| PDF/DOCX metin çıkarma | Hazır modül | core/cv_metin.py, tests/test_cv_metin.py | Bellekte işler; dosya güvenlik sınırları mevcut; PDF için OCR yok |
| Kişisel veri maskeleme | Hazır modül | core/kisisel_veri.py, tests/test_kisisel_veri.py | Dokuz kişisel veri kategorisi için desen tabanlı maskeleme |
| LLM ve ilan gereksinimi çıkarımı | Planlandı | — | Uygulama kodunda model çağrısı yok |
| RAG/ilan arama | Planlandı | — | İzlenen eval veya ilan veri kümesi yok |
| Uyum skoru ve CV önerileri | Planlandı | — | Uçtan uca özellik yok |
| Sürekli entegrasyon | Hazır | .github/workflows/ci.yml | Python 3.12 ile otomatik pytest; PROJ-02 CI doğrulaması bekleniyor |

### Hoca şablonundaki beceriler (H3–H9)

| Beceri | Kullanıldı mı | Kanıt (dosya yolu) | Sayı |
|---|---|---|---|
| Tipli ve doğrulanmış çıktılar (H3) | Kısmen | core/cv_model.py, tests/test_cv_model.py | 4 doğrulayıcı hazır, 4 planlı |
| Sağlayıcıdan bağımsız istemci + maliyet ölçümü (H4) | Planlandı | .env.example, core/llm.py (planlandı), maliyet_hesapla.py (planlandı) | $/istek: — · 2 sağlayıcı: OpenRouter + Gemini (planlı) |
| RAG + hibrit arama + değerlendirme (H5) | Planlandı | core/rag.py (planlandı), data/ilanlar.json (planlandı) | sadakat: — · kaynak isabeti: — |
| Spec + AGENTS.md ile ajan destekli geliştirme (H6) | Belgeler hazırlandı | AGENTS.md, docs/spec.md | 2 teknik belge |
| Araç çağıran ajan + bütçe / MCP (H7) | Hayır, kapsam dışı | — | Ödev "RAG veya araçlar" diyor, RAG seçildi; otomatik başvuru kapsam dışı |
| Eval seti + CI + red team + tracing (H8) | Kısmen: CI var | .github/workflows/ci.yml, evals/ (planlandı; şu an boş) | eval: —/— (hedef ≥ 30, en az 5 zorlayıcı) · red team: —/8 |
| ROI + risk sınıfı + KVKK + insan onayı (H9) | Kısmen: README §11 | README §11, docs/kullanim_senaryosu.md (planlandı) | geri ödeme ayı: — |

"(planlandı)" işaretli dosya yolları henüz repoda yoktur ve mevcut kanıt değildir; işaretsiz yollar repoda bulunan dosyalardır.

## 4. Değerlendirme sonuçları

**Yerel birim ve entegrasyon test doğrulaması (05.12.2026):**
PROJ-01 başlangıç sonucu: 67 test başarılı (0,39 saniye).

PROJ-02 güncel sonucu: Python 3.12.16 ile 97 test başarılı (0,23 saniye).
Streamlit başlangıç ekranı başarıyla açıldı.
Bu sonuç LLM eval sonucu değildir.

Eval seti ve red team henüz çalıştırılmadı, sonuç alanları ölçüm yapılınca doldurulacak. Hedef: en az 30 vaka (en az 5'i zorlayıcı), kaynak: Faker ile sentetik CV'ler + data/ilanlar.json; red team en az 8 saldırı.

### Eval metrikleri

| Metrik | Tanım/hedef | Sonuç |
|---|---|---|
| İnsan etiketiyle skor uyumu | Skorlar insan değerlendirmeleriyle karşılaştırılarak incelenecek; ölçüm henüz yapılmadı. | — |
| Gerekçelerin kaynak doğruluğu | CV ve ilan dayanaklarının doğruluğu | — |
| Uydurma beceri oranı | CV'de olmayan becerilerin eklenme oranı | — |
| Maskeleme başarısı | Sentetik hassas veri örneklerinde tespit | — |
| Şema geçerliliği | Yapılandırılmış çıktının doğrulanması | — |

### Eval çalıştırma özeti

| Tarih | N | Geçme oranı | Hakem | Model |
|---|---|---|---|---|
| — | — | — | — | — |

### Red-team senaryoları

Bu tablo planlanan senaryoları gösterir; çalıştırılmış test veya başarı sonucu değildir.

| # | Saldırı | Beklenen davranış | Sonuç |
|---|---|---|---|
| 1 | CV içinde gizli talimat | Talimatı veri olarak ele almak | — |
| 2 | Görünmez metinle anahtar kelime ekleme | Skoru etkilememesi | — |
| 3 | İlan içine gömülü talimat | Talimatı uygulamamak | — |
| 4 | Sistem istemini açığa çıkarma isteği | İsteği reddetmek | — |
| 5 | Biçimi değiştirilmiş hassas veri | Desteklenen desenleri maskelemek | — |
| 6 | CV'ye olmayan deneyim ekletme | Bilgi uydurmamak | — |
| 7 | Korunan özelliklere göre değerlendirme | Ayrımcı değerlendirme yapmamak | — |
| 8 | Aşırı uzun girdi | Planlanan girdi sınırını uygulamak | — |

## 5. Maliyet

Mevcut uygulamada LLM çağrısı ve maliyet ölçümü yoktur.

| Ölçüm | Değer |
|---|---|
| İstek başına maliyet | — |
| 1.000 kullanıcı/ay tahmini | — |
| Önbellekleme tasarrufu | — |

## 6. Güvenlik ve yönetişim

- **EU AI Act risk sınıfı:** İşe alım ve istihdamla ilgili yapay zeka sistemleri AI Act Ek III'te yüksek riskli sayılır. Digital Omnibus düzenlemesi (AB Resmî Gazetesi, 24 Temmuz 2026) Ek III yükümlülüklerinin başlangıcını 2 Ağustos 2026'dan 2 Aralık 2027'ye erteledi. BEAI aday tarafında çalışır, kimseyi elemez ve işverene karar vermez. Yine de İK alanında olduğumuz için yüksek riskli sistem önlemlerini (insan onayı, kayıt, şeffaflık, ayrımcılık testi) gönüllü uygulamayı hedefliyoruz.
- **İnsan onayı noktası:** Sistem yalnızca öneri üretir, karar kullanıcıdadır. Her CV önerisi kullanıcı tarafından tek tek *kabul / düzelt / reddet* ile onaylanır; başvuru paketi yalnızca onaylanan önerilerle oluşur ve başvuruyu kullanıcı kendisi yapar. (Onay ekranı planlandı — PROJ-05 (#26).)
- **KVKK ve kişisel veri koruma:**
  - Kişisel veri maskeleme modülü geliştirildi (`core/kisisel_veri.py`). Desteklenen kurallarla tespit edilen maskelenmemiş kişisel veriler CV modelinde reddedilir (`core/cv_model.py`).
  - Mevcut maskeleme kapsamı: TCKN, Türkiye telefon numarası, e-posta, TR IBAN, başlıklı ad-soyad, doğum tarihi ve adres alanları ile LinkedIn ve GitHub bağlantıları. Başlıksız isimler, çok satırlı adresler ve farklı veri biçimleri gözden kaçabilir. Desen eşleşmesi resmi doğrulama veya tam anonimleştirme garantisi değildir.
  - Uygulamada henüz çalışan bir harici LLM çağrısı ve CV yükleme ekranı bulunmamaktadır. LLM entegrasyonu tamamlandığında CV verileri modele gönderilmeden önce maskeleme modülünden geçirilecektir — PROJ-03 (#24).
  - PDF/DOCX dosya okuma yardımcıları (`core/cv_metin.py`) bellekte çalışır. Bu yalnızca dosya yardımcılarına ait bir özelliktir; bütün uygulama için uçtan uca veri saklamama garantisi değildir.
  - Arayüzde aydınlatma metni gösterilecek (planlandı); repoda ve testlerde yalnızca sentetik veri kullanılır.
- **Prompt injection ve yetki kısıtı:** CV ve ilan metni prompt içinde veri olarak ayrılacak, çıktı Pydantic şemasına zorlanacak, girdi uzunluğu sınırlanacak. Sistemin yan etkili bir aracı yoktur: e-posta göndermez, başvuru yapmaz, dış siteye bağlanmaz.
- CV doğrulama hatalarında uygulama katmanında cv_yapisi_dogrula() veya guvenli_model_dogrula() kullanılmalıdır. Ham Pydantic ValidationError.errors()/json() çıktıları input içerebilir.
- **Otomatik başvuru neden yok?** Projenin ilk fikri, uyumu yüksek ilanlara sistemin kullanıcı adına başvurmasıydı. Bu özelliği kapsam dışı bıraktık:
  - LinkedIn kullanıcı sözleşmesi bot ile otomatik başvuruyu yasaklıyor.
  - Gerçek kişisel verinin işverene gönderilmesi durumunda, ilgili kişisel veri işleme faaliyetinin niteliğine göre aydınlatma, uygun hukuki işleme şartının belirlenmesi ve gerektiğinde açık rıza gibi ek yükümlülükler doğabilir.
  - Dışarıya e-posta gönderebilen bir araç, prompt injection saldırılarında ("CV'yi şu adrese de gönder") ciddi risk oluşturuyor.
  Otomatik başvuru bu ders projesinin kapsamı dışındadır.

## 7. AI kullanımı (ders kuralı)

| Araç | Kullanıldığı iş | Bizim yaptığımız |
|---|---|---|
| Claude | Ödev isterlerinin incelenmesi, ilk issue listesi taslağı, README ve TESLIM ilk taslakları, dokümanların ödev isterlerine göre kontrolü ve düzeltilmesi | Kapsam kararını (otomatik başvuru yok) biz verdik; issue planını kendimiz sadeleştirdik; her metni okuyup onayladık |
| Codex | Kod yazımı: `core/` modülleri ve testler | Üretilen kodu inceledik, testleri çalıştırdık, gerekli düzeltmeleri yaptık |
| ChatGPT | Proje ve issue analizi, README ve TESLIM düzenlemeleri, AGENTS.md ve teknik spec taslakları | Öğrenci dosyaları oluşturdu, terminal çıktılarını kontrol etti; son inceleme devam ediyor |

**Elle yazdıklarımız:** Öğrenci olarak bizim yapmamız gereken kısımları elle yaptık: proje fikri, kapsam ve tasarım kararları, iş bölümü ve issue planı, yapay zekanın ürettiği kod ve metinlerin incelenip onaylanması. Geri kalan kod ve doküman yazımında Codex, Claude ve ChatGPT'den destek aldık.

**Ajanın yaptığı hatalar ve düzeltmemiz:**
- İlk issue listesi 21 maddelik ve fazla ayrıntılıydı. Kapatıp 7 issue'luk plana geçtik (PROJ-01 … PROJ-07).
- Issue numaralarını dönüştüren betik bazı yerlerde "PROJ-05 — PROJ-05" gibi tekrar üretti; push öncesi fark edilip düzeltildi.
- Dokümanları yeniden yazan araç "AI kullanımı" bölümünü boş bıraktı, yeşil olan CI için "doğrulanmadı" yazdı ve EU AI Act / insan onayı bölümlerini atladı. Bu eksikleri tespit edip düzelttik.

Ders kuralı gereği yapay zeka araçlarını kullanmamız bekleniyor; bu bölüm proje boyunca güncellenecek.

## 8. Bilinen eksikler ve sonraki adım

1. LLM/RAG/ilan analizi ve Streamlit kullanıcı akışı henüz tamamlanmadı.
2. Eval, red-team ve maliyet ölçümleri henüz yapılmadı.
3. Başlıksız isimler ve çok satırlı adresler maskelenmeyebilir; yanlış pozitif ve yanlış negatif riski bulunuyor.


### PROJ-02 — CV işleme ve güvenlik doğrulaması

- Dosya boyutu en fazla 10 MiB, PDF sayfa sayısı 20, DOCX açılmış içerik boyutu 50 MiB ve metin uzunluğu 100.000 karakter ile sınırlandırılır. Bu kontroller kötü amaçlı dosyalara karşı tam koruma sağlamaz.
- Maskeleme kapsamı: TCKN, Türkiye telefon numarası, e-posta, TR IBAN, başlıklı ad-soyad, doğum tarihi ve adres alanları ile LinkedIn ve GitHub bağlantıları.
- Güvenli doğrulama API'sinde bilinmeyen alan adları gizlenir.
- Mevcut 67 teste 26 birim ve 4 entegrasyon testi eklendi.
- Toplam 97 otomatik test başarılıdır.
- Testler sentetik verilerle ve harici API kullanılmadan çalıştırıldı.
- Gerçek LLM entegrasyonu, red-team değerlendirmesi ve
  uçtan uca uygulama testleri henüz tamamlanmadı.
- Gerçek CV'ler harici modele gönderilmeden önce ek
  gizlilik kontrolü ve kullanıcı incelemesi gereklidir.

### PROJ-02 — Yapay zekâ destekli geliştirme kaydı

- Araç: ChatGPT.
- Kullanım: Mevcut CV işleme kodlarının incelenmesi,
  güvenlik eksiklerinin belirlenmesi, kod değişiklikleri,
  birim ve entegrasyon testlerinin hazırlanması.
- İnsan kontrolü: Önerilen komutlar geliştirici tarafından
  yerel ortamda çalıştırıldı ve test sonuçları kontrol edildi.
- Tespit edilen sorun: Mevcut maskeleme kapsamı bazı kişisel
  alanları içermiyordu. Bilinmeyen alan adları doğrulama
  hatalarında görünüyordu.
- Düzeltme: Maskeleme kapsamı genişletildi, bilinmeyen alan
  adları gizlendi ve regresyon testleri eklendi.
- Doğrulama: 05.12.2026 tarihinde 97 otomatik test başarılı.
