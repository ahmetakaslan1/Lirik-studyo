<div align="center">
  <img src="assets/icons/lirik_studyo.png" alt="Lirik Stüdyo Logo" width="110" />
  <h1>Lirik Stüdyo</h1>
  <p><strong>Filigransız, Yerel ve Türkçe Çok Kanallı Lirik Klip Stüdyosu, Ses/Video Kırpıcı &amp; Söz Zamanlama Aracı</strong></p>

  <p>
    <img src="https://img.shields.io/badge/S%C3%BCr%C3%BCm-v1.0.0%20(%C4%B0lk%20Y%C3%BCkleme)-7c3aed?style=flat-square" alt="Sürüm v1.0.0" />
    <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(64--bit)-0078D6?style=flat-square&logo=windows" alt="Windows" />
    <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Motor-FFmpeg%20%2B%20NVIDIA%20NVENC-007808?style=flat-square" alt="FFmpeg" />
  </p>

  <br />

  <a href="https://github.com/ahmetakaslan1/lirik-studyo-/releases/latest/download/LirikStudyo_Kurulum.exe">
    <img src="https://img.shields.io/badge/%E2%AC%87%EF%B8%8F%20Windows%20%C4%B0%C3%A7in%20%C4%B0ndir-LirikStudyo__Kurulum.exe%20(64--bit)-16a34a?style=for-the-badge&logo=windows" alt="Windows İçin İndir" />
  </a>

  <p>
    <sub>
      <strong>Windows 10 / 11 (64-bit) uyumludur.</strong> Harici Python veya FFmpeg kurmanız gerekmez — kurulum sihirbazıyla tek seferde açılır.<br />
      👉 Doğrudan indirme bağlantısı: <a href="https://github.com/ahmetakaslan1/lirik-studyo-/releases/latest/download/LirikStudyo_Kurulum.exe">LirikStudyo_Kurulum.exe</a>
    </sub>
  </p>
</div>

---

## Neden Lirik Stüdyo?

Bir şarkıya lirik klip veya altyazılı video hazırlamak istediğinizde genelde ya filigran basan web sitelerine dosya yüklemek zorunda kalırsınız, ya da şarkı kesmek, altyazı zamanlamak ve videoyu birleştirmek için üç farklı program arasında dosya taşırsınız.

**Lirik Stüdyo**, bütün bu iş akışını **kendi bilgisayarınızda, filigransız, ücretsiz ve sade bir Türkçe arayüzde** tek çatı altında toplamak için geliştirildi:

> 💡 **Önemli Not — API Anahtarı Zorunlu Değil:**  
> Video birleştirme, 4K dışa aktarma, ses/video kırpma ve altyazı gömme işlemlerinin **tamamı API anahtarı olmadan yerel FFmpeg ile ücretsiz** çalışır. Yapay zekâ kotası yalnızca *Söz Çıkarma & Saniyeye Oturtma* modülünde, isteğe bağlı olarak kendi Gemini API anahtarınızı girdiğinizde kullanılır.

---

## Öne Çıkan Özellikler

### 1. Sesten veya Metinden Söz Zamanlama (`SRT / LRC / VTT`)
* **İki farklı başlangıç yolu:** Elinizde hazır `.txt` sözleri varsa yükleyip şarkıyla hizalayabilir; **hiç yazılı söz yoksa doğrudan şarkıyı dinletip** yapay zekânın duyduğu sözleri + dakika/saniye aralıklarını taslak olarak çıkarmasını sağlayabilirsiniz *(Türkçe, Kürtçe, İngilizce, Japonca... dahil)*.
* **Kontrol her zaman sizde:** Yapay zekânın çıkardığı taslak doğrudan kesin doğru kabul edilmez; üstteki düzenleme kutusundan, **Geniş Pencere Düzenleyici**'den veya tablodan kelimeleri ve saniyeleri değiştirebilirsiniz.
* **İnce ayar araçları:** Tek tıkla tüm şarkıyı `−1.0 / +1.0 sn` veya seçili satırdan sonrasını `±0.1 / ±0.5 sn` kaydırma, şarkı çalarken *"Şu Anki Anı Başlangıç Yap"* ve istenirse **2 aşamalı hassas zamanlama** seçeneği.

### 2. Çok Kanallı Stüdyo *(Clipchamp Tarzı Zaman Çizelgesi + Kolay Liste)*
* **Aynı projede iki görünüm:** İster sürükle-kırp görsel zaman çizelgesinde çalışın, isterseniz tek tıkla klasik liste görünümüne geçin — verileriniz sıfırlanmaz.
* **Zengin görsel & geçiş katmanı:** Görseller, videolar ve yerleşik hareketli arka plan sahneleri; aralarına sürükleyip bırakabileceğiniz **11+ Türkçe geçiş efekti** ve `0.2 – 5.0 sn` arası süre kontrolü.
* **Akıllı hız ve kalite:** Video başına ses aç/kapat (`Mute`), `xfade` bindirmeleriyle birebir uyumlu zaman imleci, yalnızca altyazı değiştiğinde görsel katmanı tekrar işlemeyen **oturum önbelleği**, desteklenen sistemlerde **NVIDIA NVENC** hızlandırma ve **`720p / 1080p / 2K / 4K MP4`** çıktı.

