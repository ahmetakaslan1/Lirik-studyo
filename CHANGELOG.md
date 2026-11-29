# Değişiklik Günlüğü

## Faz 12 — Tüm Sayfalarda Canlı ETA İlerleme Çubuğu, Akıcı AI İlerlemesi, Geniş Pencere Düzenleyici ve 2 Aşamalı Hassas Zamanlama (TAMAM, 2026-11-30, etiket: `faz-12-tamam`)

- `ui/widgets/job_progress_helper.py`, `ui/pages/audio_cutter_page.py`, `ui/pages/video_cutter_page.py`, `ui/pages/subtitles_page.py`, `ui/pages/lyrics_sync_page.py` ve `ui/pages/studio_page.py`: Stüdyo dışındaki tüm modül sayfalarına da `JobProgressHelper` ile `18-20px` görünür ilerleme çubuğu, `1 sn` canlı zamanlayıcı, geçen süre ve **Tahmini kalan süre (`ETA`)** eklendi. Uzun süren Gemini API çağrılarında çubuğun `%15`'te sabit kalması yerine şarkı süresine uyarlı akıcı eğriyle ilerlemesi sağlandı.
- `ui/pages/lyrics_sync_page.py` & `ui/strings_tr.py`: Taslak sözler ve zamanlı söz tablosu için yeniden boyutlandırılabilir/büyütülebilir/küçültülebilir ortalanmış **`⛶ Geniş Pencerede Gör / Düzenle`** (`_ExpandedLyricsDialog`) penceresi ve tüm şarkıyı 1 tıkla kaydıran **`⏪ Tümünü −1.0 sn` / `⏩ Tümünü +1.0 sn`** düğmeleri eklendi.
- `ai/prompts/transcribe_lyrics.md` ve `modules/lyrics_sync.py`: Vokal başlangıcı (onset) hassasiyetini artıran istem güncellemesi ve isteğe bağlı **"🎯 2 Aşamalı Hassas Zamanlama"** (`transcribe_lyrics_workflow(..., two_pass_timing=True)`: önce söz çıkarır → sonra `align_lyrics` ile zamanlamaya odaklanır) desteği eklendi.
- `tests/test_phase12_features.py`: Tüm Faz 12 özellikleri eklendi, sıfır uyarıyla **53/53 test geçti** ve logolu güncel **`installer/output/LirikStudyo_Kurulum.exe`** derlendi.

## Faz 11 — Yalnız Sesten AI Söz + Zaman Tahmini, Düzenlenebilir Taslak İnceleme Alanı ve Studio Logosu (TAMAM, 2026-11-30, etiket: `faz-11-tamam`)

