# Replik

Replik, videodaki konuşmayı Faster-Whisper `large-v3-turbo` ile yazıya döken Türkçe bir masaüstü uygulamasıdır. PySide6 önizlemeyi ve düzenlemeyi, FFmpeg ses hazırlamayı ve altyazıyı videoya gömmeyi üstlenir. Altyazı oluşturmak için hesap, API anahtarı veya sunucu gerekmez.

## Windows'ta başlatma

**Replik.bat** dosyasına çift tıklayın. Bir video dosyasını bu başlatıcının üzerine de sürükleyebilirsiniz. Bu bilgisayarda proje klasöründeki sanal ortam ve model kullanılır.

1. **Video aç** ile videoyu seçin veya pencereye sürükleyin.
2. **Konuşma dili** ve **Donanım** seçeneklerini belirleyin. İkisini de otomatik bırakabilirsiniz. **Altyazı oluştur** düğmesine basın.
3. Bir altyazıya tıklayarak videoda o ana gidin. Sağ altta metni ve başlangıç/bitiş zamanlarını düzenleyin. Örneğin `00:01:05.250` bir dakika, beş saniye ve 250 milisaniyedir. Satırların zamanları çakışamaz.
4. **Altyazı stili** panelinden yazı tipini, boyutunu, rengi, kalınlığı, konturu ve dokuz konumdan birini seçin. Stil tüm satırlara uygulanır. Boyut, videonun çözünürlüğüne göre ölçeklenir.
5. **Kaydet** ile SRT ve JSON dosyalarını birlikte güncelleyin. **Dışa aktar → Altyazılı video · MP4** ile videoyu kaydedin. Bu işlem ekranda görünür altyazıyı görüntüye kalıcı olarak işler. Orijinal videonuz korunur.

Altyazılar başlığındaki **+** düğmesi oynatma konumuna, doluysa geçerli satırın sonrasındaki boşluğa yeni satır ekler. Çöp kutusu seçili satırı siler. Aşağı ok simgesi açık videoya bir SRT veya JSON dosyası yükler. Ses kanalı olmayan videolara da bu yollarla altyazı eklenebilir.

| Kısayol | İşlem |
| --- | --- |
| Ctrl+O | Video aç |
| Ctrl+S | SRT ve JSON dosyalarını birlikte kaydet |
| Ctrl+E | Altyazılı MP4 oluştur |

## Çeviri API’sini bağlama (isteğe bağlı)

Çeviri için OpenAI uyumlu `POST /chat/completions` isteklerini destekleyen ve JSON biçiminde yanıt üretebilen bir sohbet modeli gerekir.

1. Üst çubuktaki **Çeviri API’si** düğmesine tıklayın. Video açmanız gerekmez.
2. OpenAI uyumlu hizmetinizin **API temel adresi**ni (örneğin `https://api.example.com/v1`) ve **API anahtarı**nı girin. Adrese `/models` veya `/chat/completions` eklemeyin. Yerel sunucularda (`localhost`, `127.0.0.1`, `[::1]`) HTTP kullanabilir ve anahtarı boş bırakabilirsiniz.
3. **Bağlantıyı test et** ile model listesini alın ve bir model seçin. Bu işlem yalnızca `GET /models` isteği gönderir. Hizmetin model listeleme desteği yoksa model kimliğini elle girip testi atlayabilirsiniz.
4. **Kaydet** düğmesine basın. Adres, model ve anahtar Windows Kimlik Bilgisi Yöneticisi’nde `Replik/TranslationAPI` adıyla saklanır. Ayarları kaldırmak için aynı pencereden **Kaydı sil** seçeneğini kullanın.

Kaydetmek veya altyazı oluşturmak çeviri API’sine istek göndermez. Bağlantı testi video, ses ya da altyazı içeriği göndermez ve modelin metin üretme yetkisini sınamaz.

## Altyazıyı çevirme

1. Bir video açıp altyazı oluşturun veya SRT ya da JSON dosyası yükleyin. Elle yazdığınız altyazıları da çevirebilirsiniz.
2. **Altyazıyı çevir** düğmesine basın. Kayıtlı bağlantı yoksa açılan pencerede API ayarlarını kaydedip düğmeye tekrar basın.
3. **Hedef dil** seçin, hizmet adresini ve modeli kontrol edin. **Çeviriyi başlat** ile seçili sürümün güncel metnini bu hizmete gönderin. Kaynak dili model belirler.
4. Çeviri tamamlandığında Replik zaman kodlarını korur ve ayrı dosyalara kaydeder. Örneğin Türkçe çeviri için `Altyazılar/film/film.tr.srt` ve `film.tr.json` oluşturur. Bu adlar kullanılıyorsa yeni dosyaları numaralandırır.
5. Altyazı listesinin üzerindeki menüden **Orijinal** ile çeviriler arasında geçiş yapın. Düzenleme, **Kaydet** ve **Dışa aktar** seçili sürüme uygulanır. Çeviriyi videoya gömmek için ilgili sürümü seçip **Dışa aktar → Altyazılı video · MP4** seçeneğini kullanın.

Sürümler aynı oturumda ayrı tutulur. Yanında **•** bulunan sürümlerde kaydedilmemiş değişiklikler vardır. Otomatik çeviri kaydı, kaynak metindeki düzenlemeleri kaydetmez. Daha sonra bir sürümle çalışmak için videoyu açıp ilgili JSON dosyasını yükleyin.

