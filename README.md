# BEAI – Yapay Zekâ Destekli CV Asistanı

BEAI, Türkçe özgeçmişlerini (CV) iş ilanlarıyla karşılaştırmaya yardımcı olması hedeflenen bir öğrenci projesidir. Uzun vadeli amaç; CV ve ilan arasındaki uyumu gerekçeleriyle göstermek, eksik görünen noktaları belirtmek ve kullanıcının inceleyip karar verebileceği CV iyileştirme önerileri sunmaktır. **Son karar kullanıcıya aittir.**

> **Geliştirme aşaması:** Mevcut Streamlit uygulaması henüz bir başlangıç ekranıdır. CV yükleme, ilan analizi, uyum skoru ve öneri akışları uygulamaya bağlanmamıştır. Aşağıdaki “planlanan” olarak işaretli mimari ve özellikler tamamlanmış işlevler değildir.

## Projenin amacı ve hedef kitlesi

Projenin hedef kitlesi, başvuru yapmadan önce CV'sini bir iş ilanının gereksinimleriyle karşılaştırmak isteyen adaylardır. Hedeflenen sistem, aday adına otomatik karar vermek veya başvuru göndermek yerine, kullanıcıya bilgi ve düzenleme önerileri sağlamalıdır.

Planlanan ürün yaklaşımı:

| Hedef | Planlanan yaklaşım |
|---|---|
| Gerekçeli değerlendirme | Uyum değerlendirmesinin CV ve ilandaki dayanaklarını göstermek |
| Uydurma bilgi riskini azaltma | Önerileri CV'de bulunan bilgiyle sınırlamak ve çıktıları doğrulamak |
| Kişisel veri koruması | Desteklenen kişisel veri desenlerini işlemeden önce maskelemek |
| İnsan kontrolü | Önerilerin kabul, düzenleme veya reddini kullanıcıya bırakmak |

Bu yaklaşım henüz uçtan uca çalışan bir ürün olarak sunulmamaktadır.

## Mevcut uygulama

### Çalışan bileşenler

- `app/main.py`, Streamlit uygulamasını başlatır ve geliştirme aşaması bilgilendirmesini gösterir.
- `core/cv_metin.py`, PDF ve DOCX dosyalarından metni bellekte çıkarmak için yardımcı işlevler içerir. Dosya uzantısı ile gerçek biçimi kontrol eder; PDF için OCR yapmaz.
- `core/kisisel_veri.py`, CV metnindeki TCKN, telefon, e-posta ve Türkiye IBAN'ı (TR IBAN) adaylarını maskeleme etiketleriyle değiştirir. Bu modül isimleri veya adresleri maskelemez.
- `core/cv_model.py`, CV bölümlerini temsil eden Pydantic v2 modellerini ve güvenli doğrulama işlevlerini içerir.
- `tests/`, metin çıkarma, maskeleme ve CV modeli için otomatik testler içerir.

Çalışma kopyasında `core/cv_yapilandir.py` adlı bir metinden CV yapılandırma modülü de bulunmaktadır; ancak bu dosya Git tarafından izlenmiyor ve `origin/main` içindeki sürümün parçası değil. Temiz bir klonda bulunacağı varsayılmamalıdır.

### Henüz uygulanmayan ürün özellikleri

CV yükleme arayüzü, ilan gereksinimlerinin çıkarılması, RAG ile ilan arama, uyum skoru, gerekçeler, CV önerileri, başvuru paketi, kullanıcı onay akışı ve çevrimiçi yayın henüz `app/main.py` içinde uygulanmamıştır.

## Planlanan mimari ve yol haritası

Mevcut kod, arayüzü `app/`, CV işlevlerini `core/`, otomatik kontrolleri `tests/` altında ayırır. Aşağıdaki akış, hedeflenen mimariyi gösterir; çalışan bir uçtan uca akış değildir.

```mermaid
flowchart LR
    A[CV yükleme<br/>planlanan] --> B[Kişisel veri maskeleme<br/>planlanan entegrasyon]
    B --> C[CV yapılandırma<br/>Pydantic]
    D[İlan metni] --> E[İlan gereksinim çıkarımı<br/>planlanan]
    F[(İlan derlemi)] -->|RAG, planlanan| E
    C --> G[Uyum değerlendirme<br/>planlanan]
    E --> G
    G --> H[Öneriler<br/>planlanan]
    H --> I{Kullanıcı incelemesi<br/>planlanan}
```

Gelecek geliştirmelerde değerlendirilmesi planlanan konular:

- Qdrant ve bir Türkçe gömme modeliyle ilan arama (RAG).
- Harici bir LLM sağlayıcısı üzerinden ilan gereksinimi çıkarımı ve gerekçeli değerlendirme.
- Skor, öneri ve model çıktıları için doğrulayıcılar.
- Sentetik verilerle değerlendirme seti, red-team senaryoları ve maliyet ölçümü.
- Kullanıcı incelemesi ve onayından sonra başvuru materyali oluşturma.
- Yayına alma ve izleme.

Bu bileşenlerin seçimi, uygulaması ve değerlendirme sonuçları henüz tamamlanmış olarak raporlanmamaktadır. `docs/` ve `evals/` klasörlerinde şu an içerik bulunmamaktadır.

### Hedeflenen kullanıcı akışı

