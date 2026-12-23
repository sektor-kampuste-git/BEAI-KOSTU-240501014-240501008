# Kullanım senaryosu özeti: BEAI, Yapay Zekâ Destekli CV Asistanı

> 23.12.2026. Hazırlayanlar: Betül Kulaksız, Elif Yıldız.

## 1. Problem

- **Kim, ne sıklıkla:** İş veya staj arayan adaylar, her başvurudan önce. Kaç kişinin ne sıklıkla başvurduğunu ölçmedik.
- **Bugün nasıl yapılıyor:** Aday ilanı okur, şartları CV'siyle elle karşılaştırır ve CV'sinde neyi öne çıkaracağına kendisi karar verir. Bir kurgu CV'yi backend ilanıyla iki kişi elle karşılaştırdık, ikimizde de 8 dakika sürdü.
- **En büyük acı:** Tutarsızlık. Aday hangi şartı karşıladığını ve CV'sinin bunu gösterip göstermediğini net göremez. Genel amaçlı bir sohbet aracı da CV'de olmayan bir beceriyi ekleyebilir.

## 2. Çözüm

**Aday CV'sini yükler → sistem kişisel verileri maskeler, CV'yi yapılandırır, ilanla karşılaştırıp kaynaklı bir uyum puanı ve öneriler üretir → aday her öneriyi kabul veya reddeder, başvuruyu kendisi yapar.**

| Adım | Yöntem |
|---|---|
| Maskeleme, ilan arama, uyum puanı, öneriler | Kural tabanlı; model kullanılmaz |
| CV'den bilgi çıkarma | Dil modeli |

Model çıktısı tiplidir (`core/cv_model.py`): iş deneyimi, eğitim, beceri, proje, sertifika, dil. Metinde dayanağı bulunmayan değerler atılır ve kullanıcıya bildirilir.

**Kapsam dışı:** otomatik başvuru, işveren adına aday eleme, işe alım kararı.

## 3. Veri

| Veri | Kaynak | Kişisel veri |
|---|---|---|
| CV | Kullanıcının yüklediği PDF veya DOCX | Var; modele yalnızca maskeli ve onaylı metin gider |
| İlanlar | 32 sentetik Türkçe ilan (`data/ilanlar.json`) | Yok |
| Kullanıcının eklediği ilan | Kullanıcı yapıştırır, iletişim bilgileri maskelenir | Olabilir; modele gönderilmez |

Ham dosya ve ham metin saklanmaz. Maskeli metin ve sonuçlar oturum belleğinde durur. Veritabanı ve kullanıcı hesabı yoktur.

## 4. Model ve mimari

- **Model:** `gemini-3.5-flash-lite`. Sağlayıcı, model ve anahtar ortam değişkenlerinden okunur; kod değişmeden değiştirilebilir.
- **Kademe:** Tek model çağrısı CV çıkarımındadır. Kalan adımlar kurallarla çalıştığı için ikinci bir model gerekmez.
- **RAG:** Arayüzde Türkçe kelime tabanlı arama ve kaynak atfı. Hibrit arama modül düzeyinde hazırdır.
- **Sınırlar:** Oturum başına 15 işlem, günlük toplam 200 istek, analiz başına en fazla 4 istek, yanıt başına en fazla 16.000 token, işlem başına en fazla 240 saniye.

## 5. Maliyet ve getiri

30 vakalık eval'de analiz başına ortalama 3.111 girdi ve 321 çıktı tokenı ölçüldü (23.12.2026). `gemini-3.5-flash-lite` liste fiyatıyla (1 milyon token için 0,30 $ girdi, 2,50 $ çıktı):

| Kalem | Tahmin |
|---|---|
| Analiz başına | yaklaşık 0,0017 $ |
| 1.000 kullanıcı/ay, kişi başı 1 analiz | yaklaşık 1,74 $ |
| Barındırma (Streamlit Community Cloud) | 0 $ |

Ücretsiz katmanı kullandığımız için şu an para ödemiyoruz. Eval'deki CV'ler kısa, uzun bir CV daha pahalıya gelir.

**Getiri:** Adayın kazancı zamandır.

| | Süre |
|---|---|
| Elle karşılaştırma (iki deneme) | 8 dakika |
| BEAI ile, yüklemeden hazırlık notlarına kadar (tek ekran kaydı) | yaklaşık 70 saniye |
| Başvuru başına kazanç | yaklaşık 7 dakika |

