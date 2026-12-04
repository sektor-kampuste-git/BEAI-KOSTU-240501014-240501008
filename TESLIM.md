# BEAI Proje Teslim Belgesi

## 1. Proje Bilgileri

- **Proje adı:** BEAI – Yapay Zekâ Destekli CV Asistanı
- **Proje kimliği:** BEAI-KOSTU-240501014-240501008
- **Proje durumu:** Geliştirme aşamasında
- **Teslim tarihi ve ekip katkıları:** Bu belgede doğrulanmış bilgi olmadığı için belirtilmemiştir.

## 2. Projenin Amacı

BEAI, iş arayan adayların CV'lerini iş ilanlarının gereksinimleriyle karşılaştırmasına yardımcı olması hedeflenen bir öğrenci projesidir. Uzun vadeli hedef, CV ve ilan arasındaki eşleşmeyi gerekçeleriyle sunmak ve kullanıcı tarafından incelenebilecek iyileştirme önerileri hazırlamaktır. Aday adına karar vermek veya otomatik başvuru yapmak hedeflenmemektedir.

Mevcut uygulama bu uçtan uca işlevleri henüz sunmuyor; Streamlit başlangıç ekranı geliştirme aşamasındadır.

## 3. Kullanılan Teknolojiler

| Teknoloji | Projedeki mevcut kullanım |
|---|---|
| Python | Uygulama ve iş mantığı |
| Streamlit | Başlangıç arayüzü |
| Pydantic v2 | CV veri modelleri ve doğrulama |
| pypdf | PDF'den metin çıkarma |
| python-docx | DOCX'ten metin çıkarma |
| pytest | Otomatik testleri çalıştırma |
| GitHub Actions | Python 3.12 ortamında pytest CI iş akışı |

`requirements.txt` dosyasında OpenAI, Instructor, `python-dotenv`, Qdrant istemcisi ve Faker bağımlılıkları da listelenmiştir. Mevcut uygulama kodunda bunların kullanıldığı doğrulanmamıştır; bu nedenle çalışan özellik olarak sunulmamaktadır.

## 4. Mevcut İşlevler

- Streamlit başlangıç ekranı başlık ve geliştirme aşaması mesajı gösterir.
- CV dosyası metin çıkarma modülü PDF ve DOCX biçimlerini işler; dosya uzantısı ile gerçek biçimin uyuşmasını kontrol eder.
- PDF metin çıkarma OCR kullanmaz; metin içermeyen PDF'ler için anlaşılır hata verir.
- Kişisel veri maskeleme modülü mevcut desenleriyle TCKN, telefon, e-posta ve TR IBAN adaylarını maskeleyebilir. İsim veya adresin maskelendiği iddia edilmemektedir.
- Pydantic v2 CV modeli, eğitim, iş deneyimi, beceri, proje, sertifika ve yabancı dil alanlarını yapılandırılmış biçimde temsil eder.
- Otomatik testler dosya metin çıkarımı, kişisel veri maskeleme ve CV modeli doğrulaması gibi modülleri kapsar.

## 5. Kurulum Adımları

Kurulum için macOS'ta Python 3.12 ve Terminal kullanın. Proje kök dizininde:

```bash
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

İlk komut Python sürümünü kontrol eder. İkinci ve üçüncü komutlar sanal ortamı oluşturup etkinleştirir. Son komut, `requirements.txt` içindeki bağımlılıkları yükler.

## 6. Çalıştırma Adımları

Sanal ortam etkin durumdayken proje kök dizininde:

```bash
streamlit run app/main.py
```

Mevcut uygulama geliştirme aşaması ekranını açar. CV yükleme, ilan değerlendirme veya öneri üretme iş akışı henüz arayüze bağlanmamıştır. Uygulamayı durdurmak için Terminal'de `Ctrl+C` kullanın.

## 7. Test Komutları

Sanal ortam etkin durumdayken tüm otomatik testleri çalıştırmak için:

```bash
pytest -q
```

Bu belge belirli bir çalıştırmaya ait test sonucu bildirmez. GitHub Actions iş akışı da push ve pull request olaylarında aynı pytest komutunu çalıştıracak şekilde yapılandırılmıştır.

## 8. Mevcut Sınırlamalar

- Streamlit arayüzü yalnızca başlangıç ekranıdır; CV yükleme ve analiz akışı yoktur.
- CV/ilan uyum skoru, gerekçeli karşılaştırma ve CV önerileri henüz uygulanmamıştır.
- LLM entegrasyonu, RAG, Qdrant ilan araması, gömme modeli, izleme ve çevrimiçi yayın mevcut uygulamada doğrulanmamıştır.
- Kişisel veri maskeleme yalnızca TCKN, telefon, e-posta ve TR IBAN desenlerini kapsar; isim ve adres için maskeleme garantisi yoktur.
- PDF metin çıkarımı taranmış belgeler için OCR yapmaz.
- `requirements.txt` içindeki bağımlılık sürümleri sabitlenmemiştir.
- Çalışma kopyasında bulunan `core/cv_yapilandir.py` ve `tests/test_cv_yapilandir.py` dosyaları Git tarafından izlenmiyor. Bu nedenle temiz klondan gelen teslimde mevcut oldukları varsayılmamalıdır.