### 3. Günlük Medya İşleri Tek Yerde
* **MP3 / Ses Kırpıcı & Birleştirici:** Dalga formu üzerinden aralık kesme ve birden fazla ses dosyasını sırayla birleştirme.
* **Video Kırpıcı & Birleştirici:** Aralık kesme, videoyu ikiye bölme, aradan istenmeyen bölümleri atıp birleştirme ve çoklu video birleştirme.
* **Hızlı Altyazı Gömme & Dönüştürücü:** `.srt ⇄ .lrc ⇄ .vtt` dönüşümü, font/renk/arka kutu konteyneri ayarı, 5 sn hızlı önizleme ve kalıcı gömme.

---

## Bu İlk Sürüm (`v1.0.0`) Hakkında & Geliştirme Yolculuğu

> 📌 **Şeffaf Sürüm Notu:** Şu an incelediğiniz sürüm **`v1.0.0`** — yani projenin **ilk kamuya açık kararlı sürümüdür**.  
> Çekirdek işlevlerin tamamı çalışır durumda ve **53 otomatik testle** doğrulanmış olsa da, bu uygulamanın yolculuğu henüz bitmiş değil: **gerçek kullanıcı geri bildirimleriyle eksikleri giderilmeye ve çok daha güçlü özelliklerle büyütülmeye devam edecek.**

Önümüzdeki sürümlerde geliştirilmeye ve eklenmeye açık konulardan bazıları:
- **Daha hassas altyazı ve karaoke deneyimi:** Kelime bazlı (word-level) vurgulama ve şarkı ritmine göre otomatik sahne geçişi.
- **Zenginleştirilmiş Stüdyo efektleri:** Renk filtreleri, görsel bindirmeler (overlay), hazır klip şablonları ve daha hızlı donanım kodlama seçenekleri.
- **Kullanıcı deneyimi cilaları:** Farklı format/kodek edge-case'lerinin iyileştirilmesi, çoklu dil arayüz desteği ve dijital imzalı kurulum paketi.

Uygulamayı denerken karşılaştığınız bir hatayı, sıkıştığınız bir adımı veya *"Şöyle bir özellik olsa harika olur"* dediğiniz her fikri **GitHub Issues** üzerinden paylaşabilir ya da **Pull Request** ile katkıda bulunabilirsiniz.

---

## Windows'ta Hızlı Kurulum

1. Yukarıdaki **`Windows İçin İndir`** butonuna tıklayarak **`LirikStudyo_Kurulum.exe`** dosyasını indirin *(Windows 10 / 11 — 64-bit)*.
2. İndirilen dosyayı açıp Türkçe kurulum sihirbazını tamamlayın *(FFmpeg ve yazı tipleri paketle birlikte gelir)*.
   > **SmartScreen Notu:** Açık kaynaklı ilk sürüm olduğu ve dijital imza sertifikası içermediği için Windows uyarısı görürseniz *"Ek bilgi" → "Yine de çalıştır"* diyerek güvenle devam edebilirsiniz.
3. Yapay zekâ ile söz zamanlamayı kullanmak isterseniz program içindeki **`⚙ Yapay Zeka, API ve Kısayol Ayarları`** düğmesinden kendi **Gemini API** anahtarınızı ekleyebilirsiniz. Anahtarınız yalnızca bilgisayarınızdaki `%LOCALAPPDATA%\LirikStudyo\.env` dosyasında tutulur.

---

<details>
<summary><strong>Geliştiriciler İçin: Kaynak Koddan Çalıştırma, Testler ve Paketleme</strong></summary>

### Gereksinimler
- Windows 10 / 11 (64-bit), Python 3.12+, sistem `PATH` üzerinde `ffmpeg` ve `ffprobe`

### Çalıştırma
```powershell
git clone https://github.com/ahmetakaslan1/lirik-studyo-.git
cd lirik-studyo-

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# İsteğe bağlı: AI söz zamanlama için yerel .env oluşturun
Copy-Item .env.example .env

python main.py
```

### Otomatik Testler ve Kurulum Derleme
```powershell
# Test paketi
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m pytest -v

# PyInstaller + Inno Setup 6 ile kurulum (.exe) üretme
powershell -ExecutionPolicy Bypass -File scripts/build_installer.ps1
```

</details>

---

<div align="center">
  <p>Geliştirici: <strong>Ahmet Akaslan</strong> (<a href="https://github.com/ahmetakaslan1">@ahmetakaslan1</a>)</p>
</div>