1. Kullanıcı CV metnini veya desteklenen bir CV dosyasını sağlar.
2. Sistem desteklenen kişisel veri desenlerini maskeleyip CV bilgilerini yapılandırır.
3. Kullanıcı bir iş ilanı yapıştırır veya planlanan ilan derleminde arama yapar.
4. Sistem CV ve ilan arasındaki güçlü eşleşmeleri ve eksikleri gerekçeleriyle sunar.
5. Kullanıcı, varsa önerileri inceler; kabul eder, düzenler veya reddeder.
6. Başvuru kararını ve başvuruyu kullanıcı kendisi verir.

Bu akış mevcut Streamlit ekranında henüz uygulanmamıştır.

### Değerlendirme ve güvenlik hedefleri

Aşağıdaki maddeler geliştirme hedefleridir; henüz tamamlanmış eval veya red-team sonucu anlamına gelmez:

- Pydantic şemalarıyla tipli çıktılar ve çıktı doğrulayıcıları kullanmak.
- Gerekçeleri CV ve ilan metnindeki kaynaklarla ilişkilendirmek; desteklenmeyen iddiaları engellemek.
- Sentetik CV ve ilanlardan oluşan bir değerlendirme kümesi hazırlamak; skor uyumu, kaynak doğruluğu, uydurma bilgi ve şema geçerliliğini ölçmek.
- Prompt injection, gizli metin, kişisel veri maskeleme atlatmaları ve uzun girdiler gibi durumlar için red-team testleri eklemek.
- Gerçekleştirilirse model çağrısı maliyetini, token kullanımını ve gecikmeyi ölçmek.
- Kişisel verilerin korunması, kullanıcı bilgilendirmesi ve insan kontrolü gereksinimlerini uygulamadan önce değerlendirmek.

### Planlanan bileşen seçenekleri

README'nin önceki taslağında Qdrant, `gemini-embedding-001` veya `bge-m3`, OpenRouter/Gemini ve Langfuse seçenekleri yer alıyordu. Bunlar henüz kodda kullanılmıyor ve tamamlanmış teknoloji seçimleri değil; uygulanacaksa ayrıca seçilip doğrulanmalıdır.

### Yol haritası taslağı

Önceki proje taslağındaki haftalık hedefler korunmuştur. Aşağıdaki liste planı gösterir, güncel tamamlanma durumunu bildirmez:

| Hafta | Taslak hedef |
|---|---|
| 9 | Kullanım senaryosu taslağı |
| 10 | Fikir sunumu |
| 11 | Kapsam ve eval planı, ilk eval vakaları, yerelde en küçük çalışan sürüm |
| 12 | Ara teslim, canlı URL hedefi, eval vakaları ve red-team çalışması |
| 13 | Sunum, teslim belgesi, eval kümesi ve maliyet tablosu |

## Kullanılan teknolojiler

| Teknoloji | Mevcut kullanım |
|---|---|
| Python | Uygulama ve iş mantığı |
| Streamlit | Başlangıç arayüzü; şu an yalnızca başlık ve bilgi mesajı gösterir |
| Pydantic v2 | CV veri modelleri, alan doğrulama ve güvenli doğrulama katmanı |
| pypdf | PDF dosyalarından metin çıkarma |
| python-docx | DOCX dosyalarından metin çıkarma |
| pytest | Otomatik testleri çalıştırma |
| GitHub Actions | Push ve pull request olaylarında pytest çalıştırma; Python 3.12 kullanır |

`requirements.txt` içinde OpenAI, Instructor, `python-dotenv`, Qdrant istemcisi ve Faker da tanımlıdır. Mevcut uygulama ve `core/` kodu bu paketleri kullanmıyor; bunlar mevcut özellik olarak değerlendirilmemelidir.

## Kurulum

Kurulum adımları macOS ve Python 3.12 içindir. Proje kök dizininde Terminal açın:

```bash
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

`python3.12 --version` komutu Python 3.12 kurulumunu doğrular. `venv` proje için ayrı bir sanal ortam oluşturur; `source` bu ortamı etkinleştirir. Son komut, proje bağımlılıklarını `requirements.txt` dosyasından yükler.

## Çalıştırma

Sanal ortam etkin durumdayken proje kökünde:

```bash
streamlit run app/main.py
```

Bu komut mevcut Streamlit başlangıç ekranını açar. Şu an CV yükleme veya analiz arayüzü göstermez. Uygulamayı durdurmak için Terminal'de `Ctrl+C` kullanın.

## Testleri çalıştırma

Sanal ortam etkin durumdayken tüm testleri çalıştırın:

```bash
pytest -q
```

Testler arasında PDF/DOCX metin çıkarımı, maskeleme ve Pydantic model doğrulaması kontrolleri bulunur. Bu README belirli bir test çalıştırmasının sonucunu iddia etmez.

## Güvenlik ve sınırlamalar

- Maskeleme kapsamı yalnızca mevcut desenlerin tanıdığı TCKN, telefon, e-posta ve TR IBAN adaylarıdır. İsim, adres veya diğer hassas bilgi türlerinin maskelendiği garanti edilmez.
- PDF metin çıkarımı, metin katmanı bulunmayan taranmış belgeler için OCR yapmaz.
- Dosya metin çıkarma yardımcıları girdiyi bellekte işler; mevcut Streamlit başlangıç ekranı henüz dosya yüklememektedir.
- İlan arama, LLM kullanımı, uyum skoru ve öneri üretimi henüz uygulanmamıştır.
- Bağımlılıklar `requirements.txt` içinde sürüm numarası sabitlenmeden listelenmiştir.
- Çalışma kopyasındaki untracked CV yapılandırma modülü temiz klonda bulunmaz; bu belge onu sürüm kontrollü mevcut özellik olarak saymaz.

## Lisans

Lisans bilgisi için [`LICENSE`](LICENSE) dosyasına bakın.