Çeviri hizmetine video, ses, dosya adı ve zaman kodları gönderilmez. Replik metinleri satır numaralarıyla en fazla 20 satırlık gruplar halinde gönderir. Bağlam için önceki grubun son iki satırını ve çevirilerini de ekler. Sağlayıcı kullanım ücreti alabilir. **İptal** yeni istekleri durdurur. Önceden gönderilmiş metinleri geri çekmez. İptalde veya geçersiz yanıtta kısmi çeviri kaydedilmez.

## Dosyalar ve zamanlama

- Otomatik kayıt, **Kaydet** ve **Ctrl+S** proje içindeki `Altyazılar` klasörünü kullanır. Örneğin `film.mp4` için `Altyazılar/film/film.srt` ve `Altyazılar/film/film.json` oluşturulur. Alt çubuktaki **Klasörü aç** düğmesiyle bu dosyalara ulaşabilirsiniz.
- Aynı oturumda **Kaydet** mevcut dosya çiftini günceller. Yeni bir çözümlemede veya içe aktarılan altyazıyı ilk kez kaydederken adlardan biri doluysa ilk boş çift kullanılır, örneğin `film (2).srt` ve `film (2).json`. Farklı bir hedef seçmek için **Dışa aktar** menüsünü kullanın.
- SRT, UTF-8 metin ve milisaniyeli zamanları tutar. JSON içinde `segments` dizisinin her öğesi `id`, saniye cinsinden `start` ve `end`, ayrıca `text` içerir. `style` yazı görünümünü saklar. Daha sonra düzenlemeye devam etmek için videoyu açıp JSON'u içe aktarın.
- İlk ses kanalı kullanılır. FFmpeg sesi 16 kHz tek kanallı PCM biçimine dönüştürür. Whisper sözcük zamanlarını kullanır. Sessizlikler ve uzun konuşma bölümleri için altyazılar ayrı satırlara bölünür. Otomatik tanıma ve zamanlama tahminidir. Özellikle gürültülü kayıtlarda metni ve sınırları kontrol edin.
- MP4 çıkışında H.264 ve varsa AAC ses kullanılır. FFmpeg'in ASS filtresi saniyenin yüzde biri hassasiyetinde çalışır. Görünür değişiklikler videonun kare zamanlarına denk gelir. Qt ve libass yazı çiziminde küçük farklar gösterebilir.
- İşlemleri alt çubuktaki **İptal** ile durdurabilirsiniz. Geçici ses ve kodlama dosyaları işlem sonunda temizlenir.

## Başka bir Windows bilgisayarında kurulum

1. 64 bit Python 3.12 ve `ffmpeg.exe`, `ffprobe.exe`, `ass` (libass) filtresi ve `libx264` içeren bir FFmpeg dağıtımı kurun. FFmpeg'in `bin` klasörünü PATH'e ekleyin.
2. **Kurulum.bat** dosyasını çalıştırın. Başlatıcı, sanal ortam yoksa bu kurulumu kendisi çağırır. Kurulum `uv` varsa onu, aksi durumda `pip` kullanır.
3. Kurulumda Python bağımlılıkları ve Hugging Face'deki `mobiuslabsgmbh/faster-whisper-large-v3-turbo` model dosyaları (yaklaşık 1,6 GB) indirilir. NVIDIA kütüphaneleri ek alan ve indirme gerektirir. Mevcut `.venv` klasörünü başka bir bilgisayara taşımayın. Modeli yeniden indirmemek için `models/large-v3-turbo` klasörünü kopyalayabilirsiniz.

Kurulum tamamlanınca konuşma tanıma, düzenleme ve dışa aktarma çevrimdışı çalışır. Uzak bir API ile çeviri için internet bağlantısı gerekir. Model dosyaları eksikse uygulama ilk çözümlemeden önce bunları indirmeye çalışır. Başka bir yerel model klasörü için `REPLIK_MODEL` ortam değişkenini tam klasör yoluna ayarlayın. Klasör `model.bin`, `config.json`, `preprocessor_config.json`, `tokenizer.json` ve `vocabulary.json` içermelidir.

### Donanım

- **Otomatik** önce NVIDIA GPU kullanmayı dener. Konuşma tanıma ve kodlama için ayrı ayrı CPU'ya geçebilir.
- **GPU · CUDA** konuşma tanıma için CUDA, MP4 kodlama için NVENC kullanır. Uyumlu bir NVIDIA sürücüsü ve kodlama için `h264_nvenc` destekli FFmpeg gerekir. Kurulum `nvidia-smi` bulduğunda CUDA 12 ve cuDNN 9 kütüphanelerini sanal ortama kurar. Gerekirse `.\Kurulum.bat gpu` çalıştırın.
- **CPU** tanımada INT8, kodlamada libx264 kullanır. NVIDIA bağımlılıkları olmadan kurmak için `.\Kurulum.bat cpu` çalıştırın.

### Geliştirme ve test

PowerShell üzerinden proje klasöründe çalıştırın.

```powershell
.\.venv\Scripts\python.exe main.py
```

Testler için sanal ortama `pytest` kurun. FFmpeg testleri sesli ve sessiz videolar üretir ve altyazıların doğru karelerde göründüğünü kontrol eder.

```powershell
uv pip install --python .venv\Scripts\python.exe pytest
.\.venv\Scripts\python.exe -m pytest -q
```

Gerçek model testini etkinleştirmek için `REPLIK_TEST_VIDEO` değişkenine konuşma içeren yerel bir video yolu verin. `REPLIK_TEST_DEVICE` tanıma, `REPLIK_TEST_ENCODER` kodlama için `cpu`, `cuda` veya `auto` olabilir.