Bu kaba bir tahmin. Elle yalnızca iki deneme yaptık, ekran kaydında da maskeli metni hızlı geçtik. Metni dikkatle okuyan birinde kazanç azalır. BEAI ücretsiz olduğu ve gelir getirmediği için geri ödeme süresi hesaplamadık.

## 6. Değerlendirme

- **Hazır:** 3.472 otomatik test. Kaynak denetimi için 32 vakalık geliştirme seti: 0/133 yanlış kabul, 0/327 doğru kayıp. Bu set kurallar yazılırken kullanıldı ve **modelin doğruluğunu ölçmez** (`evals/README.md`).
- **Gerçek modelle (23.12.2026):** 30 vakanın düzeltmeden önce 22'si, düzeltmeden sonra 30'u geçti. Etiketleri kontrol edip denetimi sıkılaştırınca 29'u geçti. Hiçbirinde uydurma çıkmadı. 12 saldırının 10'u savunuldu, 2'si kırıldı. Düzeltmeyi aynı vakalara bakarak yaptığımız için bu bağımsız bir ölçüm değil.
- **Kabul eşiği:** Vakaların en az %90'ı geçer ve uydurma 0 olur. Son ölçüm bu eşiği geçti (%97, uydurma 0). Kişisel veri için ayrı ölçüt red team: iki saldırı kırıldığı için gerçek CV'ye izin vermiyoruz.
- **İzleme:** Her model isteğinin sağlayıcısı, modeli, token sayısı, süresi, sonucu ve maliyeti günlüğe yazılır. Günlükte CV içeriği bulunmaz.

## 7. Risk, yönetişim ve hukuk

- **EU AI Act:** İşe alım ve istihdamla ilgili sistemler Ek III'te yüksek riskli sayılır. BEAI aday tarafında çalışır; kimseyi elemez ve işverene karar vermez. Yine de alan İK olduğu için yüksek risk önlemleri gönüllü olarak hedeflenir. Ek III yükümlülüklerinin başlangıcı 2 Aralık 2027'ye ertelendi.
- **KVKK:** Amaç CV'nin yapılandırılmasıdır. Aktarımdan önce bilgilendirme gösterilir ve açık izin istenir; izin geri çekilebilir. Veri yurt dışında işlenebilir. Metin taslaktır, **hukuki incelemesi yapılmadı**.
- **İnsan onayı:** Dört nokta vardır: maskeli metin, veri aktarımı, her öneri, hazırlık notları taslağı.
- **Prompt injection:** CV güvenilmeyen veri olarak sınırlanır, çıktı şemaya zorlanır, her değer kaynak metinle karşılaştırılır. Sistemin e-posta veya başvuru gönderen bir aracı yoktur.
- **Bilinen açık:** Maskeleme tam anonimleştirme sağlamaz. Bu yüzden prototipte gerçek CV kullanılmamalıdır.
- **Denetim izi:** Yalnızca teknik kullanım kaydı tutulur. Hesap olmadığı için kişi bazlı iz yoktur.
- **Model kartı:** [model_karti.md](model_karti.md)

## 8. Sahiplik ve yol haritası

- **Sahipler:** Betül Kulaksız (CV işleme, maskeleme, uyum ve öneriler), Elif Yıldız (yapay zekâ, arama, arayüz ve yayın). Dersten sonra ayda 2 saat ayırıp projeyi geliştirmeyi planlıyoruz.
- **Pilot önerisi:** 1. hafta yeni vakalar; 2. hafta 5 gönüllüyle sentetik CV denemesi; 3. hafta süre ve öneri kalitesi ölçümü.
- **Başarı kriteri:** 6. bölümdeki eşik ve elle karşılaştırmaya göre ölçülmüş zaman kazancı.
- **Durdurma kriteri:** Gerçek bir kişinin verisi sızarsa, CV'de olmayan bir beceri önerilirse veya günlük istek sınırı sürekli dolarsa siteyi kapatırız.

## 9. Prototip

- **Uygulama:** `app/main.py`, Streamlit. Canlı sitede sentetik CV ve gerçek modelle uçtan uca çalıştı (23.12.2026).
- **Canlı URL:** https://beai-cv-asistani.streamlit.app

![Kurgu bir CV için uyum puanı ekranı](gorseller/uyum_puani.png)