- `assets/icons/lirik_studyo.ico` & `.png`, `main.py`, `ui/main_window.py`, `installer/lirik_studyo.spec` & `.iss`: Kullanıcının [Photo/studio.png](file:///c:/Software/Coding/Video%20Edit%20Maker/Photo/studio.png) görselinden çoklu boyutlu (`16–256px`) uygulama ve kurulum ikonu üretildi; pencere başlığı ve Windows görev çubuğu (`SetCurrentProcessExplicitAppUserModelID`) logolu hale getirildi.
- `ai/base.py`, `ai/prompts/transcribe_lyrics.md`, `ai/gemini_provider.py` ve `modules/lyrics_sync.py`: Yalnızca şarkı sesinden kronolojik taslak söz, başlangıç/bitiş zamanı ve opsiyonel atmosfer/tema rengi önerisi çıkaran `transcribe_lyrics_workflow` + `save_lyrics_txt_file` eklendi.
- `ui/home_screen.py`, `ui/strings_tr.py` ve `ui/pages/lyrics_sync_page.py`: Ana ekrandaki ilk baloncukta `.txt` olmadan sesten tahmin özelliği (%100 doğruluk garanti etmediği notuyla) duyuruldu. `LyricsSyncPage` çift modlu yapıldı (`.txt` yoksa otomatik *"✨ Şarkıdan Söz + Dakika/Saniye Tahmin Et"*); tahmin sonrası üstte sarı uyarı bandıyla **düzenlenebilir Taslak Sözler** kutusu, tabloda çift tıklanarak düzenlenebilir `Söz Satırı` sütunu, `.txt` indirme ve isteğe bağlı *"🎨 Önerilen Tema Renklerini Stüdyoya Uygula"* düğmesi eklendi.
- `tests/test_phase11_ai_transcribe_and_logo.py`: Logo, sesten söz tahmini iş akışı, taslak/tablo düzenleme ve tema aktarımı testleriyle **48/48 test geçti**.

## Faz 10 — Bağımsız Windows Kurulum Paketi (`LirikStudyo_Kurulum.exe`) & İlk Açılış Otomatik Kurulumu (TAMAM, 2026-11-30, etiket: `faz-10-kurulum`)

- `core/paths.py`, `core/app_config.py`, `core/ffmpeg_probe.py` ve `ai/gemini_provider.py`: Hem kaynak kod (`.py`) hem donmuş `.exe` (`sys.frozen`) modunda çift yönlü çalışma desteği eklendi. Kurulu modda salt-okunur varlıklar (`assets/fonts`, varsayılan `app_config.json`, `align_lyrics.md` ve paket içi `bin/ffmpeg.exe` + `ffprobe.exe`) paketten okunur; yazılabilir `.env`, düzenlenmiş `app_config.json`, `workspace/` ve `logs/` otomatik olarak `%LOCALAPPDATA%\LirikStudyo\` altında oluşturulur (uygulama içinden API anahtarı girildiğinde `.env` sıfırdan yaratılır).
- `installer/lirik_studyo.spec`, `installer/lirik_studyo.iss` ve `scripts/build_installer.ps1`: PyInstaller + Inno Setup 6 Türkçe sihirbazıyla tek tıkta **`installer/output/LirikStudyo_Kurulum.exe`** (214.7 MB — harici Python veya FFmpeg kurulumu gerektirmez) derleme hattı eklendi ve test edildi.
- `tests/test_phase9_features.py`: Kurulu mod otomatik dosya oluşturma testiyle **45/45 test geçti** + derlenen `LirikStudyo.exe` temiz `LOCALAPPDATA` duman testinden geçti.

## Faz 9 — Altyazı Stili / Konteyner Kalıcılığı, Zaman Çizelgesi 1:1 xfade Uyumu, Pürüzsüz Oynatıcı Çubuğu ve Havuz Silme (TAMAM, 2026-11-30, etiket: `faz-9-tamam`)

- `formats/ass.py` ve `ui/widgets/subtitle_style_widget.py`: Klasik varsayılanlar (`Noto Sans`, `54 pt`, `#FFFFFF`, `outline_width=0`, `bottom`, `margin_v=60`) ayarlandı; **"↺ Varsayılana Dön"** ("Evet / Hayır" onaylı) düğmesi eklendi. `QSpinBox` kutularında `keyboardTracking=False` ve `margin_v` aralığı `0..400` yapılarak `5 px` + Enter girişlerinin geri atlaması engellendi; `QColorDialog` `DontUseNativeDialog` + canlı renk rozetleriyle Windows'ta koyu renk seçiminin `#000000`'a dönme hatası çözüldü; kutu rengi seçilince `Yazı Arkası Dikdörtgen Kutusu (Konteyner)` otomatik etkinleşir.
- `ui/widgets/studio_timeline_widget.py`: Görsel kliplerin zaman çizelgesi konumları ve toplam süre FFmpeg `xfade` geçiş bindirme düşümleriyle (`total_visual_duration()`) birebir hizalandı; böylece oynatma imleci (`playhead`) ile ekrandaki klip her saniyede tam uyumlu hale geldi.
- `ui/widgets/media_player_widget.py`: `_JumpableSlider` (tıkla-atla, `pageStep=0`, sürükleme sırasında titremesiz takip) ve gömülü `16:9` merkez video çerçevesi (`_Aspect16x9VideoFrame`) eklendi.
- `ui/pages/studio_page.py` ve `modules/studio_export.py`: `start_preview_job` içindeki `_sync_subtitle_params(trigger_preview=False)` sonsuz kendini-iptal döngüsü ve önizleme yenilemedeki siyah ekran yanıp sönmesi giderildi; Stage 1 önbellekten geldiğinde ilerleme doğrudan `%0 → %100` akar; `1 sn` canlı zamanlayıcı (`_job_tick_timer`), NVENC destekli hızlı GPU önizleme, `360p / 480p / 720p` önizleme kalitesi seçicisi, `Tam Sığdır / Kenarsız Doldur (cover)` modu ve `📁 Medyam` havuzundan çoklu seçimli **`🗑 Havuzdan Sil`** (hem havuzdan hem zaman çizelgesinden kaldırır) eklendi.
- `ui/main_window.py`, `ui/pages/ai_settings_dialog.py` ve `ui/pages/lyrics_sync_page.py`: Üst çubuğa **`ℹ API Nerede Kullanılır?`**, Ayarlara ve Söz Zamanlama sayfasına Gemini API kotasının yalnızca nerede harcandığını ve Stüdyo/Kesicilerin %100 yerel ücretsiz çalıştığını gösteren açıklamalar eklendi.
- `tests/test_phase9_features.py`: Faz 0–9 tüm sistem regresyon testleri (**44/44 test geçti**).

## Faz 8 — Oturum Render Önbelleği, Gezinti Yığını, Proje Yönetimi ve Akıllı İşlem UX (TAMAM, 2026-11-29, etiket: `faz-8-tamam`)

- `modules/studio_export.py`: İki aşamalı **oturum içi akıllı render önbelleği** (`STUDIO_CACHE_DIR`) eklendi; yalnızca altyazı/stil/ofset değiştiğinde görsel+geçiş+müzik temel katmanı (`base_<sig>.mp4`) baştan işlenmeden önbellekten alınarak yalnızca güncel altyazı basılır. Önbellek proje sıfırlandığında ve uygulama kapatıldığında (`MainWindow.closeEvent`) otomatik temizlenir.
- `core/ffmpeg_runner.py`: FFmpeg `-progress` okuyucusu `out_time_us`, `out_time_ms` ve `out_time=HH:MM:SS.ffffff` biçimlerinin tamamını ayrıştırır; bilinen FFmpeg hataları (eksik dosya, izin/kilit, disk dolu, bozuk kodek, NVENC) anlaşılır Türkçe mesajlara çevrilir.
- `ui/pages/studio_page.py`: Arka planda dışa aktarma sürerken mevcut yüklü önizleme `▶ Oynat` ile sıfırlanmadan izlenebilir; henüz önizleme yoksa dondurmayan net "işlemde bekleyin" uyarısı gösterilir; canlı ilerleme çubuğu ve **tahmini kalan süre (`ETA`)** daha belirgin hale getirildi. `📁 Medyam` havuzu için `_MediaCardDelegate` ile tüm öğelere eşit boyutlu kenarlıklı kartlar, önizleme açıkken müzik/altyazı kart grafikleri ve önizleme kapalıyken ortalanmış rozet/isim yerleşimi eklendi.
- `ui/widgets/studio_timeline_widget.py`: Zaman çizelgesi araç çubuğuna `◀ Geri Kaydır` / `İleri Kaydır ▶` düğmeleri, fare tekerleğiyle doğrudan yatay kaydırma (`wheelEvent`) ve yüksek kontrastlı 16px yatay kaydırma çubuğu eklendi.
- `ui/main_window.py` ve `ui/home_screen.py`: Gerçek gezinti geçmişi yığını (`← Geri Dön` + `🏠 Ana Ekran` ayrımı — ör. `Ana Ekran → Son Kayıtlar → Stüdyo → Geri` doğrudan Son Kayıtlara döner) ve Ana Ekrandaki "Çok Kanallı Stüdyo" kartına **`⭐ En Popüler (Ana Stüdyo)`** vurgusu eklendi.
- `project/storage.py`, `ui/pages/projects_page.py` ve `tests/conftest.py`: Son kayıtlı projeler ekranına **`📁 Klasörüne Git`** (`explorer /select`), **`🗑 Seçiliyi Sil`**, **`🧹 Tüm Listeyi Temizle`** ("Evet / Hayır" onaylı), sağ tık menüsü ve `Delete` kısayolu eklendi; testlerin gerçek `recent_projects.json` dosyasını kirletmesi `conftest.py` ile engellendi.
- `tests/test_phase8_features.py`: Faz 0–8 tam sistem regresyon testleri (**39/39 test geçti**).

## Faz 7 — Kalıcı Medya Havuzu, Hareketli Arka Planlar, Stüdyoda Altyazı Stili ve İşlem Güvenliği (TAMAM, 2026-11-29, etiket: `faz-7-tamam`)

- `ui/pages/studio_page.py`, `ui/widgets/studio_timeline_widget.py` ve `core/thumbnail_extractor.py`: `📁 Medyam` artık kalıcı medya havuzudur; zaman çizelgesinden silinen klipler havuzdan silinmez ve sürükle-bırak / `➕ Sahneye Ekle` ile çizelgeye tekrar yerleştirilebilir.
- Medyam kontrol çubuğu: tür filtresi (`Tümü / Görseller / Videolar / Hareketli Sahneler / Müzik & Altyazı`), sıralama (`Son Eklenen / Eski → Yeni / A → Z / Z → A`), `🖼 Ön İzleme` (küçük resimler), `⊞ Izgara / Grid` görünümü ve yana doğru genişletilebilen sol bölme eklendi.
- `project/models.py`, `project/storage.py` ve `modules/studio_export.py`: Görsel/video olmadan yalnızca müzik veya altyazıyla seçili arka plan renginde temiz video üretimi ile FFmpeg `gradients` tabanlı 5 ücretsiz yerleşik **Hareketli Sahne** (`preset://aurora_night`, `sunset_warm`, `ocean_wave`, `cosmic_nebula`, `minimal_solid`) desteği eklendi.
- Stüdyo Görünüm 2 içine **`3. 💬 Altyazı & Stil`** sekmesi eklendi (Görünüm 1 ile ortak `SubtitleStyleWidget` paylaşılır; görünüm değiştirince proje sıfırlanmaz).
- Üst çubuğa "Evet / Hayır" onaylı **`🔄 Projeyi Sıfırla`**, dışa aktarma sırasında düzenleme kilidi, Ana Ekrana dönüşte (`← Ana Ekran`) oynatıcı ve önizleme durdurma eklendi; Ana Ekrandaki `(Faz 2/3/4)` etiketleri kaldırıldı.
- `tests/test_phase7_features.py`: Faz 0–7 tüm sistem regresyon testleri (**33/33 test geçti**).

## Faz 6 — Varsayılan Görünüm 2, tam sahne önizleme, video ses (Mute), tam ekran ve özelleştirilebilir kısayollar (TAMAM, 2026-11-29, etiket: `faz-6-tamam`)

- `ui/pages/studio_page.py` ve `ui/widgets/studio_timeline_widget.py`: Görünüm 2 (Clipchamp Görsel Zaman Çizelgesi) varsayılan açılış görünümü yapıldı; pencere yüksekliği optimize edildi ve üst çubuğa hızlı `▶ Sahneyi Önizle` / `⬇ Videoyu İndir` düğmeleri eklendi.
- Tam sahne birleşik önizleme: 10 sn hızlı önizleme ve dosya eklerken yalnızca ilk videoyu ham yükleme davranışı kaldırıldı; önizleme ve `▶ Oynat` düğmesi her zaman tüm klipleri, geçişleri, müziği ve altyazıyı baştan sona birleşik olarak oynatır.
- `project/models.py` ve `modules/studio_export.py`: Video başına `muted: bool = True` (`🔇 / 🔊`) desteği eklendi. Zaman çizelgesindeki video klibin üzerindeki `🔇/🔊` simgesine veya sol paneldeki düğmeye tıklanarak videonun kendi sesi açılıp kapatılabilir; açıksa müzik katmanıyla `amix` üzerinden mikslenir.
- Sol `📁 Medyam` paneline `↑ Yukarı Taşı`, `↓ Aşağı Taşı`, `🔇/🔊 Sesi Aç/Kapat` düğmeleri ve zaman çizelgesinde `Delete` tuşuyla seçili klibi silme eklendi.
- `ui/widgets/media_player_widget.py`: Windows Qt6 uyumlu tam ekran oynatıcı penceresi (`_FullscreenVideoHost`), sağ alta `⛶ Tam Ekran (F)` düğmesi, `F`, `Space`, çift tıklama ve `Esc` desteği.
- `modules/studio_export.py` ve `modules/subtitles.py`: `1080p` (`PlayResY=1080`) tabanlı altyazı ölçeklemesiyle önizleme (`360p`), `1080p` ve `4K` çıktılarında yazı tipi boyutlarının orantısal tutarlılığı sağlandı.
- `ui/pages/studio_page.py` ve `ui/widgets/studio_timeline_widget.py`: `✨ Geçişler` sekmesine `0.2–5.0 sn` süre ayarı (`0.5s/1s/2s/3s/5s`), zaman çizelgesine sürükle-bırak geçiş uygulama, klip üzerinde geçiş adı+süre rozeti (`Yumuşak 1.0s`), `⚡ Değişiklikte Otomatik Önizle`, `_active_job` temizleme hatası düzeltmesi, yinelenen düğmelerin tek çubukta birleştirilmesi ve seçilen çözünürlüğü (`720p/1080p/4K`) gösteren dinamik İndir düğmesi eklendi; pencere `720p` ekranda kaydırmasız (`0px` taşma) hale getirildi.
- `core/app_config.py`, `config/app_config.json` ve `ui/pages/ai_settings_dialog.py`: Ayarlar penceresine **2. ⌨ Klavye Kısayolları** sekmesi, kısayol özelleştirme (`QKeySequenceEdit`), kaydetme ve Türkçe **"Emin misiniz? (Evet / Hayır)"** onaylı varsayılana sıfırlama (`Reset`) eklendi.
- `tests/test_phase6_features.py`: Faz 6 özelliklerinin tamamı (4K dışa aktarma, font ölçek tutarlılığı, sürükle-bırak geçiş, video ses aç/kapat, tam ekran, kısayollar) ve Faz 0–6 tam sistem regresyon testleri (29/29 test geçti).

## Faz 5 — Zaman çizelgesi, tam önizleme ve API anahtarı yönetimi (TAMAM, 2026-11-29, etiket: `faz-5-tamam`)

- `ai/gemini_provider.py` ve `ui/pages/ai_settings_dialog.py`: Uygulama içinden göz (`👁 Göster / 🙈 Gizle`) düğmeli `GEMINI_API_KEY` girişi; anahtarı yalnızca yerel `.env` dosyasına yazar.
- `modules/studio_export.py`: En uzun katmana (`max(görsel_süresi, müzik_süresi)`) göre toplam süre hesabı (müzik uzunsa görsellerden sonra arka plan rengiyle devam etme) ve baştan sona Tam Video Önizleme (`max_preview_seconds=None`).
- `ui/widgets/studio_timeline_widget.py` ve `ui/pages/studio_page.py`: Clipchamp tarzı 2. Görünüm Modu (Görsel Zaman Çizelgesi STU-09: solda Medyam ve Türkçe Geçişler paneli, altta 3 katmanlı şerit, kenardan çekerek süre ayarı, sürükleyerek sıralama, `[+]` geçiş kutucukları) + Görünüm 1 (Klasik Liste) ile tek tıkla geçiş.
- Tüm sayfalarda belirgin yeşil `⬇ Bilgisayara İndir / Kaydet` düğmeleri ve daha büyük/ferah Türkçe arayüz teması.
- `tests/test_phase5_features.py`: `.env` API anahtarı gizleme/kaydetme, müzik görselden uzunken siyah arka planla tam süreye tamamlama, tam video önizleme ve çift görünüm / zaman çizelgesi etkileşim testleri (24/24 tam sistem regresyon testi geçti).

## Faz 4 — Stüdyo v1 ve Projeler (TAMAM, 2026-11-29, etiket: `faz-4-tamam`)

- `project/` katmanı: `models.py` (`project.json` şema sürümü 1, görsel/müzik/altyazı katmanları, dinamik arka plan rengi, "Süreleri şarkıya oranla" STU-05), `storage.py` (kaydet/aç, eksik dosya kontrolü PRJ-01 ve son projeler listesi PRJ-02).
- `modules/studio_export.py`: Tek `filter_complex` ile görsel ve video normalizasyonu (`scale+pad+setsar=1+fps+format=yuv420p`), `xfade` geçişleri (STU-04), görsellerde yavaş yakınlaştırma (`zoompan` STU-08), videoların kendi seslerini karıştırmama, müzik `atrim` kırpma (STU-02), ASS altyazı gömme (STU-03), 10 sn düşük çözünürlüklü hızlı önizleme (STU-06) ve 720p/1080p/4K filigransız dışa aktarma (STU-07).
- `ui/` katmanı: `pages/studio_page.py`, `pages/projects_page.py`. Ana ekrandaki 6 baloncuğun tamamı aktif edildi; diğer modüllerdeki "Stüdyoya Gönder" kısayolları doğrudan aktif stüdyo projesine bağlandı (ANA-02, SES-02, VID-04, SOZ-08).
- `tests/test_studio_phase4.py`: Proje kaydet/aç, eksik dosya kontrolü, süre oranlama, 5+ görsel + video + müzik + altyazı 1080p dışa aktarma, 10 sn önizleme ve kısayol testleri (21/21 tam sistem regresyon testi geçti).

## Faz 3 — Sözleri saniyeye oturtma (TAMAM, 2026-11-29, etiket: `faz-3-tamam`)

- `formats/lyrics_txt.py`: `.txt` söz ayrıştırma ve `[Verse]`/`[Chorus]` etiket algılama (SOZ-01, SOZ-02).
- `ai/` katmanı: `base.py` (`LyricLine`, `AIProvider`), `usage_log.py` (`logs/ai_usage.jsonl` AI-02), `gemini_provider.py` (ASCII geçici kopya yükleme, `mmss`/`seconds` zamanlama, bağlantı testi ve model listeleme AI-03), `registry.py`.
- `modules/lyrics_sync.py`: Arayüzsüz zamanlama doğrulama (sıra/süre/belirsizlik işaretleme), manuel kaydırma (`±0.1 / ±0.5 sn`, şu anki an, toplu kaydırma SOZ-06), canlı aktif satır bulma (SOZ-05) ve `.srt/.lrc/.vtt` dışa aktarma (SOZ-07).
- `ui/` katmanı: `pages/lyrics_sync_page.py`, `pages/ai_settings_dialog.py`. Ana ekrandaki "Sözleri Saniyeye Oturtma" baloncuğu ve üst çubuktaki "⚙ Yapay Zeka Ayarları" penceresi aktif edildi.
- `tests/test_lyrics_sync_phase3.py`: Söz ayrıştırma, doğrulama, manuel düzeltme, dışa aktarma ve UI testleri (18/18 regresyon testi geçti).

## Faz 2 — Altyazı (TAMAM, 2026-11-29, etiket: `faz-2-tamam`)

- `formats/` katmanı: `srt.py`, `lrc.py`, `vtt.py` (10 ms hassasiyetli kayıpsız gidiş-dönüş ve ortak `SubtitleLine` modeli, ALT-01), `ass.py` (`SubtitleStyle` dinamik stil ve `.ass` üretimi, ALT-02).
- `modules/subtitles.py`: Geçici klasör + `cwd` + `fontsdir` ile Türkçe karakterli yollarda filigransız kalıcı altyazı gömme (ALT-03), 5 sn düşük çözünürlüklü hızlı önizleme (ALT-04) ve biçim dönüştürme.
- `ui/` katmanı: `widgets/subtitle_style_widget.py` (renk seçiciler, kutu saydamlığı kaydırıcısı, font ekleme, konum, fade), `pages/subtitles_page.py`. Ana ekrandaki "Hızlı Altyazı Gömme" baloncuğu aktif edildi.
- `tests/test_subtitles_phase2.py`: Çok dilli (Türkçe, Kurmancî, Soranî, Japonca) dönüşüm, ASS üretimi, gömme ve UI testleri (15/15 regresyon testi geçti).

## Faz 1 — Çekirdek ve kesiciler (TAMAM, 2026-11-29, etiket: `faz-1-tamam`)

- `core/` katmanı: `paths.py`, `errors.py`, `logging_setup.py`, `app_config.py`, `ffmpeg_probe.py`, `encoder_detection.py`, `ffmpeg_runner.py`, `job_runner.py`, `app_state.py`, `waveform_extractor.py`.
- `modules/` katmanı (arayüzsüz): `audio_cutter.py` (MP3/WAV ses kesme ve çoklu ses birleştirme, SES-01), `video_cutter.py` (hassas/hızlı aralık kesme VID-01, ikiye bölme VID-02, aralıkları atıp birleştirme ve çoklu video birleştirme VID-03).
- `ui/` katmanı ve `main.py`: `strings_tr.py` (tüm Türkçe metinler), `widgets/media_player_widget.py` (seçili `[Başlangıç..Bitiş]` aralığında çalan `QMediaPlayer` oynatıcı), `widgets/time_input_widget.py` (`DD:SS.s` + `saniye` çift yönlü zaman girişi), `widgets/trim_bar_widget.py` (iki yandan sürüklemeli dalga formu kırpma şeridi), `widgets/merge_list_widget.py` (çoklu medya seçme ve sıralama listesi), `home_screen.py` (6 baloncuk ANA-01), `pages/audio_cutter_page.py`, `pages/video_cutter_page.py`, `main_window.py` (`QScrollArea` kaydırma destekli).
- `tests/`: `test_app_config.py`, `test_ffmpeg_runner.py`, `test_cutters.py`, `test_ui_phase1.py` (11/11 test geçti).

## Faz 0 — Kurulum ve deneyler (TAMAM, 2026-11-29, etiket: `faz-0-tamam`)

- Git deposu, `.gitignore`, `.env.example`, `requirements.txt`, `.venv` (Python 3.12), klasör iskeleti.
- `config/app_config.json`, `ai/prompts/align_lyrics.md`.
- Noto Sans, Noto Sans Arabic, Noto Sans JP fontları ve OFL lisansı (`assets/fonts/`).
- `tools/check_env.py`, `tools/list_models.py`.
- `.env` oluşturuldu (Git'e girmiyor). Git uyarıları (`00_AI_KURALLARI.md` bölüm 8) ve dinamik görünüm kuralları dökümanlara eklendi.
