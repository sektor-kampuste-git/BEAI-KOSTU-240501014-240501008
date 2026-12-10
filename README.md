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

**Hedef kullanıcı akışı (çekirdek modüller hazır, arayüz PROJ-05'te):**

1. Aday CV metnini veya desteklenen dosyasını sağlar.
2. Sistem desteklenen kişisel veri desenlerini işler ve CV bilgisini yapılandırır.
3. Aday bir ilan metni sağlar veya ilan derleminde arama yapar.
4. Sistem eşleşmeleri ve eksikleri kanıtlarıyla açıklar.
5. Aday önerileri inceler, düzenler veya reddeder; başvuru kararını kendisi verir.

**Sentetik örnek:** Örnek Aday, “Örnek Veri Analisti İlanı” için CV'sinde Python ve SQL deneyiminin hangi bölümlerde geçtiğini görmek ister. Çekirdek modüller bu kanıtları ve CV'de görünmeyen gereksinimleri üretir. Akış henüz Streamlit arayüzüne bağlanmamıştır.

## 4. Farklılaştırıcı özellikler ve ölçüm yöntemleri

Durum sütunu modüllerin geliştirme durumunu gösterir; ölçülmüş başarı oranı değildir.

| Hedeflenen özellik | Planlanan yaklaşım | Ölçüm yöntemi | Durum |
|---|---|---|---|
| Gerekçeli eşleşme | CV ve ilan içindeki dayanakları ilişkilendirmek | Kaynak doğruluğu değerlendirmesi | Hazır modül (core/uyum_skoru.py); ölçülmedi |
| CV'de olmayan bilgi eklememe | Önerileri CV'de bulunan bilgilere dayandırmak | Uydurma beceri/deneyim oranı | Hazır modül (core/cv_oneri.py); ölçülmedi |
| Kişisel veri koruması | Desteklenen desenleri işlem öncesi maskelemek | Sentetik vakalarda maskeleme başarısı | Yerel modüller hazır; model öncesi güvenlik kontrolü (core/cv_analiz.py) mock testlerle ve sentetik CV ile canlı API testinde doğrulandı; ölçülmüş başarı oranı yok |
| Aday kontrolü | Önerileri kullanıcı incelemesine bırakmak | Kabul/düzenle/reddet akışının işlev testi | Hazır modül (core/cv_oneri.py, core/basvuru_paketi.py); onay ekranı PROJ-05'te |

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
│   ├── basvuru_paketi.py
│   ├── cv_analiz.py
│   ├── cv_metin.py
│   ├── cv_model.py
│   ├── cv_oneri.py
│   ├── kisisel_veri.py
│   ├── llm.py
│   ├── rag.py
│   └── uyum_skoru.py
├── data/
│   ├── ilan_gereksinimleri.json
│   └── ilanlar.json
├── docs/
│   ├── .gitkeep
│   └── spec.md
├── evals/
│   └── .gitkeep
├── tests/
│   ├── __init__.py
│   ├── test_basvuru_paketi.py
│   ├── test_cv_analiz.py
│   ├── test_cv_entegrasyon.py
│   ├── test_cv_metin.py
│   ├── test_cv_model.py
│   ├── test_cv_oneri.py
│   ├── test_iskelet.py
│   ├── test_kisisel_veri.py
│   ├── test_llm.py
│   ├── test_llm_yerel_sunucu.py
│   ├── test_rag.py
│   ├── test_uyum_entegrasyon.py
│   └── test_uyum_skoru.py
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
    D --> E[Guvenlik kontrolu - Hazir modul]
    E --> F[LLM ile CV analizi - Hazir modul, canli API testi basarili]
    F --> G[Pydantic CV modeli - Hazir modul]

    A --> H[Ilan arama veya manuel giris]
    H --> I[Embedding ve Qdrant hibrit RAG - Hazir modul]
    H --> J[Ilan gereksinimi cikarma - Hazir modul, canli API testi basarili]
    I --> J

    K[OpenRouter veya Gemini - Canli duman testi yapildi] -.-> F
    K -.-> J

    G --> L[Uyum skoru ve kaynakli gerekce - Hazir modul]
    J --> L
    L --> M[CV onerileri - Hazir modul]
    M --> N[Kabul / Duzenle / Reddet - Hazir modul, ekran planlandi]
    N --> O[Onaylanan basvuru paketi - Hazir modul]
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

requirements.txt içinde OpenAI, Instructor, python-dotenv, Qdrant istemcisi ve Faker da tanımlıdır. Faker dışındakiler PROJ-03 modüllerinde kullanılıyor. Yapay zeka ve RAG teknolojileri:

| Teknoloji | Durum | Kullanım gerekçesi |
|---|---|---|
| openai kütüphanesi (OpenAI uyumlu istemci) | Hazır modül — core/llm.py (canlı duman testi başarılı) | OpenRouter ve Gemini aynı arayüzü sunar; sağlayıcı yalnızca ortam değişkenleriyle değişir |
| OpenRouter (hocanın anahtarı) + Gemini ücretsiz katmanı | Hazır; canlı duman testi: `openrouter/free` ve `gemini-flash-lite-latest` başarılı (dinamik modeller, bkz. PROJ-03 test sonuçları) | Ödev en az iki sağlayıcıda çalışmayı istiyor; ikisi de ücretsiz kullanılabiliyor |
| Pydantic + Instructor | Hazır modül — core/llm.py, core/cv_analiz.py, core/rag.py | Model çıktısını şemaya zorlamak ve doğrulamak |
| Qdrant (bellek içi) + `gemini-embedding-001` + yerel seyrek vektör | Hazır modül — core/rag.py | Küçük ilan derleminde hibrit (RRF) arama; gömme modeli eval ile henüz karşılaştırılmadı |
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

`.env.example`, yapılandırma şablonudur. Mevcut prototipi ve testleri çalıştırmak için API anahtarı gerekmez. LLM modülleri aşağıdaki değişkenleri kullanır:

| Değişken | Açıklama | Örnek |
|---|---|---|
| `LLM_PROVIDER` | `openrouter` veya `gemini`; adres otomatik seçilir | `openrouter` |
| `LLM_BASE_URL` | İsteğe bağlı; varsayılan adresin yerine geçer | OpenRouter: `https://openrouter.ai/api/v1` · Gemini: `https://generativelanguage.googleapis.com/v1beta/openai/` |
| `LLM_API_KEY` | API anahtarı, **asla commit edilmez** | — |
| `LLM_MODEL` | Model adı, zorunlu, varsayılanı yok (OpenRouter'da `sağlayıcı/model` biçiminde) | — |
| `EMBEDDING_API_KEY` | Embedding anahtarı; yoksa arama yalnızca seyrek modda çalışır | — |
| `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` | İsteğe bağlı; varsayılan `gemini` / `gemini-embedding-001` | — |
| `LLM_TIMEOUT` / `EMBEDDING_TIMEOUT` | İsteğe bağlı; tek ağ adımında bekleme süresi (sn), toplam süreyi sınırlamaz | `60` (varsayılan) |
| `LLM_TOTAL_TIMEOUT` / `EMBEDDING_TOTAL_TIMEOUT` | İsteğe bağlı; tekrarlar dahil bütün işlemin üst sınırı (sn) | `120` (varsayılan) |

Sağlayıcı değiştirmek için kodu değil yalnızca `.env` dosyasını değiştirmek yeterlidir. `.env` `.gitignore` içindedir; Streamlit Cloud'da anahtarlar Secrets kısmına yazılır.

Uygulama başlangıç ekranını açmak için:

~~~bash
streamlit run app/main.py
~~~

Bu komut mevcut Streamlit başlığını ve geliştirme aşaması mesajını gösterir; CV yükleme veya ilan analizi başlatmaz. Uygulamayı durdurmak için Terminal'de Ctrl+C kullanın.

Standart test paketini (ayrılmış değerlendirme seti hariç) çalıştırmak için sanal ortam etkinken:

~~~bash
python -m pytest -q --ignore=tests/test_eval_cv_cikarim.py
~~~

Son yerel çalıştırma (06.12.2026, PROJ-04 branch'i): Python 3.12.16 ile 1149 testin tamamı geçti; gerçek API çağrısı yapılmadı. PROJ-04 için GitHub Actions doğrulaması PR ile görülecektir.

## 8. Ders gereksinimleri ve kanıtları

| Gereksinim | Durum | Kod veya kanıt | Açıklama |
|---|---|---|---|
| Streamlit prototipi | Kısmen hazır | app/main.py | Başlangıç ekranı mevcut; CV akışı yok |
| Tipli CV modeli | Hazır | core/cv_model.py, tests/test_cv_model.py | CV model alanları ve güvenli doğrulama API'si |
| PDF/DOCX metin çıkarma | Hazır modül | core/cv_metin.py, tests/test_cv_metin.py | Bellekte okur; dosya güvenlik sınırları mevcut; PDF için OCR yok |
| Kişisel veri desenlerini maskeleme | Hazır modül | core/kisisel_veri.py, tests/test_kisisel_veri.py | Dokuz kişisel veri kategorisi için desen tabanlı maskeleme |
| RAG ve ilan arama | Hazır modül | core/rag.py, data/ilanlar.json, data/ilan_gereksinimleri.json, tests/test_rag.py | 32 sentetik ilan; hibrit arama ve kaynak atıfı; 32 ilanın kanıtlı statik gereksinimleri; eval yapılmadı |
| LLM ile CV ve ilan gereksinimi çıkarımı | Hazır modül; CV çıkarımı canlı duman testinde başarılı | core/llm.py, core/cv_analiz.py, tests/test_llm.py, tests/test_cv_analiz.py | İlan gereksinimi çıkarımı mock testli ve canlı API testinde başarılı (sentetik + manuel) |
| Uyum skoru, CV önerileri ve başvuru paketi | Hazır modül; tek seferlik canlı testte başarılı | core/uyum_skoru.py, core/cv_oneri.py, core/basvuru_paketi.py ve testleri | Arayüze bağlı değil; eval yapılmadı, 70 puanlık eşik kalibre edilmedi |
| CI testi | Hazır | .github/workflows/ci.yml | Python 3.12 ile otomatik pytest; main üzerinde son çalışma (PROJ-03, 5b7800f) başarılı, PROJ-04 PR ile doğrulanacak |

### Ödevdeki 8 zorunlu bileşen

| # | Zorunlu bileşen (PROJE_ODEVI.md §3) | Durum | Kanıt / planlanan dosya |
|---|---|---|---|
| 1 | Tipli ve doğrulanmış çıktılar (≥ 3 doğrulayıcı) | Hazır: CV modelinde 4, uyum/öneri/paket katmanında ek doğrulayıcılar | core/cv_model.py, core/uyum_skoru.py, core/cv_oneri.py, core/basvuru_paketi.py ve testleri |
| 2 | Türkçe derlem üzerinde RAG, kaynak atıflı | Hazır modül; eval yok — PROJ-03 (#24) | core/rag.py, data/ilanlar.json, tests/test_rag.py |
| 3 | Sıfır maliyetli deploy, gizli bilgiler ortam değişkenlerinde | Planlandı — PROJ-05 (#26) | Streamlit Community Cloud URL, .env.example |
| 4 | Eval (≥ 15, hedef 30 vaka, en az 5'i zorlayıcı) + red team (≥ 8) + izler + CI | Kısmen hazır: CI var, eval yok — PROJ-06 (#27) | evals/, .github/workflows/ci.yml |
| 5 | Maliyet ölçümü | Planlandı — PROJ-06 (#27) | maliyet_hesapla.py, §10 |
| 6 | Güvenlik ve yönetişim | Kısmen hazır: README bölümü | §11, docs/kullanim_senaryosu.md, docs/model_karti.md (planlandı) |
| 7 | Sağlayıcıdan bağımsız kod, en az iki sağlayıcı | Hazır modül; iki sağlayıcı canlı duman testinde başarılı | .env.example, core/llm.py, tests/test_llm.py |
| 8 | README "AI kullanımı" bölümü | Hazır | §12 |

Hazır doğrulayıcılar (core/cv_model.py): desteklenen maskelenmemiş kişisel veri desenlerinin reddi · tarih yılı 1900–2100 · bitiş tarihi başlangıçtan önce olamaz · tanımsız alan reddi. PROJ-04 ile eklenenler: skor 0–100 ve yeniden hesaplanabilir · ilan alıntısı ilanda birebir geçmeli · önerilen CV metni tek bir CV alıntısına dayanmalı · bilinen korunan özelliklere dayanan şartlar atılır · paket onayı gösterilen taslağa ait olmalı.

## 9. Değerlendirme

### Eval metrikleri ve sonuçları

CV çıkarımındaki kaynak denetimi için çevrimdışı bir değerlendirme ve sentetik bir kayıt bölme ölçümü (B-dar) yapıldı; ayrıntılar ve sınırları [evals/README.md](evals/README.md) içindedir. Kayıt bölme ölçümünde (180 sentetik senaryo) G-D grubunda 360 alanın 360'ı korundu; G-E grubunda 136 alanda bilgi kaybı ve 4 tam sızma bulundu. Bu sorunlar 2.5c öncesi sürümde de vardı; 2.5c yeni bir gerileme oluşturmadı. 2.5c entegrasyonu sonrası son tam test sonucu (`python -m pytest -q --ignore=tests/test_eval_cv_cikarim.py`): 2906 passed, 1 skipped; bu komut ayrılmış değerlendirme setini çalıştırmaz. Ayrılmış set henüz çalıştırılmadı; etiketlerin Elif Yıldız tarafından kontrolü bekleniyor.

Ürün düzeyindeki LLM eval veri kümesi ve sonuçları henüz yok. Hedef: Faker ile üretilmiş sentetik CV'lerden **en az 30 vaka, en az 5'i zorlayıcı** (gizli talimat, bozuk CV, kişisel veri içeren CV vb.); hakem model elle etiketlenmiş vakalarla kalibre edilecek. Aşağıdakiler ölçülecek metriklerdir, sonuç değildir.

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

LLM modülleri hazırdır, ancak sistematik maliyet ölçümü yapılmadı. Tek seferlik canlı testlerde kullanılan ücretsiz modellerin bildirdiği maliyet 0'dır; bu bir maliyet tahmini değildir. Aşağıdaki alanlar ölçüm yapılınca doldurulacaktır.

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
  - `core/cv_analiz.py` CV'yi önce yerelde maskeler ve artık desen taraması yapar; şüpheli veri kalırsa çağrı yapılmaz. Maskeli metin kullanıcıya gösterilmeli ve açıkça onaylanmalıdır: onay, gösterilen metnin SHA-256 özetine bağlıdır ve metin değişirse istek gönderilmez. Bu kontrol tam anonimleştirme sağlamaz. Akış sentetik CV ile canlı API testinde doğrulandı; modül henüz Streamlit arayüzüne bağlı değildir — PROJ-03 (#24).
  - PDF/DOCX dosya okuma yardımcıları (`core/cv_metin.py`) bellekte çalışır. Bu, bütün uygulama için uçtan uca veri saklamama garantisi değildir; mevcut arayüz henüz dosya kabul etmez.
  - Arayüzde aydınlatma metni gösterilecek (planlandı); repoda ve testlerde yalnızca sentetik veri kullanılır.
- **Prompt injection ve yetki kısıtı:** CV ve ilan metni istemde `<cv>`/`<ilan>` sınırlayıcıları içinde güvenilmeyen veri olarak verilir; metindeki sınırlayıcı etiketleri etkisizleştirilir, çıktı Pydantic şemasına zorlanır, girdi uzunluğu sınırlanır (core/cv_analiz.py, core/rag.py). Red-team değerlendirmesi henüz yapılmadı. Sistemin yan etkili bir aracı yoktur: e-posta göndermez, başvuru yapmaz, dış siteye bağlanmaz.
- Pydantic modeli hassas desenleri reddedebilir. Hata çıktılarında input sızıntısını önlemek için uygulama katmanı cv_yapisi_dogrula() veya guvenli_model_dogrula() kullanmalıdır. Pydantic kurucusunun doğrudan kullanımı ve ham ValidationError.errors()/json() çıktıları güvenli API yerine geçmez.

## 12. AI kullanımı

| Araç | Kullanıldığı iş | Bizim yaptığımız |
|---|---|---|
| Claude (Claude Code dahil) | PROJ-03 modülleri ve testleri; PROJ-05 ilan seçimi ekranı ve 32 sentetik ilanın statik gereksinim verisinin kurallarla hazırlanması; PROJ-04 canlı doğrulaması, bulunan dört hatanın düzeltilmesi, regresyon testleri ve belge güncellemesi; ödev isterlerinin incelenmesi, ilk issue listesi taslağı, README ve TESLIM ilk taslakları, dokümanların ödev isterlerine göre kontrolü ve düzeltilmesi | Kapsam kararını (otomatik başvuru yok) biz verdik; issue planını kendimiz sadeleştirdik; her metni okuyup onayladık |
| Codex | Kod yazımı: `core/` modülleri ve testler | Üretilen kodu inceledik, testleri çalıştırdık, gerekli düzeltmeleri yaptık |
| ChatGPT | Proje ve issue analizi, README ve TESLIM düzenlemeleri, AGENTS.md ve teknik spec taslakları | Öğrenci dosyaları oluşturdu, terminal çıktılarını kontrol etti; son inceleme devam ediyor |

**Elle yazdıklarımız:** Öğrenci olarak bizim yapmamız gereken kısımları elle yaptık: proje fikri, kapsam ve tasarım kararları, iş bölümü ve issue planı, yapay zekanın ürettiği kod ve metinlerin incelenip onaylanması. Geri kalan kod ve doküman yazımında Codex, Claude ve ChatGPT'den destek aldık.

**Ajanın yaptığı hatalar ve düzeltmemiz:**
- İlk issue listesi 21 maddelik ve fazla ayrıntılıydı. Kapatıp 7 issue'luk plana geçtik (PROJ-01 … PROJ-07).
- Issue numaralarını dönüştüren betik bazı yerlerde "PROJ-05 — PROJ-05" gibi tekrar üretti; push öncesi fark edilip düzeltildi.
- Dokümanları yeniden yazan araç "AI kullanımı" bölümünü boş bıraktı, yeşil olan CI için "doğrulanmadı" yazdı ve EU AI Act / insan onayı bölümlerini atladı. Bu eksikleri tespit edip düzelttik.
- PROJ-03'te Claude Code ile kod yazılırken tokenleştirme testinde "da" ekinin token olarak kalacağı yanlış varsayıldı (aslında durak kelime olarak atılıyor); test çalıştırılınca fark edilip beklenti düzeltildi.

Ders kuralı gereği yapay zeka araçlarını kullanmamız bekleniyor; bu bölüm proje boyunca güncellenecek.

## 13. Sınırlamalar

- Streamlit arayüzü yalnızca başlangıç ekranıdır.
- PDF metin çıkarımı OCR yapmaz; taranmış belgelerde metin çıkarılamayabilir.
- Maskeleme dokuz veri kategorisini kapsar; başlıksız isimler ve çok satırlı adresler gözden kaçabilir.
- Pydantic CV modeli uygulamada dosya yükleme akışına bağlanmamıştır.
- LLM ve RAG modülleri arayüze bağlı değildir; canlı olarak yalnızca tek seferlik API testleri yapılmıştır (canlı uygulama demosu yoktur).
- Uyum skoru, CV önerileri ve başvuru paketi de yalnızca modül düzeyindedir. **70 puanlık uyum eşiği geçicidir ve kalibre edilmemiştir**; eşik altı ret anlamına gelmez, yalnızca ek onay ister.
- Modelin ilandan çıkarmadığı şart skora girmez. Son canlı testte model iki zorunlu beceriyi atladı; bu sınırlama artık skor sonucunda ve başvuru paketinde uyarı olarak yer alır. Kanıta dayanan bir öneri de anlamsız veya bozuk cümle olabilir. Ayrıntılar: [TESLIM.md, PROJ-04](TESLIM.md#proj-04--uyum-skoru-cv-önerileri-ve-başvuru-paketi).
- `openrouter/free` ve `gemini-flash-lite-latest` dinamik modellerdir; sonuçlar birebir tekrarlanabilir değildir.
- İlan veri kümesi 32 sentetik ilanla sınırlıdır.
- requirements.txt paket sürümlerini sabitlemez.
- CV'deki işler kayıtlara bölünürken bazı düzenlerde bilgi kayboluyor. Sentetik ölçümde, başlık ile tarih arasına tarihsiz bir iş kaydı girdiğinde 4 senaryoda başka bir işin bilgisi denetimden geçti (tam sızma). Ayrıntı: [evals/README.md](evals/README.md).
- İş kaydı içindeki "Yetenekler: Excel, SAP" satırı bazı konumlarda kayboluyor; kök neden kesinleşmedi.
- "henüz profesyonel olarak kullanmadım" gibi ifadeler beceriyi düşürmez; profesyonel deneyim şartı ayrı değerlendirilmelidir. Kısaltılmış "profesyonel" şartıyla ilgili bilinen bir sınırlama vardır.

## 14. Gelecek çalışmalar

1. CV çıkarma, maskeleme ve model doğrulamasını Streamlit akışına bağlamak.
2. PROJ-03 modüllerini (CV çıkarımı, ilan arama, manuel ilan ve gereksinim çıkarımı) arayüze bağlamak ve ilan indeksini önbelleğe almak (PROJ-05).
3. PROJ-04 modüllerini öneri ve paket onay ekranlarına bağlamak (PROJ-05).
4. Sentetik eval ve red-team kümelerini oluşturmak; uyum eşiğini, ağırlıkları, gereksinim çıkarımını ve öneri kalitesini ölçmek (PROJ-06).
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
| PROJ-02 (#23) | CV veri işleme ve kişisel veri koruma | Betül Kulaksız | Tamamlandı; main'e birleştirildi (PR #33) |
| PROJ-03 (#24) | AI ve iş ilanı arama | Elif Yıldız | Tamamlandı; main'e birleştirildi (PR #34) |
| PROJ-04 (#25) | Uyum skoru ve CV önerileri | Betül Kulaksız | Modüller ve testler hazır; bağımsız denetim ve PR bekleniyor |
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

### PROJ-03 — LLM istemcisi, CV çıkarımı ve hibrit RAG

- `core/llm.py`: OpenAI uyumlu uç nokta üzerinden sağlayıcıdan bağımsız istemci. `LLM_PROVIDER=openrouter|gemini` ile sağlayıcı değişir; anahtar `SecretStr` ile tutulur, repr/hata mesajlarında görünmez. `base_url` yalnızca seçilen sağlayıcının alan adına (openrouter.ai, generativelanguage.googleapis.com) giden HTTPS adresi olabilir; kullanıcı bilgisi veya 443 dışı port reddedilir. Yapılandırılmış yanıt Instructor (JSON modu) ve Pydantic ile doğrulanır. SDK hataları içerik taşımayan `LLMHatasi`ya çevrilir.
- `core/cv_analiz.py`: `cv_onizleme_hazirla` yerelde uzunluk sınırı, maskeleme, isteğe bağlı ek ifade maskeleme (ör. kullanıcının adı) ve artık desen taraması (10+ haneli sayılar, `@` içeren ifadeler) yapar. `cv_bilgilerini_cikar`, maskeli metnin özetiyle eşleşen açık `GozdenGecirmeOnayi` olmadan ve tarama gönderim anında tekrarlanmadan modele istek göndermez. CV istemde `<cv>` sınırlayıcıları içinde güvenilmeyen veri olarak verilir; model çıktısı `cv_yapisi_dogrula` ile yeniden doğrulanır. Ardından kaynak doğrulaması yapılır. Beceri, teknoloji, kurum, pozisyon, dil gibi kısa değerler maskeli CV metninde kelime sınırlarıyla geçmelidir; yalnızca Türkçe eklere izin verilir, bu yüzden "Java" "JavaScript" ile eşleşmez. Beceri, teknoloji, dil ve sertifika olumsuz bağlamda ("bilmiyorum", "deneyimim yok", "henüz kullanmadım") geçiyorsa kabul edilmez; bu sezgisel bir kuraldır. Tarihler yalnızca öğenin kendi satır bağlamında (anahtar değerin bir üst ve iki alt satırı) aranır. Yıl yoksa tarih atılır; ay veya gün yazmıyorsa YYYY-01-01 / YYYY-AA-01 biçimine indirgenir. Özet ve açıklama alanlarının köklerinin %80'i metinde bulunmalıdır. Dayanaksız değerler atılır ve yalnızca alan yolları (değer değil) `dogrulanamayan_alanlar` ile raporlanır. Arama sorgusu ham metinden değil, yalnızca doğrulanmış unvan, beceri, teknoloji, program ve dil alanlarından üretilir.
- `data/ilanlar.json`: Kurgusal şirketler adına 32 **sentetik** Türkçe iş ilanı; gerçek ilan veya kişisel veri içermez.
- `core/rag.py`: Bellek içi Qdrant. Seyrek arama yerelde çalışır: Türkçe küçük harf, ilk 5 karakter kök kırpma, hash tabanlı seyrek vektör ve Qdrant IDF ağırlığı. Embedder (varsayılan `gemini-embedding-001`) verilirse dense ve seyrek sonuçlar RRF ile birleştirilir (hibrit). Embedding yanıt indekslerinin benzersiz ve eksiksiz (0..n-1) olduğu (yalnızca Gemini için: canlı yanıtta sıfır indeksi `None` döndüğü gözlemlendiğinden, tam olarak bir `None` varsa ve diğer indeksler 1..n-1 aralığını eksiksiz dolduruyorsa `None` 0 kabul edilir; diğer sağlayıcılarda ve belirsiz durumlarda reddedilir), embedding sayısı, boyut tutarlılığı (sorgu vektörü indeks boyutuyla aynı olmalı), sonlu değerler ve sıfır olmayan vektör denetlenir. Embedding hatasında veya geçersiz vektörde arama seyrek moda düşer ve sonuçta `mod` alanıyla bildirilir. Her sonuç `KaynakAtfi` (ilan kimliği, başlık, şirket, kaynak, skor, ilan metninden alıntı) taşır.
- İlan gereksinimleri `IlanGereksinimleri` modeliyle çıkarılır. Her maddenin `kanit` alıntısı ilan metninde kelime sınırlarıyla birebir geçmeli, olumsuz olmamalı ("zorunlu değil") ve `ifade` içindeki her kelime alıntıda geçmelidir. Kısmi kök eşleşmesi kullanılmaz; aksi hâlde madde atılır. Yaş, cinsiyet, medeni durum, askerlik, din, etnik köken, uyruk, sağlık durumu, fotoğraf gibi korunan özelliklere dayanan maddeler kod seviyesinde (kelime listesiyle) atılır ve `korunan_ozellik_nedeniyle_atilan` ile sayılır. Deneyim yılı, ilanda birebir geçen ve deneyim/tecrübe şartı bildiren bir `deneyim_kaniti` alıntısına bağlıdır: yıl alıntıda yazmalıdır. "Deneyim şartı aranmamaktadır" yalnızca 0 yılı destekler. Bu koşulu sağlamayan yıl atılır. Kelime listesi tam kapsam garantisi vermez.
- PROJ-03 öncesinde 97 test vardı; PROJ-03 kapsamında 169 yeni çevrimdışı test eklendi (adres doğrulaması, geçersiz embedding ve Gemini indeks normalizasyonu, gözden geçirme onayı, uydurma beceri/tarih, olumsuz beceri, tarih bağlamı, kanıt-ifade uyumu, deneyim kanıtı, korunan özellikler ve manuel ilan regresyonları dahil). LLM ve embedding çağrıları mock'lanır. Toplam 266 çevrimdışı test başarılıdır (0,97 sn). Canlı API test sonuçları aşağıda ayrı tabloda verilmiştir.
- **Yapılmayanlar:** Canlı testler tek seferlik manuel duman testleridir; sistematik ve tekrarlı canlı test yapılmadı. Embedding modeli ve arama parametreleri eval ile karşılaştırılmadı. Sadakat, kaynak isabeti, gecikme ve maliyet ölçülmedi. Modüller Streamlit akışına bağlanmadı (PROJ-05).
- Maskeleme tam anonimleştirme sağlamaz. Başlıksız adlar ve serbest metindeki kişisel bilgiler modele gidebilir; gerçek CV kullanımında kullanıcı onayı ve gözden geçirme gereklidir.

#### PROJ-03 test sonuçları: çevrimdışı ve canlı ayrımı

**Çevrimdışı (otomatik, mock):** `env -u PYTHONPATH .venv/bin/python -m pytest -q` → 266 passed, 0,97 sn (05.12.2026, Python 3.12.16). Sanal ortamdaki 79 paketin bağımlılıkları uyumlu bulundu (ekip kontrolü). Harici API çağrısı yapılmaz; LLM ve embedding yanıtları sahte nesnelerle verilir. GitHub Actions doğrulaması PR ile görülecektir.

**Canlı (manuel, ekip tarafından tek seferlik çalıştırıldı, otomatik testlere dahil değil):**

| Bileşen | Model / yapılandırma | Sonuç |
|---|---|---|
| OpenRouter yapılandırılmış yanıt | `openrouter/free` | Başarılı |
| Gemini yapılandırılmış yanıt | `gemini-flash-lite-latest` | Başarılı |
| Gemini yapılandırılmış yanıt | `gemini-2.5-flash`, `gemini-2.5-flash-lite` | HTTP 404 (kullanılan uç noktada erişilemedi) |
| Gemini embedding | `gemini-embedding-001`, tekli ve çoklu girdi | Başarılı, 3072 boyut |
| Qdrant hibrit arama | 32 sentetik ilan, gerçek embedding | Başarılı; backend sorgusunda ILN-001 ilk sırada |
| Uçtan uca | Sentetik CV → ad soyad/e-posta maskeleme → onay → OpenRouter CV çıkarımı → SQL/Excel/Power BI kaynak doğrulaması → Gemini embedding → Qdrant hibrit arama | Başarılı; ILN-004 ilk sırada, kaynak alıntısı doğru, doğrulanamayan alan yok |
| İlan gereksinimi çıkarımı (sentetik) | `openrouter/free`, ILN-001 | Başarılı; kaynak kanıtları doğru döndü |
| İlan gereksinimi çıkarımı (manuel) | `openrouter/free`, MAN-b36b0524224d | Başarılı; zorunlu: Python, Airflow, SQL · tercih edilen: Docker · minimum deneyim: 2 yıl · cinsiyet şartı sonuca dahil edilmedi · kaynak kanıtları doğru |

- Canlı testte Gemini embedding yanıtında sıfır indeksinin `None` döndüğü görüldü; Gemini'ye özgü dar bir normalizasyon eklendi ve düzeltme canlı olarak doğrulandı.
- Bu sonuçlar tek seferlik duman testleridir; başarı oranı, sadakat, kaynak isabeti, gecikme, token ve maliyet **ölçülmedi**.
- **Dinamik model sınırlaması:** `openrouter/free` istekleri o an uygun olan ücretsiz modellere yönlendirir; `gemini-flash-lite-latest` ise Google tarafından değiştirilebilen bir takma addır. Yanıtı üreten model zamanla değişebilir. Bu nedenle sonuçlar birebir tekrarlanabilir değildir; yapılandırılmış çıktı desteği ve kalite değişebilir. Eval ve maliyet ölçümünde (PROJ-06) sabit sürümlü model kullanılmalı ve ölçüm anındaki model adı kaydedilmelidir.
- Canlı testlerde yalnızca sentetik CV ve sentetik/kurgusal ilan metinleri kullanıldı; gerçek CV kullanılmadı.
- **Canlı API testi ≠ canlı uygulama demosu:** Yukarıdaki sonuçlar sağlayıcı API'lerinin terminalden çağrıldığı testlerdir. Streamlit kullanıcı arayüzü bu modüllere henüz bağlı değildir ve yayınlanmış bir canlı demo yoktur (PROJ-05).

#### PROJ-04 / PROJ-05 entegrasyon arayüzü (PROJ-03 modülleri)

| Adım | Çağrı | Çıktı / not |
|---|---|---|
| CV metni | `core.cv_metin.cv_dosyasindan_metin_cikar(dosya_adi, icerik)` | Ham metin; loglanmaz, saklanmaz |
| Önizleme | `core.cv_analiz.cv_onizleme_hazirla(metin, ek_hassas_ifadeler=[...])` | `CVOnizleme`; arayüz `maskeli_metin` değerini kullanıcıya göstermeli |
| Onay | `GozdenGecirmeOnayi(onizleme_ozeti=onizleme.ozet, onaylandi=True)` | Yalnızca kullanıcı onay verdiğinde oluşturulmalı |
| CV çıkarımı | `cv_bilgilerini_cikar(onizleme, istemci, onay)` | `CVCikarimSonucu(cv: CVYapisi, dogrulanamayan_alanlar)` |
| İstemci | `LLMIstemcisi(ayarlari_yukle("LLM"))`, embedding için `LLMIstemcisi(ayarlari_yukle("EMBEDDING"))` | Eksik ayarda `LLMYapilandirmaHatasi` |
| İlan arama | `IlanIndeksi(ilanlari_yukle(), embedder=emb.embed).ara(cv_arama_sorgusu(cv), limit=5)` | `AramaSonucu(mod, sonuclar: list[KaynakAtfi])` |
| Manuel ilan | `core.rag.manuel_ilan_olustur(metin, baslik=..., sirket=...)` | `Ilan(kaynak="manuel", id="MAN-<12 hex>")`; iletişim bilgileri maskelenir; boş veya 20.000 karakterden uzun metin `ValueError` verir |
| Gereksinim çıkarımı | `ilan_gereksinimlerini_cikar(ilan, istemci)` | `IlanGereksinimleri`; sentetik ve manuel ilanlarda aynı kanıt, olumsuzluk ve korunan özellik filtreleri uygulanır |

- Arayüzün yakalaması gereken hatalar: `CVGuvenlikHatasi`, `LLMHatasi`, `LLMYapilandirmaHatasi`, `GuvenliCVDogrulamaHatasi`, `ValueError` (manuel ilan). Mesajlar kullanıcıya gösterilebilir; içerik veya anahtar taşımaz.
- İlan kimlikleri kaynak türüne bağlıdır: sentetik `ILN-001`, manuel `MAN-` ve 12 küçük harf onaltılık karakter. Biçim kaynakla uyuşmazsa veya boşluk içerirse reddedilir.
- **PROJ-05'e bırakılanlar:** `IlanIndeksi` her oluşturulduğunda tüm ilanların embedding'ini yeniden hesaplar; Streamlit'te indeks önbelleğe alınmalıdır (ör. `st.cache_resource`), aksi hâlde her yeniden çalıştırmada embedding API'si çağrılır. Embedding önbelleği PROJ-03 kapsamında uygulanmadı.
- Artık veri taramasındaki `@` kuralı, `@` içeren meşru CV metinlerini de reddedebilir; bilinçli olarak temkinli bırakıldı.
- Manuel ilan gereksinim çıkarımı mock testlerin yanında `openrouter/free` ile tek seferlik canlı API testinde de başarılı oldu (MAN-b36b0524224d).

### PROJ-05 — İlan seçimi ve sentetik ilanların statik gereksinimleri

- **Kariyer Araçları ekranı:** Kullanıcı örnek (sentetik) ilanlarda kendi yazdığı meslek veya pozisyon ifadesiyle arama yapar. Arama yalnızca yerel seyrek aramadır: embedding kullanılmaz, sorgu CV'den üretilmez ve dışarı gönderilmez. Kullanıcı kendi bulduğu ilanı da ekleyebilir; manuel ilandaki iletişim bilgileri `manuel_ilan_olustur` ile maskelenir ve ilan yalnızca o tarayıcı oturumunda tutulur.
- **Statik gereksinim verisi:** `data/ilan_gereksinimleri.json`, 32 sentetik ilanın (ILN-001–ILN-032) tamamı için `IlanGereksinimleri` modeliyle uyumlu, toplam 215 gereksinim maddesi içerir. Sentetik ilan seçildiğinde bu veri model çağrısı yapılmadan gösterilir ve oturuma kaydedilir.
- **Hazırlama kuralları:** Gereksinimler ilan metinlerinden kurallarla çıkarıldı: "En az N yıl ilgili deneyim" → N yıl; "Deneyim şartı aranmamaktadır" → 0 yıl; "… konusunda yetkinlik" satırı → zorunlu beceriler; "Tercih sebebi" maddeleri → tercih edilen beceriler (yıl yazmayan deneyim ifadeleri deneyim şartı sayılmadı); "Eğitim:" → eğitim; "Yabancı dil: İngilizce (…)" → dil ("Zorunlu değil" dil şartı sayılmadı). Çalışma şekli ve lokasyon gereksinim sayılmadı. Belirsiz bilgi boş bırakıldı (ör. ILN-005'teki "Yüksek lisans tercih sebebi" zorunlu eğitim şartı yapılmadı).
- **Kanıt:** Her maddenin `kanit` alanı ilgili ilanın metninden birebir alıntıdır. `core.rag.statik_gereksinimleri_yukle` dosyayı yüklerken kimliklerin sentetik ilanlarla birebir eşleştiğini, her kanıtın kendi ilanının metninde geçtiğini ve mevcut `kanitlari_dogrula` denetimini kontrol eder. Tek bir madde atılırsa, korunan özellik bulunursa ya da eksik, fazla, yinelenen veya manuel kimlik varsa yükleme hata verir; kısmi veriyle devam edilmez. Güncel veride atılan madde sayısı 0, korunan özellik nedeniyle atılan madde sayısı 0'dır.
- **Önbellek:** Ortak önbellekte yalnızca sentetik ilan verisi tutulur. Her oturum gereksinimlerin bağımsız bir kopyasını alır; ilan değişince önceki ilanın gereksinimleri silinir.
- **Manuel ilanlar kapsam dışıdır:** Manuel ilanlar için hazır gereksinim verisi yoktur; ekranda "Bu ilan için hazır gereksinim bilgisi yok." mesajı gösterilir. Manuel ilanın gereksinimlerini çıkarmak ilan metninin yapay zekâ sağlayıcısına gönderilmesini gerektirir; CV analizi için verilen aktarım izni bu amacı kapsamadığından bu işlem yapılmaz.
- **Yapay zekâ desteği:** Statik veri, geliştirme sırasında Claude Code desteğiyle hazırlandı. Gereksinim ifadeleri yukarıdaki kurallara göre belirlendi; kanıt satırları ilan metninden program yardımıyla birebir kopyalandı ve her kayıt otomatik doğrulamadan geçirildi. Veri hazırlığında ve testlerde gerçek CV, gerçek LLM API çağrısı veya embedding kullanılmadı. Kayıtların ekip tarafından insan incelemesi henüz yapılmadı.
- **Doğrulama:** Testler sentetik veriyle ve ağ kullanmadan çalışır. `python -m pytest -q --ignore=tests/test_eval_cv_cikarim.py` sonucu (10.12.2026): 3027 passed, 1 skipped. Bu bir LLM eval sonucu değildir; uyum skoru bu ekrana henüz bağlanmadı.
