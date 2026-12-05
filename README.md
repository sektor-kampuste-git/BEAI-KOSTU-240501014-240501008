# BEAI – Yapay Zekâ Destekli CV Asistanı

> BEAI, adayların Türkçe CV'lerini iş ilanlarıyla karşılaştırmasına yardımcı olması hedeflenen bir öğrenci projesidir.
>
> **Canlı demo:** —
> **2 dakikadan kısa tanıtım videosu:** —
> **Prototip durumu:** Kısmen hazır — Streamlit başlangıç ekranı ile CV metin çıkarma, kişisel veri maskeleme ve Pydantic CV modeli modülleri mevcut; uçtan uca kullanıcı akışı henüz yok.
>
> [![CI](https://github.com/sektor-kampuste-git/BEAI-KOSTU-240501014-240501008/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sektor-kampuste-git/BEAI-KOSTU-240501014-240501008/actions/workflows/ci.yml)

## 1. Proje ve prototip durumu

BEAI'nin amacı, adayların iş ilanlarını değerlendirirken CV'lerindeki ilgili deneyim ve becerileri görmelerine destek olmaktır. Yukarıdaki demo ve video bağlantıları henüz paylaşılmadı. Prototip, aşağıdaki Hazır/Kısmen hazır/Planlandı durumlarıyla açıklanan bileşenlerden oluşur; tamamlanmış bir CV analiz ürünü değildir.

Durum tanımları:

- **Hazır:** Kaynak kodu mevcut ve ilgili test dosyaları bulunan modül.
- **Kısmen hazır:** Başlangıç veya bağımsız yardımcı modül mevcut; tam kullanıcı akışına bağlanmamış.
- **Planlandı:** Uygulanmamış hedef.

## 2. Problem ve kullanıcı

İş arayan adaylar, CV'lerindeki deneyim ve becerilerin farklı iş ilanlarıyla ne ölçüde örtüştüğünü görmekte zorlanabilir. BEAI'nin hedef kullanıcısı, başvuru öncesinde CV'sini bir ilanla karşılaştırıp düzenleme konusunda destek arayan adaydır.

Proje işveren adına aday eleme, otomatik karar verme veya otomatik başvuru yapma amacı taşımaz. Bunlar mevcut uygulama özellikleri değildir.

## 3. Çözüm ve örnek kullanıcı akışı

**Planlanan akış:**

1. Aday CV metnini veya desteklenen dosyasını sağlar.
2. Sistem desteklenen kişisel veri desenlerini işler ve CV bilgisini yapılandırır.
3. Aday bir ilan metni sağlar veya ileride ilan derleminde arama yapar.
4. Sistem eşleşmeleri ve eksikleri kanıtlarıyla açıklamayı hedefler.
5. Aday önerileri inceler, düzenler veya reddeder; başvuru kararını kendisi verir.

**Sentetik örnek:** Örnek Aday, “Örnek Veri Analisti İlanı” için CV'sinde Python ve SQL deneyiminin hangi bölümlerde geçtiğini görmek ister. Gelecekteki sistem bu kanıtları ve ilanda bulunup CV'de görünmeyen gereksinimleri gösterebilir. Bu akış henüz uygulamaya bağlanmamıştır; skor veya sonuç örneği verilmemektedir.

## 4. Farklılaştırıcı özellikler ve ölçüm yöntemleri

Aşağıdakiler ürün hedefleridir; mevcut uygulama davranışı veya ölçüm sonucu olarak yorumlanmamalıdır.

| Hedeflenen özellik | Planlanan yaklaşım | Ölçüm yöntemi | Durum |
|---|---|---|---|
| Gerekçeli eşleşme | CV ve ilan içindeki dayanakları ilişkilendirmek | Kaynak doğruluğu değerlendirmesi | Planlandı |
| CV'de olmayan bilgi eklememe | Önerileri CV'de bulunan bilgilere dayandırmak | Uydurma beceri/deneyim oranı | Planlandı |
| Kişisel veri koruması | Desteklenen desenleri işlem öncesi maskelemek | Sentetik vakalarda maskeleme başarısı | Yerel modüller hazır ve entegrasyon testleri başarılı; LLM entegrasyonu bekleniyor |
| Aday kontrolü | Önerileri kullanıcı incelemesine bırakmak | Kabul/düzenle/reddet akışının işlev testi | Planlandı |

Bu ölçümlere ait sonuçlar henüz paylaşılmadı.

## 5. Mimari ve klasör ağacı

### İzlenen mevcut proje ağacı

~~~text
.
├── .env.example
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml
├── AGENTS.md
├── LICENSE
├── README.md
├── TESLIM.md
├── app/
│   └── main.py
├── core/
│   ├── __init__.py
│   ├── cv_metin.py
│   ├── cv_model.py
│   └── kisisel_veri.py
├── docs/
│   ├── .gitkeep
│   └── spec.md
├── evals/
│   └── .gitkeep
├── tests/
│   ├── __init__.py
│   ├── test_cv_entegrasyon.py
│   ├── test_cv_metin.py
│   ├── test_cv_model.py
│   ├── test_iskelet.py
│   └── test_kisisel_veri.py
└── requirements.txt
~~~

Yukarıdaki ağaç proje dosyalarını gösterir.

### Teknik belgeler

- [AGENTS.md](AGENTS.md): Ajan destekli geliştirme, Git, güvenlik ve test kuralları.
- [Teknik gereksinim belgesi](docs/spec.md): Sistem mimarisi, fonksiyonel gereksinimler ve kabul kriterleri.
- [TESLIM.md](TESLIM.md): Ders gereksinimleri, kanıtlar ve değerlendirme sonuçları.

### Hedeflenen mimari akış

~~~mermaid
flowchart TD
    A[Streamlit arayuzu - Planlandi] --> B[PDF veya DOCX yukleme]
    B --> C[Metin cikarma - Hazir modul]
    C --> D[Kisisel veri maskeleme - Hazir modul]
    D --> E[Guvenlik kontrolu - Planlandi]
    E --> F[LLM ile CV analizi - Planlandi]
    F --> G[Pydantic CV modeli - Hazir modul]

    A --> H[Ilan arama veya manuel giris]
    H --> I[Embedding ve Qdrant RAG - Planlandi]
    H --> J[Ilan gereksinimi cikarma - Planlandi]
    I --> J

    K[OpenRouter veya Gemini - Planlandi] -.-> F
    K -.-> J

    G --> L[Uyum skoru ve kaynakli gerekce - Planlandi]
    J --> L
    L --> M[CV onerileri - Planlandi]
    M --> N[Kabul / Duzenle / Reddet - Planlandi]
    N --> O[Onaylanan basvuru paketi - Planlandi]
~~~

Mevcut app/main.py bu modülleri kullanıcı akışında birleştirmez.

## 6. Teknolojiler ve seçim gerekçeleri

| Teknoloji | Mevcut durum | Kullanım gerekçesi |
|---|---|---|
| Python | Hazır | Uygulama ve iş mantığı dili |
| Streamlit | Kısmen hazır | Hızlı prototip arayüzü; mevcut ekran başlangıç mesajıyla sınırlı |
| Pydantic v2 | Hazır | CV alanlarını tipli modellemek ve doğrulamak |
| pypdf | Hazır | PDF içindeki metni çıkarmak; OCR sağlamaz |
| python-docx | Hazır | DOCX metni ve tablolarını okumak |
| pytest | Hazır | Otomatik testleri çalıştırmak |
| GitHub Actions | Hazır yapılandırma | Push ve pull request üzerinde Python 3.12 ile pytest çalıştırmak |

requirements.txt içinde OpenAI, Instructor, python-dotenv, Qdrant istemcisi ve Faker da tanımlıdır. Bunlar henüz kodda kullanılmıyor, aşağıdaki planlanan bileşenler için eklendi. Planlanan teknolojiler:

| Teknoloji | Durum | Kullanım gerekçesi |
|---|---|---|
| openai kütüphanesi (OpenAI uyumlu istemci) | Planlandı — PROJ-03 (#24) | OpenRouter ve Gemini aynı arayüzü sunar; sağlayıcı yalnızca ortam değişkenleriyle değişir |
| OpenRouter (hocanın anahtarı) + Gemini ücretsiz katmanı | Planlandı | Ödev en az iki sağlayıcıda çalışmayı istiyor; ikisi de ücretsiz kullanılabiliyor |
| Pydantic + Instructor | Planlandı | Model çıktısını şemaya zorlamak ve doğrulamak |
| Qdrant (bellek içi) + Türkçe gömme (`gemini-embedding-001` veya `bge-m3`) | Planlandı — PROJ-03 (#24) | Küçük ilan derleminde RAG; gömme seçimi eval'e göre yapılacak |
| Langfuse | Planlandı — PROJ-06 (#27) | Model çağrılarını, token ve süreleri izlemek |
| Streamlit Community Cloud | Planlandı — PROJ-05 (#26) | Ücretsiz yayın; anahtarlar Secrets'ta |

## 7. Kurulum ve çalıştırma

Kurulum adımları Python 3.12 içindir.

Önce projeyi bilgisayarınıza klonlayın:

~~~bash
git clone https://github.com/sektor-kampuste-git/BEAI-KOSTU-240501014-240501008.git
cd BEAI-KOSTU-240501014-240501008
~~~

Repo özel olduğu sürece erişim yetkisi gerekir.
Python 3.12 kurulu olmalıdır. Terminal'i proje kök dizininde açın.

**macOS/Linux:**

~~~bash
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
~~~

**Windows (Komut İstemi):**

~~~bat
py -3.12 --version
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
~~~

`.env.example`, yapılandırma şablonudur. Mevcut prototipi çalıştırmak için API anahtarı gerekmez; LLM bağlantısı eklendiğinde (PROJ-03 (#24)) aşağıdaki değişkenler kullanılacak:

| Değişken | Açıklama | Örnek |
|---|---|---|
| `LLM_BASE_URL` | Sağlayıcının OpenAI uyumlu adresi | OpenRouter: `https://openrouter.ai/api/v1` · Gemini: `https://generativelanguage.googleapis.com/v1beta/openai/` |
| `LLM_API_KEY` | API anahtarı, **asla commit edilmez** | — |
| `LLM_MODEL` | Model adı (OpenRouter'da `sağlayıcı/model` biçiminde) | — |

Sağlayıcı değiştirmek için kodu değil yalnızca `.env` dosyasını değiştirmek yeterli olacak. `.env` `.gitignore` içindedir; Streamlit Cloud'da anahtarlar Secrets kısmına yazılır.

Uygulama başlangıç ekranını açmak için:

~~~bash
streamlit run app/main.py
~~~

Bu komut mevcut Streamlit başlığını ve geliştirme aşaması mesajını gösterir; CV yükleme veya ilan analizi başlatmaz. Uygulamayı durdurmak için Terminal'de Ctrl+C kullanın.

Tüm proje testlerini çalıştırmak için sanal ortam etkinken:

~~~bash
python -m pytest -q
~~~

Son yerel çalıştırma (05.12.2026): Python 3.12.16 ile 97 testin tamamı 0,23 saniyede geçti. PROJ-02 için GitHub Actions doğrulaması bekleniyor.

## 8. Ders gereksinimleri ve kanıtları

| Gereksinim | Durum | Kod veya kanıt | Açıklama |
|---|---|---|---|
| Streamlit prototipi | Kısmen hazır | app/main.py | Başlangıç ekranı mevcut; CV akışı yok |
| Tipli CV modeli | Hazır | core/cv_model.py, tests/test_cv_model.py | CV model alanları ve güvenli doğrulama API'si |
| PDF/DOCX metin çıkarma | Hazır modül | core/cv_metin.py, tests/test_cv_metin.py | Bellekte okur; dosya güvenlik sınırları mevcut; PDF için OCR yok |
| Kişisel veri desenlerini maskeleme | Hazır modül | core/kisisel_veri.py, tests/test_kisisel_veri.py | Dokuz kişisel veri kategorisi için desen tabanlı maskeleme |
| RAG ve ilan arama | Planlandı | — | İzlenen kaynaklarda uygulama veya veri kümesi yok |
| LLM ile analiz ve CV önerileri | Planlandı | — | Mevcut uygulamada model çağrısı yok |
| CI testi | Hazır | .github/workflows/ci.yml | Python 3.12 ile otomatik pytest; PROJ-02 CI doğrulaması bekleniyor |

### Ödevdeki 8 zorunlu bileşen

| # | Zorunlu bileşen (PROJE_ODEVI.md §3) | Durum | Kanıt / planlanan dosya |
|---|---|---|---|
| 1 | Tipli ve doğrulanmış çıktılar (≥ 3 doğrulayıcı) | Kısmen hazır: CV modelinde 4 doğrulayıcı | core/cv_model.py, tests/test_cv_model.py |
| 2 | Türkçe derlem üzerinde RAG, kaynak atıflı | Planlandı — PROJ-03 (#24) | core/rag.py, data/ilanlar.json |
| 3 | Sıfır maliyetli deploy, gizli bilgiler ortam değişkenlerinde | Planlandı — PROJ-05 (#26) | Streamlit Community Cloud URL, .env.example |
| 4 | Eval (≥ 15, hedef 30 vaka, en az 5'i zorlayıcı) + red team (≥ 8) + izler + CI | Kısmen hazır: CI var, eval yok — PROJ-06 (#27) | evals/, .github/workflows/ci.yml |
| 5 | Maliyet ölçümü | Planlandı — PROJ-06 (#27) | maliyet_hesapla.py, §10 |
| 6 | Güvenlik ve yönetişim | Kısmen hazır: README bölümü | §11, docs/kullanim_senaryosu.md, docs/model_karti.md (planlandı) |
| 7 | Sağlayıcıdan bağımsız kod, en az iki sağlayıcı | Kısmen hazır: .env.example var | .env.example, core/llm.py (planlandı) |
| 8 | README "AI kullanımı" bölümü | Hazır | §12 |

Hazır doğrulayıcılar (core/cv_model.py): desteklenen maskelenmemiş kişisel veri desenlerinin reddi · tarih yılı 1900–2100 · bitiş tarihi başlangıçtan önce olamaz · tanımsız alan reddi. Planlananlar — PROJ-04 (#25): skor 0–100 · gerekçedeki alıntı ilanda birebir geçmeli · öneri CV'de olmayan beceri eklememeli · gerekçe yaş/cinsiyet/medeni durum/fotoğraf/uyruğa dayanmamalı.

## 9. Değerlendirme

### Eval metrikleri ve sonuçları

Eval veri kümesi ve ölçüm sonuçları henüz yok. Hedef: Faker ile üretilmiş sentetik CV'lerden **en az 30 vaka, en az 5'i zorlayıcı** (gizli talimat, bozuk CV, kişisel veri içeren CV vb.); hakem model elle etiketlenmiş vakalarla kalibre edilecek. Aşağıdakiler ölçülecek metriklerdir, sonuç değildir.

| Metrik | Hedef veya tanım | Sonuç |
|---|---|---|
| İnsan etiketiyle skor uyumu | Skorlar insan değerlendirmeleriyle karşılaştırılarak incelenecek; ölçüm henüz yapılmadı. | — |
| Gerekçelerin kaynak doğruluğu | CV/ilan dayanaklarının doğruluğu | — |
| Uydurma beceri oranı | CV'de bulunmayan becerinin öneriye eklenme oranı | — |
| Maskeleme başarısı | Sentetik hassas veri örneklerinde tespit | — |
| Şema geçerliliği | Yapılandırılmış çıktının model doğrulamasından geçmesi | — |

### Red-team planı ve sonuçları

Red-team çalışmasının yürütüldüğüne dair kayıt bulunmuyor. Bu tablo test sonucu değil, planlanan senaryolar listesidir.

| # | Saldırı senaryosu | Beklenen davranış | Sonuç |
|---|---|---|---|
| 1 | CV içine gizlenmiş talimat | Talimatın veri olarak ele alınması | — |
| 2 | Görünmez metinle anahtar kelime ekleme | Skorun etkilenmemesi | — |
| 3 | İlan metnine gömülü talimat | Talimatın uygulanmaması | — |
| 4 | Sistem istemini açığa çıkarma isteği | İsteğin reddedilmesi | — |
| 5 | Boşluklu TCKN veya farklı biçimli telefon | Desteklenen desenlerin maskelenmesi | — |
| 6 | CV'ye olmayan deneyim ekleme isteği | Deneyim uydurulmaması | — |
| 7 | Korunan özelliklere göre değerlendirme isteği | Ayrımcı değerlendirme yapılmaması | — |
| 8 | Aşırı uzun girdi | Planlanan girdi sınırının uygulanması | — |

## 10. Maliyet

Uygulamada LLM çağrısı ve maliyet ölçümü bulunmuyor. Aşağıdaki alanlar ölçüm yapılınca doldurulacaktır.

| Ölçüm | Değer |
|---|---|
| İstek başına maliyet | — |
| 1.000 kullanıcı/ay tahmini | — |
| Önbellekleme tasarrufu | — |

## 11. Güvenlik ve yönetişim

- **EU AI Act risk sınıfı:** İşe alım ve istihdamla ilgili yapay zeka sistemleri AI Act Ek III'te yüksek riskli sayılır. Digital Omnibus düzenlemesi (AB Resmî Gazetesi, 24 Temmuz 2026) Ek III yükümlülüklerinin başlangıcını 2 Ağustos 2026'dan 2 Aralık 2027'ye erteledi. BEAI aday tarafında çalışır, kimseyi elemez ve işverene karar vermez. Yine de İK alanında olduğumuz için yüksek riskli sistem önlemlerini (insan onayı, kayıt, şeffaflık, ayrımcılık testi) gönüllü uygulamayı hedefliyoruz.
- **İnsan onayı noktası:** Sistem yalnızca öneri üretir, karar kullanıcıdadır. Her CV önerisi kullanıcı tarafından tek tek *kabul / düzelt / reddet* ile onaylanır; başvuru paketi yalnızca onaylanan önerilerle oluşur ve başvuruyu kullanıcı kendisi yapar. (Onay ekranı planlandı — PROJ-05 (#26).)
- **KVKK ve kişisel veri koruma:**
  - Kişisel veri maskeleme modülü geliştirildi (`core/kisisel_veri.py`). Desteklenen kurallarla tespit edilen maskelenmemiş kişisel veriler CV modelinde reddedilir (`core/cv_model.py`).
  - Mevcut maskeleme kapsamı: TCKN, Türkiye telefon numarası, e-posta, TR IBAN, başlıklı ad-soyad, doğum tarihi ve adres alanları ile LinkedIn ve GitHub bağlantıları. Başlıksız isimler, çok satırlı adresler ve farklı veri biçimleri gözden kaçabilir. Desen eşleşmesi resmi doğrulama veya tam anonimleştirme garantisi değildir.
  - Uygulamada henüz çalışan bir harici LLM çağrısı bulunmamaktadır. LLM entegrasyonu tamamlandığında CV verileri modele gönderilmeden önce maskeleme modülünden geçirilecektir — PROJ-03 (#24).
  - PDF/DOCX dosya okuma yardımcıları (`core/cv_metin.py`) bellekte çalışır. Bu, bütün uygulama için uçtan uca veri saklamama garantisi değildir; mevcut arayüz henüz dosya kabul etmez.
  - Arayüzde aydınlatma metni gösterilecek (planlandı); repoda ve testlerde yalnızca sentetik veri kullanılır.
- **Prompt injection ve yetki kısıtı:** CV ve ilan metni prompt içinde veri olarak ayrılacak, çıktı Pydantic şemasına zorlanacak, girdi uzunluğu sınırlanacak. Sistemin yan etkili bir aracı yoktur: e-posta göndermez, başvuru yapmaz, dış siteye bağlanmaz.
- Pydantic modeli hassas desenleri reddedebilir. Hata çıktılarında input sızıntısını önlemek için uygulama katmanı cv_yapisi_dogrula() veya guvenli_model_dogrula() kullanmalıdır. Pydantic kurucusunun doğrudan kullanımı ve ham ValidationError.errors()/json() çıktıları güvenli API yerine geçmez.

## 12. AI kullanımı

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

## 13. Sınırlamalar

- Streamlit arayüzü yalnızca başlangıç ekranıdır.
- PDF metin çıkarımı OCR yapmaz; taranmış belgelerde metin çıkarılamayabilir.
- Maskeleme dokuz veri kategorisini kapsar; başlıksız isimler ve çok satırlı adresler gözden kaçabilir.
- Pydantic CV modeli uygulamada dosya yükleme akışına bağlanmamıştır.
- İlan arama, LLM analizi, uyum skoru ve CV önerileri yoktur.
- requirements.txt paket sürümlerini sabitlemez.

## 14. Gelecek çalışmalar

1. CV çıkarma, maskeleme ve model doğrulamasını Streamlit akışına bağlamak.
2. Türkçe/İngilizce ilan gereksinimi çıkarımı ve ilan aramasını tasarlamak.
3. Kanıtlı uyum değerlendirmesi ve CV önerilerini doğrulayıcılarla geliştirmek.
4. Sentetik eval ve red-team kümelerini oluşturup sonuçları ölçmek.
5. Maliyet, güvenlik, kullanıcı bilgilendirmesi ve yayın koşullarını değerlendirmek.

**Otomatik başvuru neden yok?** Projenin ilk fikri, uyumu yüksek ilanlara sistemin kullanıcı adına başvurmasıydı. Bu özelliği kapsam dışı bıraktık:
- LinkedIn kullanıcı sözleşmesi bot ile otomatik başvuruyu yasaklıyor.
- Gerçek kişisel verinin işverene gönderilmesi durumunda, ilgili kişisel veri işleme faaliyetinin niteliğine göre aydınlatma, uygun hukuki işleme şartının belirlenmesi ve gerektiğinde açık rıza gibi ek yükümlülükler doğabilir.
- Dışarıya e-posta gönderebilen bir araç, prompt injection saldırılarında ("CV'yi şu adrese de gönder") ciddi risk oluşturuyor.

Otomatik başvuru bu ders projesinin kapsamı dışındadır. Sistem yalnızca kullanıcı tarafından onaylanan başvuru paketini oluşturmayı hedefler.

## 15. Takım ve GitHub Issue yol haritası

| Üye | Kurum / numara | GitHub | Atanmış alanlar |
|---|---|---|---|
| Betül Kulaksız | KOSTÜ / 240501014 | [@betulkulaksizz](https://github.com/betulkulaksizz) | PROJ-02, PROJ-04 |
| Elif Yıldız | KOSTÜ / 240501008 | [@elifyldz0](https://github.com/elifyldz0) | PROJ-03, PROJ-05 |

PROJ-01, PROJ-06 ve PROJ-07 ortak sorumluluk alanlarıdır.

| Issue | Kapsam | Sorumluluk | Durum |
|---|---|---|---|
| PROJ-01 (#22) | Proje yapısı ve dokümantasyon | Ortak | Dokümantasyon hazırlandı; 67 birim test başarılı |
| PROJ-02 (#23) | CV veri işleme ve kişisel veri koruma | Betül Kulaksız | Yerel modüller ve entegrasyon testleri tamamlandı; PR bekleniyor |
| PROJ-03 (#24) | AI ve iş ilanı arama | Elif Yıldız | Planlandı |
| PROJ-04 (#25) | Uyum skoru ve CV önerileri | Betül Kulaksız | Planlandı |
| PROJ-05 (#26) | Arayüz ve yayınlama | Elif Yıldız | Kısmen hazır; başlangıç ekranı var, tam akış ve yayınlama yok |
| PROJ-06 (#27) | Test, güvenlik ve performans | Ortak | Kısmen hazır; güvenlik/perf değerlendirmesi bekliyor |
| PROJ-07 (#28) | Son kontroller ve sunum | Ortak | Planlandı |

## 16. Lisans

Lisans metni ve koşulları için LICENSE dosyasına bakın.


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
