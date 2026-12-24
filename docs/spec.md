# BEAI - Teknik Gereksinim Belgesi

## 1. Proje Tanımı

Proje adı: Yapay Zeka Destekli CV ve İş İlanı Eşleştirme Sistemi

Amaç: Kullanıcıların CV bilgilerini iş ilanı gereksinimleriyle
karşılaştırarak açıklanabilir uyum değerlendirmesi ve
kanıta dayalı CV iyileştirme önerileri sunmak.

Hedef kullanıcılar: İş ve staj başvurusu yapmak isteyen adaylar.

Sistem bir karar destek aracıdır. İşe alım kararı vermez
ve kullanıcı adına otomatik başvuru yapmaz.

## 2. Proje Kapsamı

- PDF ve DOCX formatında CV yükleme
- CV metninin çıkarılması
- Kişisel verilerin korunması
- Yapılandırılmış CV bilgilerinin oluşturulması
- Yapay zeka destekli CV analizi
- Türkçe iş ilanlarında RAG tabanlı arama
- Manuel iş ilanı girişi
- CV ve ilan uyum değerlendirmesi
- Kanıta dayalı CV iyileştirme önerileri
- Kullanıcı onayına dayalı başvuru paketi
- Web tabanlı kullanıcı arayüzü
- Test, değerlendirme ve maliyet analizi

## 3. Teknik Mimari

### 3.1 Kullanıcı Arayüzü

- Teknoloji: Streamlit
- Giriş noktası: app/main.py
- CV yükleme, ilan arama ve sonuç gösterimi
- Kullanıcı onayı ve hata yönetimi

### 3.2 CV İşleme Katmanı

Mevcut modüller:

- core/cv_metin.py: PDF ve DOCX metin çıkarımı
- core/kisisel_veri.py: Kişisel veri maskeleme
- core/cv_model.py: Yapılandırılmış CV veri modeli

Kişisel veri güvenliği harici model çağrısından
önce sağlanmalıdır.

### 3.3 Yapay Zeka Katmanı

PROJ-03 kapsamında uygulanan modüller: core/llm.py, core/cv_analiz.py. Çevrimdışı mock testlerine ek olarak OpenRouter (`openrouter/free`) ve Gemini (`gemini-flash-lite-latest`, `gemini-embedding-001`) ile tek seferlik canlı API testleri yapıldı: CV çıkarımı, sentetik (ILN-001) ve manuel (MAN-b36b0524224d) ilan gereksinimi çıkarımı, embedding ve hibrit arama başarılı. Bu testler canlı uygulama demosu değildir. CV çıkarımı PROJ-05'te arayüze bağlandı; tüm akış 23.12.2026'da canlı sitede `gemini-3.5-flash-lite` ile bir kez uçtan uca, 5 kurgu CV ile de uyum puanına kadar denendi. Bu modeller dinamik olduğundan sonuçlar tekrarlanabilir değildir; eval için sabit sürümlü model seçilmelidir.

Özellikler:

- Sağlayıcıdan bağımsız LLM istemcisi
- OpenRouter ve Gemini desteği
- Ortam değişkenleriyle model yapılandırması
- Pydantic ile yapılandırılmış çıktı doğrulaması
- Güvenli hata ve zaman aşımı yönetimi: `<ONEK>_TIMEOUT` (varsayılan 60 sn) tek ağ adımını, `<ONEK>_TOTAL_TIMEOUT` (varsayılan 120 sn) SDK ve Instructor tekrarları dahil bütün işlemi sınırlar; süre dolunca istek iptal edilir. `<ONEK>`: `LLM` veya `EMBEDDING`. Bunlar modül varsayılanlarıdır; arayüzde (`app/oturum.py`) LLM işleminin toplam süresi en fazla ve varsayılan 240 sn, yedek sağlayıcınınki 60 sn'dir. Ortam değişkenleri bu sınırları düşürebilir, yükseltemez.
- Instructor katı doğrulaması korunur; yalnızca CV tarih alanları `YYYY-AA-GG` metnini kabul eder.

### 3.4 RAG Katmanı

PROJ-03 kapsamında uygulanan modül: core/rag.py, veri: data/ilanlar.json (32 sentetik ilan). Kullanıcının yapıştırdığı manuel ilanlar `manuel_ilan_olustur` ile `MAN-<12 hex>` kimliğiyle oluşturulur; iletişim bilgileri maskelenir, metin en fazla 20.000 karakterdir ve sentetik ilanlarla aynı kanıt, olumsuzluk ve korunan özellik filtrelerinden geçer.

Özellikler:

