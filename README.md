<div align="center">
  <img src="assets/icons/lirik_studyo.png" alt="Lirik Stüdyo Logo" width="110" />
  <h1>Lirik Stüdyo</h1>
  <p><strong>Türkçe Çok Kanallı Lirik Klip Stüdyosu, Ses/Video Kırpıcı &amp; Yapay Zekâ Destekli Söz Zamanlama Uygulaması</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(64--bit)-0078D6?style=flat-square&logo=windows" alt="Windows" />
    <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Aray%C3%BCz-PySide6%20(Qt6)-41CD52?style=flat-square" alt="PySide6" />
    <img src="https://img.shields.io/badge/Motor-FFmpeg%20%2B%20NVIDIA%20NVENC-007808?style=flat-square" alt="FFmpeg" />
  </p>

  <br />

  <a href="https://github.com/ahmetakaslan1/lirik-studyo/releases/latest/download/LirikStudyo_Kurulum.exe">
    <img src="https://img.shields.io/badge/%E2%AC%87%EF%B8%8F%20Windows%20%C4%B0%C3%A7in%20%C4%B0ndir-LirikStudyo__Kurulum.exe%20(64--bit)-16a34a?style=for-the-badge&logo=windows" alt="Windows İçin İndir" />
  </a>

  <p>
    <sub>
      <strong>Windows 10 / 11 (64-bit) uyumludur.</strong> Python veya FFmpeg kurulumu gerektirmez — tek tıkla indirip kurabilirsiniz.<br />
      👉 Doğrudan bağlantı: <a href="https://github.com/ahmetakaslan1/lirik-studyo/releases/latest/download/LirikStudyo_Kurulum.exe">LirikStudyo_Kurulum.exe</a>
    </sub>
  </p>
</div>

---

## Nedir?

**Lirik Stüdyo**, müziklerinize ve videolarınıza hızlıca senkronize altyazı hazırlamak, görsel + video + müzik + altyazıyı tek zaman çizelgesinde birleştirip **1080p / 2K / 4K MP4** klip üretmek ve günlük ses/video kesme-birleştirme işlerini filigransız yapmak için geliştirilmiş yerli Türkçe masaüstü uygulamasıdır.

- **%100 Yerel Video & Ses İşleme:** Çok Kanallı Stüdyo, Ses Kırpıcı/Birleştirici, Video Kırpıcı/Birleştirici ve Hızlı Altyazı Gömme modülleri **API anahtarı olmadan tamamen yerel FFmpeg ile ücretsiz ve kotasız** çalışır.
- **İsteğe Bağlı Gemini Yapay Zekâ Desteği:** Yalnızca *Söz Çıkarma & Saniyeye Oturtma* modülünde; ister elinizdeki `.txt` sözlerini saniyesine oturtabilir, isterseniz `.txt` olmadan doğrudan şarkıyı dinletip yapay zekâdan söz + dakika/saniye tahmini alabilirsiniz.

---

## Temel Özellikler

| Modül | Özellikler |
| :--- | :--- |
| **1. Söz Çıkarma & Saniyeye Oturtma** | `.txt` sözleri veya doğrudan sesten AI söz + zaman tahmini *(taslak düzenleme, 2 aşamalı hassas hizalama, geniş pencere düzenleyici, `±0.1 / ±0.5 / ±1.0 sn` manuel kaydırma, `.srt / .lrc / .vtt` dışa aktarma)* |
| **2. Çok Kanallı Stüdyo** ⭐ | Clipchamp tarzı sürükle-kırp **Görsel Zaman Çizelgesi** + **Klasik Liste Modu**, sürükle-bırak 11+ geçiş efekti ve süre ayarı, canlı önizleme, GPU (`h264_nvenc`) desteği, akıllı oturum önbelleği, `720p / 1080p / 2K / 4K MP4` dışa aktarma |
| **3. MP3 / Ses Kırpıcı & Birleştirici** | Başlangıç–bitiş aralığı kesme (`.mp3`, `.wav`, `.m4a`) ve birden fazla ses dosyasını sırayla birleştirme |
| **4. Video Kırpıcı & Birleştirici** | Aralık kesme, ikiye bölme, istenmeyen bölümleri çıkarıp birleştirme ve çoklu video birleştirme |
| **5. Hızlı Altyazı Gömme & Dönüştürücü** | `.srt ⇄ .lrc ⇄ .vtt` dönüştürme, özelleştirilebilir font/renk/arka kutu stili, 5 sn hızlı önizleme ve kalıcı gömme |
| **6. Mevcut / Kayıtlı Projeler** | Kayıtlı `.json` stüdyo projelerini görüntüleme, yeniden açma, klasörüne gitme ve yönetme |

---

## Windows Kullanıcıları İçin Kurulum (Önerilen)

1. Yukarıdaki **`Windows İçin İndir`** düğmesine tıklayarak **`LirikStudyo_Kurulum.exe`** dosyasını indirin *(Windows 10 / 11 — 64-bit uyumludur)*.
2. İndirilen dosyaya çift tıklayıp Türkçe kurulum sihirbazını tamamlayın *(FFmpeg, fontlar ve tüm bileşenler paket içinde gelir)*.
   > **Not:** Uygulama dijital imza sertifikası olmadan paketlendiği için Windows Defender SmartScreen uyarısı çıkarsa *"Ek bilgi" → "Yine de çalıştır"* seçeneğiyle güvenle devam edebilirsiniz.
3. Yapay zekâ ile söz zamanlama kullanmak isterseniz uygulama sağ üstündeki **`⚙ Yapay Zeka, API ve Kısayol Ayarları`** düğmesinden kendi **Google Gemini API** anahtarınızı girebilirsiniz. Anahtar yalnızca bilgisayarınızdaki `%LOCALAPPDATA%\LirikStudyo\.env` dosyasında saklanır.

---

## Geliştiriciler İçin Kaynak Koddan Çalıştırma

### Gereksinimler
- **Windows 10 / 11** (64-bit)
- **Python 3.12+**
- **FFmpeg & FFprobe** (sistem `PATH` üzerinde kurulu)

### Kurulum ve Çalıştırma

```powershell
git clone https://github.com/ahmetakaslan1/lirik-studyo.git
cd lirik-studyo

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# İsteğe bağlı: Yapay zeka söz zamanlama için yerel .env oluşturun
Copy-Item .env.example .env

python main.py
```

### Kurulum Paketini (`.exe`) Yeniden Derleme

Projeyi tek kurulum dosyasına (`installer/output/LirikStudyo_Kurulum.exe`) dönüştürmek için **PyInstaller** ve **Inno Setup 6** yüklü olmalıdır:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_installer.ps1
```

### Otomatik Testleri Çalıştırma

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Gizlilik ve Güvenlik

- Bu depo içerisinde **hiçbir API anahtarı, `.env` dosyası, kullanıcı logu veya kişisel medya bulunmaz**.
- Yapay zekâ özelliği kullanıldığında yalnızca *Söz Çıkarma & Saniyeye Oturtma* modülündeki ses/metin girdisi kullanıcının kendi Gemini API anahtarı üzerinden işlenir; tüm video/ses/altyazı render işlemleri yerel bilgisayarda yapılır.

---

<div align="center">
  <p>Geliştirici: <strong>Ahmet Akaslan</strong> (<a href="https://github.com/ahmetakaslan1">@ahmetakaslan1</a>)</p>
</div>
