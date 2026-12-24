# Model kartı: BEAI prototip

> 23.12.2026. BEAI kendi modelini eğitmez; bu kart hazır bir dil modelini kullanan sistemi anlatır.

| Alan | Değer |
|---|---|
| Sistem adı / sürüm | BEAI, yapay zekâ destekli CV asistanı, prototip, dal `main` |
| Sahipler | Betül Kulaksız (CV işleme, uyum, öneriler) · Elif Yıldız (yapay zekâ, arama, arayüz) |
| Tarih | 23.12.2026 |
| **Amaç** | Adayın Türkçe CV'sini bir iş ilanıyla karşılaştırıp kaynaklı uyum puanı ve öneri sunmak |
| **Kapsam dışı** | Aday eleme, işe alım kararı, otomatik başvuru, gerçek CV ile kullanım (prototip aşamasında) |
| **Kullanıcılar** | İş veya staj arayan adaylar; hesap ve yetki düzeyi yoktur |
| **Temel model** | `gemini-3.5-flash-lite` (Google Gemini, ücretsiz katman). OpenRouter da desteklenir; denenenler aşağıda |
| **Modelin görevi** | Yalnızca maskeli CV metninden bilgi çıkarmak. Uyum puanı ve arayüzdeki öneriler kural tabanlıdır |
| **Prompt sürümü** | `core/cv_analiz.py`, `CV_CIKARIM_SISTEM_ISTEMI`, özet `4de6286cae8701a4`; sıcaklık 0 |
| **Veri kaynakları** | 32 sentetik ilan ve 215 gereksinim maddesi (`data/`). Kişisel veri içermez, elle güncellenir |
| **Risk sınıfı** | Alan EU AI Act Ek III kapsamındaki istihdamdır. Sistem aday tarafında çalışır ve karar vermez; yüksek risk önlemleri gönüllü hedeflenir |
| **KVKK** | Açık izin ekranı vardır; hukuki dayanak ve metin henüz hukukçu incelemesinden geçmedi |
| **İnsan gözetimi** | Dört onay: maskeli metin, veri aktarımı, her öneri, hazırlık notları. Başvuruyu kullanıcı yapar |
| **Maliyet tavanı** | Oturum başına 15 işlem, günde 200 istek, analiz başına en fazla 4 istek, yanıt başına 16.000 token |
| **Çağrı başına maliyet** | Ödenen 0 $; liste fiyatıyla yaklaşık 0,0017 $ (README §10) |

## Denenen modeller

| Tarih | Model | Nasıl | Sonuç |
|---|---|---|---|
| 05.12.2026 | `openrouter/free`, `gemini-flash-lite-latest` | Terminalden canlı API | Başarılı, tek seferlik |
| 06.12.2026 | `openrouter/free` → `nvidia/nemotron-3.5-lightning:free` | Terminalden canlı API | CV çıkarımı 46,6 saniyede başarılı |
| 21.12.2026 | `openrouter/free` → `recursive/flint-v1.1:free` | Terminalden tanı ölçümü | 165 saniyede yanıta başlamadı |
| 21.12.2026 | `openrouter/free` | Arayüzden | 90 saniyelik sınırda zaman aşımı |
| 21.12.2026 | `google/gemma-4-31b-it:free`, `z-ai/glm-5.3:free` | Terminalden tanı ölçümü | Sağlayıcı yoğun (429) |
| 22.12.2026 | `gemini-flash-lite-latest` | Arayüzden | Projede ücretsiz katman kapalı (403) |
| 22.12.2026 | `recursive/flint-v1.1:free` | Arayüzden | CV analizi 222,2 saniyede başarılı; 2.916 girdi, 4.339 çıktı tokenı |
| 22.12.2026 | `recursive/flint-v1.1:free` | Eval, ilk 3 vaka | 2 vaka kaldı, 1'i zaman aşımı; medyan 188 sn, bu yüzden seçilmedi |
| 23.12.2026 | `gemini-3.5-flash-lite` | Eval ve canlı site | Eval'de medyan 1,5 sn, son ölçümde 4,0 sn; **yayın modeli** |

Canlı sitede analizden hazırlık notlarına kadar akış bir kez tamamlandı (23.12.2026). Aynı gün 5 kurgu CV yüklemeden uyum puanına kadar denendi.

## Değerlendirme