- Türkçe iş ilanı veri kümesi
- Embedding modeli
- Qdrant vektör veri tabanı
- Anlamsal arama ve uygun hibrit arama yöntemi
- İlgili ilanların kaynak bilgileriyle getirilmesi
- İlan gereksinimlerinin yapılandırılması

Uygulanan yöntem: yerel seyrek vektör (Türkçe küçük harf,
ilk 5 karakter kök kırpma, Qdrant IDF) ile isteğe bağlı
`gemini-embedding-001` dense vektörünün RRF ile birleştirilmesi.
Embedding yoksa veya hata verirse arama seyrek moda düşer.
Arayüzde yalnızca yerel seyrek arama kullanılır ve ilan indeksi
`st.cache_resource` ile önbellekte tutulur (PROJ-05).
Embedding modeli ve arama parametreleri henüz eval ile
karşılaştırılmadı; PROJ-06 kapsamında planlanan bu ölçüm yapılmadı.

### 3.5 Uyum ve Öneri Katmanı

PROJ-04 kapsamında uygulanan modüller: core/uyum_skoru.py, core/cv_oneri.py, core/basvuru_paketi.py. Modüller arayüze `app/akis.py` üzerinden bağlıdır; arayüzde öneriler yalnızca kurallarla üretilir (model çağrısı yok).

Özellikler:

- CV ve ilan gereksinimlerinin karşılaştırılması
- 0-100 aralığında uyum skoru
- Skorun kanıta dayalı açıklaması
- Güçlü yönlerin ve eksik becerilerin belirlenmesi
- Mevcut CV bilgilerine dayalı öneriler
- Kullanıcı onayına dayalı başvuru paketi

Skor LLM ile değil, kurallarla hesaplanır. Temel ağırlıklar:

| Kategori | Ağırlık |
|---|---|
| Zorunlu beceriler | 50 |
| Deneyim | 20 |
| Tercih edilen beceriler | 15 |
| Eğitim | 10 |
| Dil | 5 |

- İlanda bulunmayan kategoriler çıkarılır, kalan ağırlıklar 100'e tamamlanır.
- Belirsiz gereksinim puan almaz. Geçerli gereksinim veya doğrulanmış CV bilgisi yoksa skor üretilmez.
- Şartın türü (beceri, deneyim, eğitim, dil) modelin seçtiği listeden değil, ilandaki ifadeden belirlenir; aynı şart bir kez puanlanır.
- Hesaplanan her skor, yalnızca çıkarılan ve doğrulanan gereksinimlere dayandığını ve modelin bazı şartları atlamış olabileceğini bildiren bir uyarı taşır. Skor uyarıları başvuru paketinde korunur ve onaylanan özete dahildir.
- Model yalnızca karşılanan gereksinimlerin CV ifadesini düzenleyebilir. Her ifade tek bir CV alıntısına dayanmalıdır; dayanmayanlar, güvensiz olanlar ve tekrarlar nedeniyle birlikte reddedilir.
- Başvuru paketi yalnızca kabul edilen içerikten oluşur ve gösterilen taslağın SHA-256 özetine bağlı açık onay ister. Paket başvuru göndermez.

**Uyum eşiği (70) geçicidir.** İnsan etiketleriyle kalibre edilmemiştir; uygunluk veya işe kabul ölçütü değildir. Eşik altında aday elenmez, yalnızca ek onay istenir. Ağırlıklar ve eşik PROJ-06'da değerlendirilecektir.

Devredilen sorumluluklar:

- PROJ-05: modüllerin arayüze bağlanması; maskeli CV, öneri ve paket onay ekranları; kararların sunucu oturumunda tutulması; kullanıcı beyanlarının kanıtlı metinlerden ayrı gösterilmesi; skor uyarılarının ve çıkarılan ilan gereksinimlerinin kullanıcıya gösterilmesi.
- PROJ-06: eşik ve ağırlık kalibrasyonu; gereksinim çıkarımının eksiksizliği ve öneri kalitesi ölçümü; sabit sürümlü modelle eval, red team, gecikme ve maliyet ölçümü.

## 4. Sistem Veri Akışı

1. Kullanıcı CV dosyasını yükler.
2. PDF veya DOCX dosyasından metin çıkarılır.
3. Kişisel veriler yerel ortamda işlenir.
4. Harici model çağrısı öncesinde güvenlik kontrolü yapılır.
5. CV bilgileri yapılandırılır ve doğrulanır.
6. RAG ile ilgili ilanlar bulunur veya manuel ilan alınır.
7. İş ilanı gereksinimleri çıkarılır (arayüzde örnek ilanlar için hazır veriden okunur; manuel ilanlarda henüz yapılmaz).
8. CV ve ilan gereksinimleri karşılaştırılır.
9. Uyum skoru ve gerekçeler oluşturulur.
10. Uygun CV iyileştirme önerileri sunulur.
11. Kullanıcı önerileri kabul eder, düzenler veya reddeder (düzenleme arayüzde henüz yok).
12. Onaylanan içerik başvuru paketi olarak sunulur.

