# BEAI – Proje Teslim Belgesi

## 1. Takım

Issue sorumlulukları aşağıdaki şekilde belirlenmiştir. Atama, ilgili işin tamamlandığını veya bireysel katkının doğrulandığını göstermez.

| Üye | Kurum / numara | GitHub | Atanmış alanlar |
|---|---|---|---|
| Betül Kulaksız | KOSTÜ / 240501014 | [@betulkulaksizz](https://github.com/betulkulaksizz) | PROJ-02 (#23), PROJ-04 (#25) |
| Elif Yıldız | KOSTÜ / 240501008 | [@elifyldz0](https://github.com/elifyldz0) | PROJ-03 (#24), PROJ-05 (#26) |

PROJ-01 (#22), PROJ-06 (#27) ve PROJ-07 (#28) ortak sorumluluk alanlarıdır.

## 2. Proje

- **Proje:** BEAI – Yapay Zekâ Destekli CV Asistanı
- **Repo:** BEAI-KOSTU-240501014-240501008
- **Durum:** Geliştirme aşamasında; prototip kısmen hazır.
- **Canlı demo:** —
- **2 dakikadan kısa video:** —
- **CI:** GitHub Actions yapılandırması Python 3.12 ile pytest çalıştırır. Son CI çalıştırmasının sonucu burada doğrulanmadı.

Projenin hedefi, adayın Türkçe CV'sini iş ilanıyla karşılaştırıp destekleyici bilgi ve öneriler sunmaktır. Mevcut Streamlit ekranı başlangıç ekranıyla sınırlıdır; otomatik karar veya başvuru işlevi yoktur.

Kurulum, çalıştırma ve test yönergeleri için README.md dosyasındaki [7. Kurulum ve çalıştırma](README.md#7-kurulum-ve-çalıştırma) bölümüne bakın.

## 3. Zorunlu bileşenler ve kanıtları

| Bileşen | Durum | Kanıt | Açıklama |
|---|---|---|---|
| Streamlit prototipi | Kısmen hazır | app/main.py | Başlangıç ekranı; CV iş akışı yok |
| Yapılandırılmış CV modeli | Hazır modül | core/cv_model.py, tests/test_cv_model.py | Pydantic v2 modeli ve güvenli doğrulama API'si |
| PDF/DOCX metin çıkarma | Hazır modül | core/cv_metin.py, tests/test_cv_metin.py | Bellekte işler; PDF için OCR yok |
| Kişisel veri maskeleme | Hazır modül | core/kisisel_veri.py, tests/test_kisisel_veri.py | TCKN, telefon, e-posta ve TR IBAN adayları |
| LLM ve ilan gereksinimi çıkarımı | Planlandı | — | Uygulama kodunda model çağrısı yok |
| RAG/ilan arama | Planlandı | — | İzlenen eval veya ilan veri kümesi yok |
| Uyum skoru ve CV önerileri | Planlandı | — | Uçtan uca özellik yok |
| Sürekli entegrasyon | Yapılandırıldı | .github/workflows/ci.yml | Python 3.12 ve pytest -q; son CI sonucu — |

Yalnızca Git tarafından izlenen dosyalar kanıt olarak listelenmiştir.

## 4. Değerlendirme sonuçları

Depoda eval veri kümesi, red-team sonucu veya ölçülmüş başarı metriği bulunmuyor. Bu nedenle sonuç alanları boş bırakılmıştır.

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

- Maskeleme kapsamı TCKN, telefon, e-posta ve TR IBAN adaylarıyla sınırlıdır. İsim ve adres maskelenmez; desenler resmi doğrulama yapmaz.
- CV dosyasından metin çıkarma yardımcıları bellekte işler; Streamlit arayüzü henüz CV kabul etmediği için uçtan uca saklama/silme davranışı doğrulanmış değildir.
- CV doğrulama hatalarında uygulama katmanında cv_yapisi_dogrula() veya guvenli_model_dogrula() kullanılmalıdır. Ham Pydantic ValidationError.errors()/json() çıktıları input içerebilir.
- KVKK uyum beyanı, kullanıcı aydınlatma metni veya saklama politikası için tamamlanmış uygulama kanıtı yoktur.
- İnsan incelemesi ürün hedefidir; onay arayüzü henüz yoktur. Sistem otomatik başvuru yapmaz.

## 7. AI kullanımı (ders kuralı)

Uygulama şu anda LLM veya başka bir harici model çağrısı yapmıyor. requirements.txt dosyasındaki AI paketleri entegrasyon kanıtı değildir.

Ders kapsamında kullanılan geliştirme AI araçları ve ekip katkıları hakkında doğrulanmış beyan bulunmadığından bu alan **—** bırakılmıştır. Dersin AI kullanım kuralına ilişkin ekip beyanı ve gerekli açıklama teslim öncesi eklenmelidir.

## 8. Bilinen eksikler ve sonraki adım

1. LLM/RAG/ilan analizi ve Streamlit kullanıcı akışı henüz tamamlanmadı.
2. Eval, red-team ve maliyet ölçümleri henüz yapılmadı.
3. İsim ve adres maskelemesi yok; TCKN deseninde yanlış pozitif riski bulunuyor.
