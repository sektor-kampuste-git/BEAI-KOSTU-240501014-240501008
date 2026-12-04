# BEAI – Yapay Zekâ Destekli CV Asistanı

> **Tek cümlelik tanıtım:** BEAI, adayların Türkçe CV'lerini iş ilanlarıyla karşılaştırmasına yardımcı olması hedeflenen bir öğrenci projesidir.
>
> **Canlı demo:** —
> **2 dakikadan kısa tanıtım videosu:** —
> **Prototip durumu:** Kısmen hazır — Streamlit başlangıç ekranı ile CV metin çıkarma, kişisel veri maskeleme ve Pydantic CV modeli modülleri mevcut; uçtan uca kullanıcı akışı henüz yok.
>
> [![CI](https://github.com/sektor-kampuste-git/BEAI-KOSTU-240501014-240501008/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sektor-kampuste-git/BEAI-KOSTU-240501014-240501008/actions/workflows/ci.yml)

## 1. Proje başlığı, tanıtım ve prototip durumu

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
| Kişisel veri koruması | Desteklenen desenleri işlem öncesi maskelemek | Sentetik vakalarda maskeleme başarısı | Kısmen hazır: maskeleme modülü var; uçtan uca entegrasyon yok |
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
│   └── .gitkeep
├── evals/
│   └── .gitkeep
├── tests/
│   ├── __init__.py
│   ├── test_cv_metin.py
│   ├── test_cv_model.py
│   ├── test_iskelet.py
│   └── test_kisisel_veri.py
└── requirements.txt
~~~

Yukarıdaki ağaç Git tarafından izlenen dosyaları gösterir. Çalışma kopyasındaki untracked dosyalar teslim edilmiş kaynak ağacına dahil değildir.

### Hedeflenen mimari akış

~~~mermaid
flowchart LR
    A[CV metni veya dosyası] --> B[Metin çıkarma<br/>Hazır core modülü]
    B --> C[Kişisel veri maskeleme<br/>Hazır core modülü]
    C --> D[CV modeli<br/>Hazır core modülü]
    E[İlan analizi<br/>Planlandı] --> F[Uyum ve gerekçe<br/>Planlandı]
    D --> F
    F --> G[Öneri ve aday incelemesi<br/>Planlandı]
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

requirements.txt içinde OpenAI, Instructor, python-dotenv, Qdrant istemcisi ve Faker da tanımlıdır. Mevcut uygulama kodunda kullanımları doğrulanmadığından çalışan teknoloji olarak gösterilmezler. LLM sağlayıcısı, gömme modeli ve vektör veritabanı seçimi planlanmış ancak kesinleştirilmemiştir.

## 7. Kurulum ve çalıştırma

Kurulum adımları Python 3.12 içindir. Terminal'i proje kök dizininde açın.

**macOS/Linux:**

~~~bash
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
~~~

**Windows (Komut İstemi):**

~~~bat
py -3.12 --version
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
~~~

`.env.example`, izlenen yapılandırma şablonudur. Mevcut prototipi çalıştırmak için `.env` veya API anahtarı gerekmez; kopyalama komutu şablondan yerel bir `.env` oluşturmak isteyenler içindir.

Uygulama başlangıç ekranını açmak için:

~~~bash
streamlit run app/main.py
~~~

Bu komut mevcut Streamlit başlığını ve geliştirme aşaması mesajını gösterir; CV yükleme veya ilan analizi başlatmaz. Uygulamayı durdurmak için Terminal'de Ctrl+C kullanın.

Tüm proje testlerini çalıştırmak için sanal ortam etkinken:

~~~bash
python -m pytest -q
~~~

Bu komut pytest ile testleri çalıştırır; burada belirli bir çalıştırmanın sonucu iddia edilmemektedir.

## 8. Ders gereksinimleri ve kanıtları

| Gereksinim | Durum | Kod veya kanıt | Açıklama |
|---|---|---|---|
| Streamlit prototipi | Kısmen hazır | app/main.py | Başlangıç ekranı mevcut; CV akışı yok |
| Tipli CV modeli | Hazır | core/cv_model.py, tests/test_cv_model.py | CV model alanları ve güvenli doğrulama API'si |
| PDF/DOCX metin çıkarma | Hazır modül | core/cv_metin.py, tests/test_cv_metin.py | Bellekte okur; PDF için OCR yok |
| Kişisel veri desenlerini maskeleme | Hazır modül | core/kisisel_veri.py, tests/test_kisisel_veri.py | Kapsam TCKN, telefon, e-posta ve TR IBAN ile sınırlı |
| RAG ve ilan arama | Planlandı | — | İzlenen kaynaklarda uygulama veya veri kümesi yok |
| LLM ile analiz ve CV önerileri | Planlandı | — | Mevcut uygulamada model çağrısı yok |
| CI testi | Hazır yapılandırma | .github/workflows/ci.yml | Python 3.12 ve pytest -q; son CI sonucu burada belirtilmiyor |

## 9. Değerlendirme

### Eval metrikleri ve sonuçları

Eval veri kümesi ve ölçüm sonuçları mevcut depoda bulunmuyor. Aşağıdakiler değerlendirme planındaki metrik alanlarıdır; sonuç değildir.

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

- CV dosyası metin çıkarma yardımcıları veriyi bellekte işler; mevcut arayüz henüz dosya kabul etmez. Bu nedenle uçtan uca saklama veya oturum sonu silme davranışı için uygulama düzeyinde garanti verilmemektedir.
- Maskeleme modülü TCKN, Türk telefon numarası, e-posta ve TR IBAN adaylarını tanır. İsim ve adresi maskelemez; desen eşleşmesi resmi doğrulama değildir.
- Pydantic modeli hassas desenleri reddedebilir. Hata çıktılarında input sızıntısını önlemek için uygulama katmanı cv_yapisi_dogrula() veya guvenli_model_dogrula() kullanmalıdır. Pydantic kurucusunun doğrudan kullanımı ve ham ValidationError.errors()/json() çıktıları güvenli API yerine geçmez.
- KVKK uyumu, aydınlatma metni ve saklama politikası hakkında tamamlanmış hukuki veya uygulama kanıtı bulunmuyor.
- Yetkinin yalnızca metin üretimiyle sınırlı olması ve otomatik başvuru yapılmaması ürün hedefidir; mevcut arayüz henüz bu akışı uygulamıyor.

## 12. AI kullanımı

Mevcut uygulama OpenAI veya başka bir LLM sağlayıcısına istek göndermiyor. requirements.txt içindeki LLM paketleri tek başına entegrasyon kanıtı değildir.

Geliştirme sürecinde kullanılan AI araçlarına ve katkılarına ilişkin doğrulanmış ekip beyanı bu depoda bulunmadığından: **—**.

## 13. Sınırlamalar

- Streamlit arayüzü yalnızca başlangıç ekranıdır.
- PDF metin çıkarımı OCR yapmaz; taranmış belgelerde metin çıkarılamayabilir.
- Maskeleme yalnızca dört desteklenen kişisel veri desenini kapsar; ad ve adres kapsam dışıdır.
- Pydantic CV modeli uygulamada dosya yükleme akışına bağlanmamıştır.
- İlan arama, LLM analizi, uyum skoru ve CV önerileri yoktur.
- requirements.txt paket sürümlerini sabitlemez.

## 14. Gelecek çalışmalar

1. CV çıkarma, maskeleme ve model doğrulamasını Streamlit akışına bağlamak.
2. Türkçe/İngilizce ilan gereksinimi çıkarımı ve ilan aramasını tasarlamak.
3. Kanıtlı uyum değerlendirmesi ve CV önerilerini doğrulayıcılarla geliştirmek.
4. Sentetik eval ve red-team kümelerini oluşturup sonuçları ölçmek.
5. Maliyet, güvenlik, kullanıcı bilgilendirmesi ve yayın koşullarını değerlendirmek.

## 15. Takım ve GitHub Issue yol haritası

Issue sorumlulukları ekip üyelerine atanmıştır. Bu atamalar tamamlanmış katkı veya Issue durumunu göstermez.

| Üye | Kurum / numara | GitHub | Atanmış alanlar |
|---|---|---|---|
| Betül Kulaksız | KOSTÜ / 240501014 | [@betulkulaksizz](https://github.com/betulkulaksizz) | PROJ-02, PROJ-04 |
| Elif Yıldız | KOSTÜ / 240501008 | [@elifyldz0](https://github.com/elifyldz0) | PROJ-03, PROJ-05 |

PROJ-01, PROJ-06 ve PROJ-07 ortak sorumluluk alanlarıdır.

| Issue | Kapsam | Sorumluluk | Durum |
|---|---|---|---|
| PROJ-01 (#22) | Proje yapısı ve dokümantasyon | Ortak | Dokümantasyon mevcut; bu düzenlemenin durumu Git geçmişinden izlenebilir |
| PROJ-02 (#23) | CV veri işleme ve kişisel veri koruma | Betül Kulaksız | Kısmen hazır; uçtan uca entegrasyon yok |
| PROJ-03 (#24) | AI ve iş ilanı arama | Elif Yıldız | Planlandı |
| PROJ-04 (#25) | Uyum skoru ve CV önerileri | Betül Kulaksız | Planlandı |
| PROJ-05 (#26) | Arayüz ve yayınlama | Elif Yıldız | Kısmen hazır; başlangıç ekranı var, tam akış ve yayınlama yok |
| PROJ-06 (#27) | Test, güvenlik ve performans | Ortak | Kısmen hazır; güvenlik/perf değerlendirmesi bekliyor |
| PROJ-07 (#28) | Son kontroller ve sunum | Ortak | Planlandı |

Buradaki durumlar mevcut kaynak kod ve paylaşılan görev tanımlarına dayanır; GitHub Issue panosunun güncel durumu ayrıca doğrulanmamıştır.

## 16. Lisans

Lisans metni ve koşulları için LICENSE dosyasına bakın.
