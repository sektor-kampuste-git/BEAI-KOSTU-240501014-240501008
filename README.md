# BEAI-KOSTU-240501014-240501008
# Yapay Zeka Destekli CV Asistanı

> ⚠️ **Taslak:** Bu README, Bulut Bilişim ve Yapay Zeka Teknolojileri dersi final projesinin ilk taslağıdır. Proje geliştirme aşamasındadır. Demo bağlantısı, eval sonuçları, maliyet tablosu ve diğer bölümler ilerledikçe eklenecektir.

Türkçe CV'yi iş ilanlarıyla eşleştiren, gerekçeli uyum skoru veren ve CV'yi ilana göre iyileştirme önerileri sunan bir yapay zeka uygulaması. Son kararı her zaman kullanıcı verir.

## Problem

Adaylar her ilan için CV'lerini elle uyarlamak zorunda kalıyor. Bu süreç zaman alıyor; CV uyarlanmadan yapılan başvurularda ise ilanla uyum zayıf kalabiliyor.

## Çözüm

1. Kullanıcı CV'sini yükler.
2. Sistem kişisel verileri maskeler ve CV'yi yapılandırılmış hale getirir.
3. Türkçe ilan derleminde RAG ile uygun ilanları arar veya kullanıcının yapıştırdığı ilanı değerlendirir.
4. Uyum skorunu kaynak göstererek, güçlü yönler ve eksiklerle birlikte sunar.
5. Uyum %60 ve üzerindeyse CV önerileri ve başvuru paketi hazırlar.
6. Kullanıcı önerileri inceler; onaylar, düzeltir veya reddeder. Başvuruyu kendisi gönderir.

## Nasıl Çalışır? Bir Örnek

1. Ayşe, "Junior Veri Analisti" ilanına başvurmak istiyor ve CV'sini yüklüyor.
2. Sistem adını, telefonunu ve e-postasını maskeliyor. CV'yi eğitim, deneyim, beceriler ve projeler başlıklarına ayırıyor.
3. Sistem ilanı okuyor ve gereksinimleri çıkarıyor: SQL, Python, Power BI, İngilizce.
4. Sonuç: **Uyum skoru %72.**
   - **Güçlü yönler:** SQL ve Python deneyimi var. İlandaki "SQL ile veri sorgulama" maddesine karşılık geliyor.
   - **Eksikler:** CV'de Power BI geçmiyor.
5. Skor %60'ın üzerinde olduğu için sistem öneriler hazırlıyor. Örneğin: "Excel raporlama projenizi Power BI'a benzer bir görselleştirme deneyimi olarak öne çıkarın." Sistem CV'ye olmayan bir beceri **eklemez**.
6. Ayşe bir öneriyi kabul ediyor, birini düzeltiyor, birini reddediyor. Başvuru paketini indirip başvuruyu kendisi yapıyor.

## Teknik Yapı

| Katman | Teknoloji |
|---|---|
| Arayüz | Streamlit |
| Tipli çıktılar | Pydantic |
| Getirme (RAG) | Qdrant |
| Model sağlayıcıları | OpenRouter, Gemini (`base_url`, `api_key` ve `model` ortam değişkenlerinden okunur) |
| Yayın | Streamlit Community Cloud (sıfır maliyet) |

## Ölçüm (Plan)

- En az 30 vakalık eval seti (en az 5'i zorlayıcı)
- En az 8 saldırılık red team testi
- CI'da otomatik çalışan eval
- İstek başına ve aylık maliyet ölçümü

## Risk ve Yönetişim

- **Öneri üretir, insan karar verir:** İK yüksek riskli bir alan olduğu için sistem yalnızca öneri sunar.
- Sistem işveren adına aday elemez ve kullanıcı adına otomatik başvuru yapmaz.
- **KVKK:** Kişisel veriler işlenmeden önce maskelenir ve CV'ler kalıcı olarak saklanmaz.
- Geliştirme ve testlerde yalnızca sentetik CV'ler kullanılır.

## Durum

- [x] Kullanım senaryosu ve proje fikri
- [ ] En küçük çalışan sürüm (yerelde)
- [ ] Canlı demo bağlantısı
- [ ] Eval seti ve sonuçları
- [ ] Red team raporu
- [ ] Maliyet tablosu
- [ ] Mimari diyagramı
- [ ] Kurulum adımları ve `.env.example`
- [ ] EU AI Act sınıflandırması, model kartı ve kullanım senaryosu belgeleri
- [ ] AI kullanımı bölümü
- [ ] Sınırlar ve lisans önce maskelenir ve CV'ler kalıcı olarak saklanmaz.
- Geliştirme ve testlerde yalnızca sentetik CV'ler kullanılır.