## 5. Fonksiyonel Gereksinimler

| ID | Gereksinim | İlgili görev |
|---|---|---|
| FR-01 | PDF ve DOCX dosyalarını işleme | PROJ-02 |
| FR-02 | Kişisel verileri maskeleme | PROJ-02 |
| FR-03 | Yapılandırılmış CV veri modeli | PROJ-02 |
| FR-04 | İki LLM sağlayıcısını destekleme | PROJ-03 |
| FR-05 | CV bilgilerini yapay zeka ile çıkarma | PROJ-03 |
| FR-06 | RAG tabanlı iş ilanı arama | PROJ-03 |
| FR-07 | Kaynak atıfları üretme | PROJ-03 |
| FR-08 | İlan gereksinimlerini çıkarma | PROJ-03 |
| FR-09 | Uyum skoru hesaplama | PROJ-04 |
| FR-10 | Kanıta dayalı öneriler üretme | PROJ-04 |
| FR-11 | Başvuru paketi oluşturma | PROJ-04 |
| FR-12 | Web arayüzü sağlama | PROJ-05 |
| FR-13 | Kullanıcı onayı alma | PROJ-05 |
| FR-14 | Uygulamayı bulutta yayınlama | PROJ-05 |

## 6. Fonksiyonel Olmayan Gereksinimler

### NFR-01: Güvenlik

PROJ-02 kapsamında uygulanan dosya işleme sınırları:

- Maksimum dosya boyutu: 10 MiB.
- Maksimum PDF sayfa sayısı: 20.
- Maksimum DOCX açılmış içerik boyutu: 50 MiB.
- Maksimum çıkarılan metin uzunluğu: 100.000 karakter.
- Güvenli model doğrulamasında bilinmeyen alan adları gizlenir.
- Kişisel veriler desen ve ad listesiyle maskelenir: TCKN, telefon, e-posta, IBAN (TR dahil 89 ülke), ad-soyad, doğum tarihi ve yeri, adres, pasaport, LinkedIn, GitHub ve yalnızca CV'de etiketli özel bilgiler. Kapsam ve sınırlar README §11'dedir.
- Bu önlemler tam anonimleştirme veya kötü amaçlı dosyalara
  karşı eksiksiz koruma garantisi vermez.


- API anahtarları kaynak kodda bulunmamalıdır.
- Hata mesajları hassas veri içermemelidir.
- CV ve ilan içerikleri güvenilmeyen veri olarak ele alınmalıdır.
- Prompt injection saldırılarına karşı kontroller uygulanmalıdır.

### NFR-02: Gizlilik

- Ham CV verileri kalıcı olarak saklanmamalıdır.
- Ham CV metni loglara aktarılmamalıdır.
- Gerçek kişisel veriler GitHub deposuna yüklenmemelidir.
- Maskeleme sınırları açıkça belgelenmelidir.
- Harici model çağrısı öncesinde veri güvenliği sağlanmalıdır.

### NFR-03: Doğruluk

- CV'de bulunmayan bilgi üretilmemelidir.
- Öneriler mevcut CV ve ilan bilgilerine dayanmalıdır.
- Yapılandırılmış model çıktıları doğrulanmalıdır.
- Yetersiz kanıt durumunda belirsizlik belirtilmelidir.

### NFR-04: Adalet ve İnsan Denetimi

- Korunan kişisel özellikler uyum skoruna dahil edilmemelidir.
- Kullanıcı önerileri inceleyebilmeli ve değiştirebilmelidir.
- Nihai karar kullanıcıya ait olmalıdır.
- Otomatik başvuru yapılmamalıdır.

### NFR-05: Performans ve Maliyet

- Model yanıt süreleri ölçülmelidir.
- Token kullanımı takip edilmelidir.
- İstek başına maliyet hesaplanmalıdır.
- 1000 kullanıcı/ay maliyet tahmini hazırlanmalıdır.

### NFR-06: Sürdürülebilirlik

- Kod modüler ve test edilebilir olmalıdır.
- Python 3.12 hedef geliştirme ortamıdır.
- Bağımlılıklar requirements.txt ile yönetilmelidir.
- GitHub Actions üzerinden otomatik test çalıştırılmalıdır.
- Geliştirme kuralları AGENTS.md ile tanımlanmalıdır.

## 7. Test ve Değerlendirme Hedefleri

