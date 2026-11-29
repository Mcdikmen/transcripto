# Transcripto

**Toplantıya bot sokmadan kayıt alan, bedava ve tamamen bilgisayarında çalışan transkript aracı.**

Transcripto mikrofonunu ve bilgisayarının sesini kaydeder; Zoom, Teams, Google Meet, WhatsApp
gibi ses çıkaran her uygulamayla çalışır. Toplantıya kimse katılmaz, karşı taraf bir şey
görmez. **Durdur**'a bastığında kayıt bilgisayarında Whisper ile yazıya dökülür ve `.md`
dosyası olarak kaydedilir.

[English README](README.md)

## Kurulum
1. [Releases](../../releases/latest) sayfasından **`Transcripto-<sürüm>-Setup.exe`** dosyasını indir ve çalıştır.
   Yönetici izni gerekmez. (Kurulum istemiyorsan `portable.zip` dosyasını açıp `Transcripto.exe`'yi çalıştırabilirsin.)
2. İlk açılışta konuşma modeli (~1,6 GB) arka planda indirilir.
3. **NVIDIA ekran kartın varsa** **Ayarlar**'dan bir kez **GPU kütüphanelerini indir**'e bas (~1 GB).
   Transkript 5-10 kat hızlanır. İndirmezsen işlemci (CPU) kullanılır.

Kurulum dosyası dijital olarak imzalı olmadığı için Windows SmartScreen uyarı verebilir:
*Ek bilgi → Yine de çalıştır*'a tıkla.

**Kaldırmak için** Ayarlar'daki **Kaldır…** düğmesini, Başlat menüsündeki kaldırma
kısayolunu ya da Windows *Ayarlar → Uygulamalar*'ı kullanabilirsin. Ayarların, indirilen modelin ve
GPU kütüphanelerinin de silinip silinmeyeceği sorulur; transkriptlerin hiçbir zaman silinmez.

Kaynak koddan çalıştırmak için Python 3.11+ kurup **`setup.bat`** dosyasına çift tıkla.

## Kullanım
1. **Transcripto**'yu aç.
2. Konuşma dilini seç (ör. Türkçe). Toplantı adı isteğe bağlı: yazmazsan dosya tarih ve saatle adlandırılır.
3. **Kaydı başlat**'a bas. Sadece kendi sesini kaydetmek için **Sadece benim sesim** kutusunu işaretle.
4. **Durdur**'a bas. Transkript arka planda çıkar; bu sırada yeni kayıt başlatabilirsin.
5. **Transkripti aç**'a bas. Dosyalar varsayılan olarak `Belgeler\Transcripto\transcripts` klasörüne kaydedilir.

RTX 2060 seviyesinde bir ekran kartında 1 saatlik kayıt yaklaşık 3-6 dakikada yazıya dökülür.

## Ayarlar
**⚙ Ayarlar**'dan uygulama dilini, transkript ve kayıt klasörlerini, ses dosyalarının silinip
silinmeyeceğini, konuşma modelini, CPU/GPU seçimini ve güncelleme denetimini değiştirebilirsin.

## Güncellemeler
Transcripto açılışta GitHub'a tek bir anonim istek atarak yeni sürüm olup olmadığına bakar.
Yeni sürüm varsa çıkan banttaki **Şimdi güncelle**'ye basman yeterli: kurulum dosyası indirilir,
SHA-256 özeti doğrulanır, sessizce kurulur ve Transcripto yeniden açılır. Ayarlar'dan kapatılabilir.

## İpuçları
- **En temiz sonuç kulaklıkla alınır.** Hoparlörle karşı tarafın sesi mikrofona da girer; Transcripto bu
  tekrar eden satırları otomatik siler, ama kulaklık daha güvenilir.
- Bilgisayar sesi **varsayılan çıkış cihazından** alınır.

## Gizlilik ve rıza
Karşı tarafın rızası olmadan konuşma kaydetmek Türkiye'de suç olabilir (TCK 133) ve KVKK
kapsamında da sorumluluk doğurur. Görüşmenin başında yapay zeka destekli not aldığını söyle.
Ses dosyaları varsayılan olarak transkript çıktıktan sonra silinir.

## Lisans
[MIT](LICENSE)