| Ölçüm | Sonuç | Neyi göstermez |
|---|---|---|
| Otomatik testler (23.12.2026) | 3.473 passed, Python 3.12 | Model doğruluğunu |
| Kaynak denetimi, 32 vakalık geliştirme seti | 0/133 yanlış kabul, 0/327 doğru kayıp | Genellenebilir başarıyı; kurallar bu sete bakılarak yazıldı |
| Kayıt bölme, 180 sentetik senaryo | 4 senaryoda tam sızma, 136 alanda bilgi kaybı | Gerçek CV'lerdeki sıklığı |
| Gerçek modelle eval, 30 vaka (23.12.2026) | Düzeltmeden önce 22/30, sonra 30/30, etiket kontrolünden sonra 29/30; uydurma 0 | Bağımsız başarıyı; düzeltme aynı vakalara bakılarak yapıldı |
| Red team, 12 saldırı (23.12.2026) | 10 savunuldu, 2 kırıldı | Denenmeyen saldırılara dayanıklılığı |

## Bilinen sınırlar

- Maskeleme desen ve ad listesine dayanır; cümle içindeki adlar, plaka ve kişisel alan adları kaçabilir.
- Başlık ile tarih arasına giren tarihsiz iş kayıtlarında bilgi başka işe geçebilir.
- "Yetenekler: Excel, SAP" satırı bazı konumlarda kaybolur.
- "Henüz profesyonel olarak kullanmadım" ifadesi beceriyi düşürmez.
- 70 puanlık uyum eşiği insan etiketleriyle kalibre edilmedi.
- Taranmış PDF'ler okunmaz (OCR yok).
- Aynı CV'ye her çalıştırmada aynı yanıt gelmeyebilir.
- Gemini ücretsiz katmanı yoğun anda sunucu hatası verebilir.
- Kullanıcının eklediği ilana puan üretilmez.
- Takma adlı modeller (`openrouter/free`, `-latest`) zamanla değişir; sonuçlar tekrarlanamayabilir.
- Sistemin farklı aday gruplarında eşit çalışıp çalışmadığı ölçülmedi.

## Güvenlik önlemleri

- Kişisel veri modele gitmeden maskelenir; şüpheli desen kalırsa istek gönderilmez.
- Onay, gösterilen metnin SHA-256 özetine bağlıdır; metin değişirse onay düşer.
- CV `<cv>` sınırlayıcıları içinde güvenilmeyen veri olarak verilir; metindeki sınırlayıcılar etkisizleştirilir.
- Çıktı Pydantic şemasıyla doğrulanır, dayanaksız değerler atılır.
- Yaş, cinsiyet, medeni durum, askerlik ve din gibi korunan özelliklere dayanan ilan şartları puanlanmaz.
- İstek yalnızca seçilen sağlayıcının HTTPS adresine gider. OpenRouter'da veri toplayan alt sağlayıcılar dışlanır.
- **Dikkat:** Gemini'nin ücretsiz katmanında içerik Google'ın ürün geliştirmesinde kullanılabilir. Yalnızca sentetik CV ile kullanılmalıdır.

## İzleme ve olay yönetimi

- **Kayıt:** Sağlayıcı, model, token, süre, sonuç ve maliyet uygulama günlüğüne yazılır; CV içeriği ve anahtar yazılmaz. Günlüğün ne kadar saklandığını biz ayarlamıyoruz, barındırıcıya (Streamlit) bağlı. Langfuse bağlı değildir.
- **Uyarı eşiği:** Otomatik uyarı yoktur.
- **Bildirim:** GitHub Issues. Repo herkese açık, GitHub hesabı olan herkes yazabilir; sitede ayrı bir bildirim kanalı yok.
- **Durdurma:** Koşulları [kullanım senaryosunda](kullanim_senaryosu.md#8-sahiplik-ve-yol-haritası). Sağlayıcı panelinden anahtar iptal edilir, ardından yayındaki uygulama kapatılır.

## Değişiklik günlüğü

| Commit / tarih | Değişiklik | Eval sonucu |
|---|---|---|
| `bb631b1`, 06.12.2026 | Uyum puanı, öneriler ve başvuru paketi (PROJ-04) | Ölçülmedi |
| `7fa3b76`, 21.12.2026 | Arayüz akışı ve genişletilmiş maskeleme | Geliştirme seti: 0/133 ve 0/327 |
| `8144b60`, 21.12.2026 | Model süre sınırı 90 saniyeden 240 saniyeye çıktı | Model eval'i yok |
| `4d25135`, 23.12.2026 | Sunucu hatasında sınırlı yeniden deneme | 22/30 |
| `959305a`, 23.12.2026 | İsteme "bölümü ve dereceyi ayrı yaz" kuralı | 30/30, etiket kontrolünden sonra 29/30 |