- En az 3 çıktı doğrulama mekanizması
- En az 2 LLM sağlayıcısının test edilmesi
- En az 8 çevrimdışı birim testi
- En az 30 değerlendirme vakası hedefi
- En az 5 zorlayıcı değerlendirme vakası
- En az 8 red-team güvenlik senaryosu
- En az 5 uçtan uca kullanım senaryosu
- İnsan etiketleriyle hakem model kalibrasyonu
- Kaynak doğruluğu ve öneri doğruluğu ölçümleri
- Token, maliyet ve performans ölçümleri
- Tarihli ve doğrulanabilir değerlendirme sonuçları

Karşılanmayan veya kısmen karşılanan hedefler (24.12.2026):

- Uçtan uca senaryo: tüm akış canlı sitede 1 CV ile, uyum puanına kadar 5 CV ile denendi.
- Hakem model kullanılmadı, kalibrasyonu yapılmadı; eval etiketle birebir karşılaştırır.
- Kaynak doğruluğu (RAG) ve öneri doğruluğu ölçülmedi.
- 70 puanlık uyum eşiği ve ağırlıklar kalibre edilmedi.

Değerlendirme verileri kişisel veri içermemelidir.
Gerçek anonimleştirilmiş ve sentetik veri kullanımı,
ders gereksinimleri doğrultusunda netleştirilecektir.

## 8. Teknoloji Yığını

| Bileşen | Teknoloji |
|---|---|
| Programlama dili | Python 3.12 |
| Kullanıcı arayüzü | Streamlit |
| PDF işleme | pypdf |
| DOCX işleme | python-docx |
| Veri doğrulama | Pydantic |
| LLM istemcisi | OpenAI SDK / Instructor |
| LLM sağlayıcıları | OpenRouter / Gemini |
| Vektör veri tabanı | Qdrant |
| Ortam değişkenleri | python-dotenv |
| Test | pytest |
| Sentetik test verisi | Faker |
| CI | GitHub Actions |
| Yayın ortamı | Streamlit Community Cloud (yayında) |

## 9. Görev Dağılımı

| Görev | Kapsam | Sorumlu |
|---|---|---|
| PROJ-01 (#22) | Proje yapısı ve dokümantasyon | Ortak |
| PROJ-02 (#23) | CV işleme ve kişisel veri koruma | Betül |
| PROJ-03 (#24) | Yapay zeka ve RAG | Elif |
| PROJ-04 (#25) | Uyum skoru ve CV önerileri | Betül |
| PROJ-05 (#26) | Arayüz ve sistem yayını | Elif |
| PROJ-06 (#27) | Test, güvenlik, performans ve maliyet | Ortak |
| PROJ-07 (#28) | Son dokümantasyon, teslim ve sunum | Ortak |

## 10. Proje Sınırları

- Sistem işe kabul garantisi vermez.
- Uyum skoru bir karar destek göstergesidir.
- Sistem kullanıcı adına başvuru yapmaz.
- CV'de bulunmayan deneyimler üretilmez.
- Model çıktıları hatalı olabilir.
- Modelin ilandan hiç çıkarmadığı gereksinim skora girmez; skor bu durumda olduğundan yüksek veya düşük çıkabilir.
- Kanıt doğrulaması uydurma içeriği sınırlar; ifadenin anlamlı veya dil bilgisi açısından doğru olmasını garanti etmez.
- İlan arama sonuçları mevcut veri kümesiyle sınırlıdır.
- Kişisel veri maskeleme tek başına tam anonimlik garantisi vermez.

## 11. Kabul Kriterleri

Projenin tamamlanması için:

- Fonksiyonel gereksinimler karşılanmalıdır.
- Güvenlik ve gizlilik kontrolleri doğrulanmalıdır.
- Birim ve entegrasyon testleri başarılı olmalıdır.
- Değerlendirme sonuçları belgelenmelidir.
- Canlı uygulama erişilebilir olmalıdır.
- README.md ve TESLIM.md güncel olmalıdır.
- Kullanım senaryosu ve model kartı tamamlanmalıdır.
- Dersin teslim ve sunum gereksinimleri karşılanmalıdır.

## 12. Belge Durumu

Bu belge PROJ-01 kapsamında hazırlanmış, PROJ-04
sonrasında (06.12.2026) ve PROJ-05 sırasında (21.12.2026) güncellenmiştir. 24.12.2026'da
test ve yayın durumları güncellendi; başlangıç hedefleri değiştirilmedi.

Planlanan özellikler tamamlanmış işlevler olarak
değerlendirilmemelidir. Teknik kararlar ilgili
görevler tamamlandıkça güncellenecektir.
